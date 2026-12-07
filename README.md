# Shared Skills

在 GitHub 维护一份技能源码，供 Windows 上的 Codex Desktop 和 ChatGPT Desktop 使用。每个技能的入口是 `.agents/skills/<name>/SKILL.md`，随附资料放在该技能的目录内。

| 技能 | 用途 | 运行依赖 |
| --- | --- | --- |
| [meeting-notes](.agents/skills/meeting-notes/SKILL.md) | 从会议记录提取决定、行动项和待确认问题 | 可读取技能中的 Markdown |
| [brief-review](.agents/skills/brief-review/SKILL.md) | 审阅项目简报，指出会影响交付的缺项和冲突 | 可读取技能中的 Markdown |

[Windows 安装、更新与验收](docs/windows-setup.md)

新增技能时，保持目录名与 `name` 一致，并在 `description` 中写清何时调用。用相对路径引用技能目录内的资料。确需脚本时，在该技能的 `scripts/` 下维护，并在入口说明运行条件和缺少工具时的处理方式。

提交前，按 Windows 指南运行检查脚本，再用示例验证输出。GitHub 上的提交是版本记录。发布时从同一个提交生成 ChatGPT 上传包和 Codex 安装副本。
