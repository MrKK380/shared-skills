"""Read-only SKU checks, contact sheet and optional ZIP. Requires Pillow."""
import argparse
import csv
import math
import zipfile
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps


def inspect(path, args):
    errors, notes = [], []
    row = [path.name, "", "", "", "", "", ""]
    thumb = None
    ratio = None
    try:
        with Image.open(path) as src:
            fmt = src.format
            im = ImageOps.exif_transpose(src).convert("RGBA")
            if getattr(src, "n_frames", 1) != 1:
                errors.append("多帧文件")
        w, h = im.size
        row[1:3] = [f"{w}x{h}", fmt]
        if row[1] != args.size.lower():
            errors.append("尺寸不符")
        if fmt != args.format or path.suffix.lower() not in {
            "PNG": (".png",), "JPEG": (".jpg", ".jpeg"), "WEBP": (".webp",)
        }[args.format]:
            errors.append("格式或扩展名不符")
        if im.getchannel("A").getextrema()[0] != 255:
            errors.append("含透明像素")
        rgb = im.convert("RGB")
        r, g, b = rgb.split()
        low = ImageChops.darker(r, ImageChops.darker(g, b))
        n = max(1, round(min(w, h) * .02))
        border = low.copy()
        if min(w, h) > 2*n:
            border.paste(255, (n, n, w-n, h-n))
        bad = w*h - border.histogram()[255]
        row[3] = bad
        if bad:
            (notes if args.custom_layout else errors).append("外圈非纯白或主体贴边")
        box = low.point(lambda v: 255 if v < 250 else 0).getbbox()
        if not box:
            if low.getextrema()[0] == 255:
                errors.append("全白空图")
            else:
                notes.append("主体过浅，无法估算")
        else:
            x, y, right, bottom = box
            ratio = 100 * max((right-x)/w, (bottom-y)/h)
            dx, dy = 50*(x+right-w)/w, 50*(y+bottom-h)/h
            row[4:7] = [round(v, 2) for v in (ratio, dx, dy)]
            if not args.custom_layout:
                if not 86 <= ratio <= 90:
                    notes.append("复核占比")
                if max(abs(dx), abs(dy)) > 3:
                    notes.append("复核居中")
                if min(x, y, w-right, h-bottom) < n:
                    notes.append("复核贴边")
                core = low.point(lambda v: 255 if v < 240 else 0).getbbox()
                if not core or max(abs(i-j) for i,j in zip(core,box)) > .02*max(w,h):
                    notes.append("浅色边缘或背景杂点影响估算")
        rgb.thumbnail((320, 320), Image.Resampling.LANCZOS)
        thumb = rgb
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        errors.append(f"读取失败 {exc}")
    return row, errors, notes, ratio, thumb


def preview(records, out):
    for face in ("msyh.ttc", "simhei.ttf", "DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(face, 17)
            break
        except OSError:
            continue
    else:
        font = ImageFont.load_default()
    for start in range(0, len(records), 16):
        page = records[start:start+16]
        cols = min(4, math.ceil(math.sqrt(len(page))))
        sheet = Image.new("RGB", (cols*360, math.ceil(len(page)/cols)*390), "#eef1f5")
        draw = ImageDraw.Draw(sheet)
        for i, (row, problems, _, _, thumb) in enumerate(page):
            x, y = i%cols*360+180, i//cols*390+175
            draw.rectangle((x-170,y-166,x+169,y+165), fill="white")
            if thumb:
                sheet.paste(thumb, (x-thumb.width//2,y-thumb.height//2))
            label = row[0]
            while len(label)>8 and draw.textlength(label,font=font)>316:
                mid = len(label)//2
                label = label[:mid-2]+"..."+label[mid+2:]
            draw.text((x, y+187), label, font=font, anchor="mm",
                      fill="#b02030" if problems else "#23394c")
        sheet.save(out / f"preview-{start//16+1:02}.png")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("images", nargs="+", type=Path)
    p.add_argument("--expected", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--size", default="1024x1024")
    p.add_argument("--format", choices=("PNG","JPEG","WEBP"), default="PNG")
    for option in ("group","custom-layout","pack","accept-layout"):
        p.add_argument("--"+option, action="store_true")
    a = p.parse_args()
    if a.out.exists():
        p.error("请选择新的输出目录")
    a.out.mkdir(parents=True)
    records = [inspect(f, a) for f in a.images]
    failures, warnings = [], []
    if len(records) != a.expected:
        failures.append(f"应有 {a.expected} 张，收到 {len(records)} 张")
    if len({f.name.casefold() for f in a.images}) != len(records):
        failures.append("文件名重复")
    ratios = [v for _,_,_,v,_ in records if v is not None]
    if a.group and ratios and max(ratios)-min(ratios) > 2 + 1e-8:
        warnings.append(f"同组占比极差 {max(ratios)-min(ratios):.2f} 个百分点")
    with (a.out/"report.csv").open("x", newline="", encoding="utf-8-sig") as fp:
        writer = csv.writer(fp)
        writer.writerow(["文件","尺寸","格式","外围非白像素","估算占比%","水平偏移%","垂直偏移%","错误","复核提示"])
        for row, errors, notes, _, _ in records:
            name = row[0]
            if name.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
                name = "'"+name
            writer.writerow([name,*row[1:]," / ".join(errors)," / ".join(notes)])
        writer.writerow(["整批",*([""]*6)," / ".join(failures)," / ".join(warnings)])
    preview(records, a.out)
    hard = bool(failures or any(r[1] for r in records))
    review = bool(warnings or any(r[2] for r in records))
    code = 2 if hard else 1 if review and not a.accept_layout else 0
    print(f"files={len(records)} status={code} review={review}")
    if a.pack and code == 0:
        with zipfile.ZipFile(a.out/"SKU.zip", "x") as z:
            for f in a.images:
                z.write(f, f.name)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
