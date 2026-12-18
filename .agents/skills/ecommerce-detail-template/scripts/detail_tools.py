"""Offline layout and delivery helpers. No in-place edits."""
import quality
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
from PIL import Image, ImageDraw, ImageFont, ImageOps


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read_image(path):
    with Image.open(path) as src:
        check(getattr(src, "n_frames", 1) == 1, "只支持单帧")
        src.load()
        return ImageOps.exif_transpose(src).copy()


def typeset(data, base, out):
    from fontTools.ttLib import TTFont
    im = read_image(base / data["background"]).convert("RGBA")
    check(list(im.size) == data["size"], "底图尺寸不符")
    draw = ImageDraw.Draw(im)
    used = []
    check(data["blocks"], "缺少文字")
    for item in data["blocks"]:
        txt = item["text"]
        check(txt.strip(), "空文字")
        file = base / item["font"]
        with TTFont(file, fontNumber=0) as face:
            missing = [c for c in txt if c != "\n" and ord(c) not in face.getBestCmap()]
        check(not missing, f"字体缺字 {missing}")
        font = ImageFont.truetype(str(file), item["px"])
        x,y,w,h = item["box"]
        check(0 <= x < x+w <= im.width and 0 <= y < y+h <= im.height, "文字框越界")
        align = item.get("align","left")
        kwargs = dict(font=font, spacing=item.get("gap",8), align=align)
        l,t,r,b = draw.multiline_textbbox((0,0),txt,**kwargs)
        check(r-l<=w and b-t<=h, f"文字溢出 {txt}")
        xx = x + int((w-r+l)*{"left":0,"center":.5,"right":1}[align])
        check(all(xx>=a2 or xx+r-l<=a or y>=b2 or y+b-t<=b1 for a,b1,a2,b2 in used), "文字重叠")
        used.append((xx,y,xx+r-l,y+b-t))
        draw.multiline_text((xx-l,y-t),txt,fill=item["color"],**kwargs)
    check(out.suffix.lower()==".png","排版结果请用 PNG")
    with out.open("xb") as fp:
        im.save(fp,format="PNG")


def render_preview(images, out):
    for name in ("msyh.ttc","DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(name,18)
            break
        except OSError:
            font = None
    for start in range(0,len(images),9):
        group = images[start:start+9]
        cols = min(3,len(group))
        sheet = Image.new("RGB",(cols*344,((len(group)+cols-1)//cols)*532),"#f0ece6")
        draw = ImageDraw.Draw(sheet)
        for i,im in enumerate(group):
            x,y = i%cols*344,i//cols*532
            sheet.paste(im,(x+(344-im.width)//2,y+12))
            draw.text((x+172,y+507),f"{start+i+1:02}",font=font,anchor="mm",fill="#604e42")
        sheet.save(out/f"preview-{start//9+1:02}.png")


def reading_preview(files,final,out):
    # Split by page boundaries to cap memory and support mixed proportions.
    strips, height, part = [], 0, 0
    def flush():
        canvas=Image.new("RGB",(360,sum(im.height for im in strips)),"white")
        y=0
        for im in strips:
            canvas.paste(im,((360-im.width)//2,y))
            y+=im.height
        canvas.save(out/f"scroll-{part+1:02}.jpg",quality=93)
    for _,dest,_ in files:
        im=read_image(final/dest).convert("RGBA")
        im.thumbnail((360,7200),Image.Resampling.LANCZOS)
        tile=Image.new("RGB",im.size,"white")
        tile.paste(im,mask=im.getchannel("A"))
        if strips and height+im.height>7200:
            flush()
            strips, height, part=[], 0, part+1
        strips.append(tile)
        height+=tile.height
    if strips:
        flush()


def deliver(data,base,out,long_image):
    pages = data["pages"]
    check(isinstance(data["expected"],int) and len(pages)==data["expected"]>0,"页数不符")
    ids, paths, hashes = set(),set(),set()
    errors, thumbs, files, report = [],[],[],[]
    for i,p in enumerate(pages,1):
        try:
            key = p["id"]
            check(isinstance(key,str) and key.strip() and key not in ids,"页号重复或缺失")
            ids.add(key)
            check(p["order"]==i,"顺序不连续")
            check(p["approved"] is True,"未通过视觉复核")
            path = (base/p["file"]).resolve(strict=True)
            check(path not in paths,"文件重复")
            paths.add(path)
            im = read_image(path)
            check(list(im.size)==p["size"],f"实测 {im.size} 与计划不符")
            with Image.open(path) as src:
                check((src.format,path.suffix.lower()) in {("PNG",".png"),("JPEG",".jpg"),("JPEG",".jpeg"),("WEBP",".webp")},"文件格式不符")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            check(digest not in hashes,"不同页内容完全相同")
            hashes.add(digest)
            rgb = im.convert("RGBA")
            check(rgb.getchannel("A").getextrema()[1]>0,"全透明空页")
            check(any(lo!=hi for lo,hi in rgb.getextrema()),"纯色空页")
            im.thumbnail((320,472),Image.Resampling.LANCZOS)
            thumbs.append(im.convert("RGB"))
            dest = f"{i:02}-{path.name}"
            files.append((path,dest,digest))
            report.append(dict(id=key,order=i,file=dest,size=list(rgb.size),sha256=digest,bytes=path.stat().st_size))
        except (OSError,KeyError,ValueError,TypeError,Image.DecompressionBombError) as exc:
            errors.append(f"{i}: {exc}")
    if not errors:
        try:
            max_bytes=quality.inspect_set(data,pages,base)
        except (OSError,ValueError,TypeError,KeyError) as exc:
            errors.append(str(exc))
    if long_image and not errors:
        widths = {p["size"][0] for p in pages}
        height = sum(p["size"][1] for p in pages)
        if len(widths)!=1 or height*max(widths)>80000000:
            errors.append("长图需要同宽且不超过 8000 万像素，请分段或取消 --long")
    out.mkdir(parents=True,exist_ok=False)
    (out/"report.json").write_text(json.dumps(dict(pages=report,errors=errors),ensure_ascii=False,indent=2),encoding="utf8")
    check(not errors," | ".join(errors))
    final = out/"正式成品"
    final.mkdir()
    for path,dest,digest in files:
        shutil.copyfile(path,final/dest)
        check(hashlib.sha256((final/dest).read_bytes()).hexdigest()==digest,"源文件已变化")
    render_preview(thumbs,out)
    reading_preview(files,final,out)
    if long_image:
        canvas = Image.new("RGBA",(max(widths),height))
        y = 0
        for _,dest,_ in files:
            im = read_image(final/dest)
            canvas.paste(im,(0,y))
            y += im.height
        canvas.save(out/"long.png",optimize=True)
        try:
            quality.size_check(out/"long.png",max_bytes)
        except ValueError as exc:
            errors.append(str(exc))
            (out/"report.json").write_text(json.dumps(dict(pages=report,errors=errors),ensure_ascii=False,indent=2),encoding="utf8")
            raise
    temp=out/"detail.partial"
    with zipfile.ZipFile(temp,"x") as z:
        for _,dest,_ in files:
            z.write(final/dest,dest)
    quality.verify_zip(temp,[(dest,h) for _,dest,h in files],max_bytes)
    temp.rename(out/"detail.zip")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action",choices=["text","pack"])
    parser.add_argument("plan",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--long",action="store_true")
    a = parser.parse_args()
    try:
        check(not a.output.exists(),"输出已存在，请换新版本名")
        config = json.loads(a.plan.read_text(encoding="utf-8-sig"))
        if a.action=="text":
            typeset(config,a.plan.parent,a.output)
        else:
            deliver(config,a.plan.parent,a.output,a.long)
    except (ValueError,KeyError,TypeError,OSError,ImportError) as exc:
        parser.error(str(exc))
