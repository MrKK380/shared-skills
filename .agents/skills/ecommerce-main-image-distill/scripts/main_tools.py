"""Local contact sheets, verified ZIP and per-image metrics."""
import quality
import argparse, csv, hashlib, json, re, zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps


def require(condition, message):
    if not condition:
        raise ValueError(message)


def key(s):
    require(isinstance(s,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,23}',s), 'invalid id')
    return s.casefold()


fields = ['id','version','variable','window','context','impressions','clicks','favorites','orders','spend','revenue']


def safe(v):
    s=str(v)
    return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s


def write_csv(path,header,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(header)
        for row in rows:
            w.writerow([safe(v) for v in row])


def metrics(src,out):
    with src.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        require(reader.fieldnames==fields,'unexpected CSV header')
        rows=list(reader)
    require(rows,'empty data')
    data=[]
    used=set()
    def ratio(a,b,scale=1):
        return '' if a is None or not b else f'{a*scale/b:.4f}'
    for r in rows:
        require(None not in r and None not in r.values(),'ragged CSV')
        uid=(key(r['id']),key(r['version']),r['window'].strip(),r['context'].strip())
        require(uid not in used,'duplicate id/version/window/context')
        used.add(uid)
        nums=[]
        for name in fields[5:]:
            val=r[name].strip()
            v=Decimal(val) if val else None
            require(v is None or (v.is_finite() and v>=0 and (name in ('spend','revenue') or v==int(v))),name)
            nums.append(v)
        imp,clk,fav,orders,cost,rev=nums
        require(imp is None or clk is None or clk<=imp,'clicks exceed impressions')
        data.append(list(r.values())+[ratio(clk,imp,100),ratio(orders,clk,100),ratio(cost,clk),ratio(rev,cost)])
    write_csv(out,fields+['CTR_pct','orders_per_click_pct','CPC','ROAS'],data)


def sheets(items,out):
    for start in range(0,len(items),6):
        page=items[start:start+6]
        for size in (150,300,800):
            cols=2 if len(page)==4 else min(3,len(page))
            canvas=Image.new('RGB',((size+12)*cols,(size+40)*((len(page)+cols-1)//cols)),'#edeff2')
            draw=ImageDraw.Draw(canvas)
            for i,(p,path,_) in enumerate(page):
                with Image.open(path) as src:
                    im=ImageOps.exif_transpose(src).convert('RGBA')
                im.thumbnail((size,size),Image.Resampling.LANCZOS)
                x,y=(i%cols)*(size+12)+6,(i//cols)*(size+40)+6
                canvas.paste(im,(x+(size-im.width)//2,y+(size-im.height)//2),im)
                draw.text((x,y+size+5),p['id'],fill='#27324a')
            canvas.save(out/f'preview-{size}-{start//6+1:02}.png')


def batch(src,out,pack):
    plan=json.loads(src.read_text(encoding='utf-8-sig'))
    pages=plan['images']
    require(len(pages)==plan['expected']>0,'count mismatch')
    items=[]
    ids=set()
    hashes=set()
    for p in pages:
        uid=key(p['id'])
        key(p['version'])
        require(uid not in ids,'duplicate id')
        ids.add(uid)
        if pack:
            require(p.get('approved') is True,'unapproved image')
        path=(src.parent/p['file']).resolve(strict=True)
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        require(digest not in hashes,'identical images')
        hashes.add(digest)
        with Image.open(path) as im:
            require(im.format in ('PNG','JPEG','WEBP') and getattr(im,'n_frames',1)==1,'unsupported file')
            require(path.suffix.lower() in {'PNG':['.png'],'JPEG':['.jpg','.jpeg'],'WEBP':['.webp']}[im.format],'extension mismatch')
            image=ImageOps.exif_transpose(im).convert('RGBA')
            require(list(image.size)==p['size'],f"{p['id']} actual {image.size}")
            require(image.getchannel('A').getbbox() and any(l!=h for l,h in image.getextrema()),'empty image')
        items.append((p,path,digest))
    if pack:
        max_bytes=quality.inspect_set(plan,pages,src.parent)
    out.mkdir(parents=True,exist_ok=False)
    sheets(items,out)
    write_csv(out/'report.csv',['id','version','width','height','approved','sha256','bytes'],
              [[p['id'],p['version'],*p['size'],p.get('approved') is True,h,path.stat().st_size] for p,path,h in items])
    write_csv(out/'metrics.csv',fields,[[p['id'],p['version'],p.get('variable','')]+['']*8 for p,_,_ in items])
    if pack:
        temp=out/'images.partial'
        with zipfile.ZipFile(temp,'x') as archive:
            for p,path,digest in items:
                raw=path.read_bytes()
                require(hashlib.sha256(raw).hexdigest()==digest,'source changed')
                archive.writestr(f"image-{p['id']}-{p['version']}{path.suffix}",raw)
        entries=[(f"image-{p['id']}-{p['version']}{path.suffix}",h) for p,path,h in items]
        quality.verify_zip(temp,entries,max_bytes)
        temp.rename(out/'images.zip')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['preview','pack','metrics'])
    parser.add_argument('input',type=Path)
    parser.add_argument('out',type=Path)
    a=parser.parse_args()
    try:
        require(not a.out.exists(),'choose a fresh output')
        if a.action=='metrics':
            metrics(a.input,a.out)
        else:
            batch(a.input,a.out,a.action=='pack')
    except (InvalidOperation,ValueError,KeyError,TypeError,OSError) as exc:
        parser.error(str(exc))
