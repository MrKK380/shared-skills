"""V3.2 delivery checks. Does not infer visual correctness."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path
from PIL import Image, ImageOps, ImageChops, ImageStat
from photo_review import evaluate

LIMIT = 3_000_000


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pixels(path):
    with Image.open(path) as src:
        require(getattr(src, "n_frames", 1) == 1, "仅支持单帧")
        return ImageOps.exif_transpose(src).convert("RGBA")


def limit(plan):
    n = plan.get("max_bytes", LIMIT)
    require(type(n) is int and n > 0, "max_bytes 须为正整数")
    if n > LIMIT:
        require(str(plan.get("size_authorization") or "").strip(), "放宽上限缺用户明确原话")
    return n


def size_check(path, n):
    b = path.stat().st_size
    require(0 < b <= n, f"{path.name} 实际 {b} 字节，上限 {n}，保留原图并另存优化版后重检")
    return b


def pair_candidates(rows, base):
    # Small previews are a triage signal. Even identical pixels may have different file metadata.
    seen, pairs = [], []
    for p in rows:
        im = pixels(base / p["file"])
        tile = Image.new("RGB", im.size, "white")
        tile.paste(im, mask=im.getchannel("A"))
        tile = tile.resize((48, 48), Image.Resampling.LANCZOS)
        for uid, thumb in seen:
            delta = ImageStat.Stat(ImageChops.difference(tile, thumb)).mean
            if sum(delta) / 3 <= 5:
                pairs.append([uid, p["id"]])
        seen.append((p["id"], tile))
    return pairs


def preflight(plan, base):
    rows = plan.get("images", plan.get("pages", []))
    n = limit(plan)
    files = []
    for p in rows:
        path = base / p["file"]
        b = path.stat().st_size
        files.append(dict(id=p["id"], size=pixels(path).size, bytes=b, within_limit=b <= n,
                          sha256=digest(path)))
    return dict(files=files, near_pairs=pair_candidates(rows, base), max_bytes=n)


def review(p, sha):
    uid = p["id"]
    r = p.get("review")
    require(p.get("approved") is True and isinstance(r, dict), f"{uid} 缺少目检记录，旧清单须补核")
    require(r.get("sha256") == sha, f"{uid} 复核后文件变化或缺少摘要")
    for data in (p, r):
        for k, v in data.items():
            if k.endswith("_status") or k == "status":
                require(v in ("pass", "通过", "approved"), f"{uid} {k} 未通过")
        for k in ("fail", "unknown", "hard_fail", "pending", "issues", "blockers"):
            require(not data.get(k), f"{uid} {k} 未解决")
    for k in ("structure", "spatial", "text", "revision", "photo"):
        require(r.get(k) in ("pass", "na"), f"{uid} {k} 未通过")
    require(r.get("series") == "pass", f"{uid} 未复查整组")
    require(isinstance(r.get("evidence"), str) and r["evidence"].strip(), f"{uid} 缺核对依据")
    if "na" in r.values():
        require(isinstance(r.get("na_reason"), str) and r["na_reason"].strip(), f"{uid} 注明不适用原因")
    if p.get("revision_of") or r.get("revision_of"):
        require(r["revision"] == "pass", f"{uid} 缺返修检查")
    if r["revision"] == "pass":
        require(isinstance(p.get("revision_of"), str) and p["revision_of"].strip()
                and isinstance(r.get("protected"), str) and r["protected"].strip(),
                f"{uid} 缺返修原版或保护区对比")
        inputs = r.get("inputs")
        require(isinstance(inputs, dict) and isinstance(inputs.get("B"), str) and inputs["B"].strip(),
                f"{uid} 缺返修原图引用")
        if r["photo"] == "pass":
            require(isinstance(inputs.get("P"), list) and inputs["P"]
                    and all(isinstance(x, str) and x.strip() for x in inputs["P"]),
                    f"{uid} 缺商品图引用")
    if r["photo"] == "pass":
        require(r["structure"] == "pass" and r["spatial"] == "pass",
                f"{uid} 商品摄影必须核实结构和空间关系")
        scores = r.get("scores")
        require(isinstance(scores, list) and all(type(s) is int for s in scores), f"{uid} 摄影分值缺失")
        require(evaluate(scores)[0] >= 90, f"{uid} 摄影未达标")
    else:
        require(r.get("page_type") == "text" and not r.get("scores"), f"{uid} 仅纯文字参数页免摄影评分")
        require(r["text"] == "pass", f"{uid} 文字页须逐字核对")


def inspect_set(plan, rows, base):
    n = limit(plan)
    for p in rows:
        path = base / p["file"]
        size_check(path, n)
        review(p, digest(path))
    pairs = pair_candidates(rows, base)
    for a, b in pairs:
        require(any(item.get("ids") == [a, b] and isinstance(item.get("reason"), str)
                    and item["reason"].strip() for item in plan.get("near_review", [])),
                f"相似图 {a} / {b} 须目检并注明保留理由")
    return n


def verify_zip(path, entries, n):
    with zipfile.ZipFile(path) as z:
        require(z.namelist() == [name for name, _ in entries], "ZIP 顺序或数量错误")
        for name, expected in entries:
            raw = z.read(name)
            require(0 < len(raw) <= n and hashlib.sha256(raw).hexdigest() == expected,
                    f"ZIP 成品与质检记录不符 {name}")


def compare(before, after, boxes):
    a, b = pixels(before), pixels(after)
    require(a.size == b.size, "尺寸发生变化，先检查裁切和构图")
    delta = ImageChops.difference(a, b)
    chans = delta.split()
    diff = chans[0]
    for ch in chans[1:]:
        diff = ImageChops.lighter(diff, ch)
    mask = Image.new("L", a.size, 255)
    for x, y, r, d in boxes:
        require(0 <= x < r <= a.width and 0 <= y < d <= a.height, "联动区越界")
        mask.paste(0, (x, y, r, d))
    outside = mask.histogram()[255]
    require(outside, "未留下保护区")
    hist = diff.histogram(mask)
    return dict(total_changed=a.width*a.height-diff.histogram()[0], protected_pixels=outside,
                outside_changed=outside-hist[0], outside_delta_gt_12=sum(hist[13:]),
                outside_bounds=ImageChops.darker(diff, mask).getbbox())


def optimize(src, out, lossy):
    require(not out.exists() and src.suffix.lower() == out.suffix.lower(), "另存新文件并保持扩展名")
    original = pixels(src)
    with Image.open(src) as im:
        fmt = im.format
        require(fmt in ("PNG", "JPEG", "WEBP"), "格式不支持")
        opts = {k: im.info[k] for k in ("exif", "icc_profile") if k in im.info}
        if fmt == "PNG":
            require(not lossy, "PNG 仅无损重编码")
            opts.update(optimize=True, compress_level=9)
        elif fmt == "JPEG":
            require(lossy, "JPEG 重编码须明确指定 --lossy-quality")
            opts.update(optimize=True, quality=lossy, subsampling=0)
        else:
            opts.update(method=6, lossless=not lossy, quality=lossy or 100, exact=True)
        with out.open("xb") as f:
            im.save(f, format=fmt, **opts)
    candidate = pixels(out)
    require(candidate.size == original.size and candidate.getchannel("A").tobytes() ==
            original.getchannel("A").tobytes(), "尺寸或透明度变化，禁止使用")
    if not lossy:
        require(original.tobytes() == candidate.tobytes(), "像素变化，禁止作为无损稿")
    return dict(original_bytes=src.stat().st_size, bytes=out.stat().st_size,
                fits_default=out.stat().st_size <= LIMIT, sha256=digest(out), visual_review_required=True)


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    sub = arg.add_subparsers(dest="action", required=True)
    scan = sub.add_parser("scan")
    scan.add_argument("plan", type=Path)
    diff = sub.add_parser("diff")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    diff.add_argument("--box", type=int, nargs=4, action="append", default=[])
    opt = sub.add_parser("optimize")
    opt.add_argument("source", type=Path)
    opt.add_argument("output", type=Path)
    opt.add_argument("--lossy-quality", type=int, choices=range(1, 101), metavar="1..100")
    args = arg.parse_args()
    try:
        if args.action == "scan":
            result = preflight(json.loads(args.plan.read_text(encoding="utf-8-sig")), args.plan.parent)
        elif args.action == "diff":
            result = compare(args.before, args.after, args.box)
        else:
            result = optimize(args.source, args.output, args.lossy_quality)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        arg.error(str(exc))
