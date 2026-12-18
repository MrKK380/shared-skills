# 创建内置模板的专用 Skill

仅在用户选择保存并提供名称后执行。目标是创建一个独立可调用、已经内置本套详情模板的 Skill，使用户下次只需提供新商品图片；保留卖点分析、页数建议与三种制作模式。

## 命名与位置

- 中文显示名使用用户输入，作为普通文本安全写入 YAML，不将它直接拼进 shell 命令或当成未经检查的路径。
- 内部标识采用 `detail-<简短英文或拼音标识>` 等规范名称：仅小写字母、数字、连字符，长度不超过 64 字符，文件夹与 frontmatter 的 name 一致。
- 同名 Skill 已存在时，默认生成带数字后缀的新标识，并告知用户；除非明确要求更新那个 Skill，不覆盖已有目录，也不修改本通用 Skill。
- 先在当前可写工作区生成完整包，再安装至本环境的用户 Skills 目录。优先沿用当前已安装的通用 Skill 所在目录作为技能根目录；若不适用，再按 skill-creator 的实际用户目录规则确定。尊重用户指定位置与环境权限；不能假装安装成功。
- 本环境提供 skill-creator 时，创建前读取其 SKILL.md，并按其规则完成命名、UI 元数据与格式校验。原模板的业务字段以本流程为准。

## 独立技能包必须包含什么

```text
<实际标识>/
  SKILL.md
  agents/openai.yaml
  references/template.md
  references/revision-workflow.md
  references/product-integrity.md
  references/quality.md
  scripts/quality.py
  references/delivery.md
  scripts/detail_tools.py
  references/photography.md
  scripts/photo_review.py
  references/product-workflow.md
  references/work-records.md
  assets/                         仅在确有参考素材需要随包保存时创建
```

### 固化模板

将本次蒸馏的**实际完整结果**写入 `references/template.md`：用户名称、模板版本、画幅、色彩、字体层级、构图与留白、光影与材质、模块顺序、每个模块的版式细节与启用条件、可替换槽位、不可沿用的原商品信息。

它应足以直接指导新商品方案，不能只是「使用刚才的模板」、摘要、原图路径或待填写的空框。保留可复用商品与文案槽位，不固化旧商品的事实、最终文案、确认选择、价格、功效或当前用户商品图片。

对确实有助于重现风格的原参考图或模块截图，若可读取并可复制，就将其实际复制到本包 `assets/` 下，以包内相对路径关联并说明仅用作风格参考。不要把旧工作区绝对路径或会话图片编号作为必需依赖。如果素材不可导出，将关键视觉规则补充到模板正文；仅在无法完成可复用模板时请求用户补充可保存素材，不能留给下次使用者重新蒸馏。

### 固化下游工作流

复制本包 references/revision-workflow.md、references/product-integrity.md、references/quality.md、scripts/quality.py、references/photography.md、scripts/photo_review.py、references/product-workflow.md、references/delivery.md、scripts/detail_tools.py 到相同相对位置，复制 references/work-records.md 并删去仅首次蒸馏及安装时使用的段落。记录流程版本 3.2.0，与视觉模板版本分开。模板中附上每个模块的购买问题、证据需求和承接顺序，多源时保存采用维度和冲突取舍。

检查并修正相对链接：`product-workflow.md` 引用同目录记录文件时使用 `work-records.md`。这些文件应是专用包自己的快照，不是通用 Skill 的绝对路径或调用指令。不得把蒸馏、是否保存、命名创建新 Skill 的流程复制为专用 Skill 的日常入口，避免每次复用再次创建 Skill。

### 专用入口与 UI

为新 Skill 编写有实际名称与实际内容的 `SKILL.md`：

- frontmatter 的 description 明确「内置用户命名的这套详情模板，用新商品图片制作同风格详情页」，写出这套模板真实可辨认的风格特征；避免声称适用于所有风格的蒸馏任务。
- 写明此 Skill 已完成模板蒸馏。记录 metadata.version 为 "3.2.0"。固化摄影特征与失真过滤规则。入口明确支持局部返修与空间透视，用户纠错优先读取 references/revision-workflow.md，制作前和交付前分别链接 references/product-integrity.md 和 references/quality.md。首次制作时读取本包 `references/photography.md`，按阶段执行，再读本包 `references/template.md` 和 `references/product-workflow.md`，必要时查看本包风格素材，再进入商品分析。
- 有商品图时直接分析卖点、建议页数、按模式给出逐页画面与文案，不要求原详情图、重新命名、重新保存，也不因只收到商品图就跳过文案与去留确认直接生图。
- 没有商品图时只请用户提供商品图；用户补充规格为可选信息，仅在相应主张确需依据时提问。不得把规格、平台等非必要信息都设为强制门槛。
- 保持商品外观保真、事实依据、按模式确认与授权、实际生图及视觉检查规则。当前商品的确认记录不写回模板。
- 用户明确要求更改内置模板时，再进入模板修改；不在正常换商品任务中自行改写固定风格。

`agents/openai.yaml` 的 display_name 使用用户提供的名称；short_description 简洁说明固定风格及「商品图直用、逐页确认后生成」，长度 25–64 字符。default_prompt 明确包含 `$<实际标识>`，例如让用户上传商品图后基于内置模板分析卖点与逐页确认。YAML 字符串安全引用，不把示例占位符写进成品。

## 校验与交付

1. 按 skill-creator 提供的校验器检查新技能包；检查所有相对引用与实际随包素材均存在，模板不是空壳，流程不依赖父 Skill 或本次聊天。
2. 进行入口审阅：假设新聊天中只有该 Skill 和一张商品图，是否能找到实际模板、直接进入商品分析，并默认保留逐页确认并支持快速、自动模式；假设无商品图，是否只需补商品图；不能要求重新提供原详情参考图。
3. 安装完成后读回或比对安装文件，交付显示名、调用标识、SKILL.md 路径与模板路径；只能交付技能包时，明确区分「已创建」与「已安装」。
4. 提示用户以后调用这个具体模板 Skill 并提供商品图即可继续，不把「无需再次提供参考模板」说成「无需确认文案即可直接生成」。

本次用户已明确选择保存并命名，即可创建并安装新包，无须再加一轮内容批准；仍遵守运行环境实际写入权限。保存模板不等于同意开始生成商品详情图。

## 已安装模板批量升级

仅处理用户指定的模板集合。逐包核实名称、旧流程版本与实际文件，列出定制差异。先备份每个完整原包并验证可读，再在工作区副本中替换以上共享文件，合并专用约束，调整入口及 UI 的过时描述。保留标识、用户命名、模板版本、模板正文与 assets 的原始字节。遇到不能判断的定制冲突，仅暂停受影响模板，继续其他包。校验引用、脚本、入口、模板和素材哈希后安装，读回比对。失败时从备份恢复本次改动，逐包报告结果与恢复位置。独立包不会随通用包自动更新。
