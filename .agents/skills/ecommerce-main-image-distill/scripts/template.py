"""Build an independent skill in a fresh staging directory only."""
import json,re,shutil,sys
from pathlib import Path

src=Path(__file__).resolve().parents[1]
plan,out=map(Path,sys.argv[1:])
data=json.loads(plan.read_text(encoding='utf-8-sig'))
name=data['name']
title=data['title'].strip()
style=data['style'].strip()
version=data['version']
if not re.fullmatch(r'main-[a-z0-9]+(?:-[a-z0-9]+)*',name) or len(name)>64:
    raise ValueError("invalid name")
if not title or not style or not re.fullmatch(r'\d+\.\d+\.\d+',version):
    raise ValueError('missing title/style/version')
body=(plan.parent/data['template']).read_text(encoding='utf-8-sig').strip()
if not body:
    raise ValueError('empty blueprint')
assets=[]
for f in data.get('assets',[]):
    file=plan.parent/f
    if not file.is_file() or file.suffix.lower() not in ('.png','.jpg','.jpeg','.webp'):
        raise ValueError('invalid asset')
    assets.append(file)
def quote(s):
    return json.dumps(s,ensure_ascii=False)
dest=out/name
dest.mkdir(parents=True,exist_ok=False)
for sub in ('agents','references','scripts'):
    (dest/sub).mkdir()
for rel in ('references/photography.md','scripts/photo_review.py','references/production.md','references/visual-review.md','references/operations.md','scripts/main_tools.py'):
    shutil.copyfile(src/rel,dest/rel)
for i,file in enumerate(assets,1):
    (dest/'assets').mkdir(exist_ok=True)
    target=f'assets/R{i}{file.suffix.lower()}'
    shutil.copyfile(file,dest/target)
    body+=f'\n\n[风格参考 R{i}](../{target})'
(dest/'references/template.md').write_text(f'视觉模板 {version}\n\n'+body+'\n',encoding='utf8')
desc=f'复用{title}主图模板，{style}。用本次商品实拍制作同风格电商主图，支持测图。'
(dest/'SKILL.md').write_text(f"""---
name: {name}
description: {quote(desc)}
metadata:
  version: "3.0.0"
---
# 内置主图模板

按 [摄影真实感](references/photography.md) 执行。蒸馏时分离可借鉴特征和疑似失真，方案逐图选择实拍合成、局部编辑或参考生成，制作后独立目检并记录真实感。只复盘数据时跳过摄影流程。

直接读取 [模板](references/template.md) 与 [商品制作](references/production.md)，不重新蒸馏、不询问保存。实际查看可用的包内风格素材，只借鉴视觉规则。缺商品图时请提供本次商品图。模板决定风格，商品实拍决定真实结构。用户只复盘时直接按 [测图与交付](references/operations.md) 执行。日常任务不改写模板。
""",encoding='utf8')
(dest/'agents/openai.yaml').write_text(f"""interface:
  display_name: {quote(title)}
  short_description: "使用内置主图模板和新商品图策划系列主图，支持对比测图与缩略图检查"
  default_prompt: "用 \u0024{name} 结合我的商品图给出主图方案，确认后生成。"
""",encoding='utf8')
