# Windows 安装指南

## 克隆与检查

在 PowerShell 中运行以下命令。登录 Git 时使用有权读取私有仓库的账号。

```powershell
$repo = 'MrKK380/shared-skills'
$library = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'SharedSkills'
git clone "https://github.com/$repo.git" "$library"
if ($LASTEXITCODE -ne 0) { throw 'Could not clone the skills library.' }
git -C "$library" rev-parse HEAD
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File (Join-Path $library 'scripts/Test-Skills.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Skill validation failed.' }
```

上面的执行策略参数仅应用于该次 PowerShell 进程，组织策略仍按原配置生效。已经克隆时，使用 `git -C "$library" pull --ff-only` 获取更新。制作发布包前先确认 HEAD 对应要分发的版本。

## Codex Desktop

在 Codex Desktop 中打开 `$library` 作为项目。Codex 在项目内扫描 `.agents/skills/`。若要跨项目使用，可将所需技能以符号链接安装到当前用户的 `.agents/skills/`。创建链接需要 Windows 允许当前用户创建符号链接，例如启用了开发人员模式。

```powershell
$skill = 'meeting-notes'
$source = Join-Path $library ".agents\skills\$skill"
$userSkills = Join-Path $env:USERPROFILE '.agents\skills'
$link = Join-Path $userSkills $skill
if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md'))) {
    throw "Missing SKILL.md in $source"
}
New-Item -ItemType Directory -Path $userSkills -Force | Out-Null
if (Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue) {
    throw "A path already exists at $link"
}
New-Item -ItemType SymbolicLink -Path $link -Target $source -ErrorAction Stop | Out-Null
Test-Path -LiteralPath (Join-Path $link 'SKILL.md')
```

若只能复制文件，可在目标不存在时用 `Copy-Item -LiteralPath $source -Destination $link -Recurse` 替代创建链接这一行。复制的技能需要在更新版本后重新部署。若技能未出现，重启 Codex。 [构建技能与扫描路径](https://learn.chatgpt.com/docs/build-skills)

## ChatGPT Desktop

从当前提交为每个技能生成独立 ZIP。将 `$skill` 改为仓库内对应的目录名即可打包另一个技能。

```powershell
$skill = 'meeting-notes'
$zip = Join-Path $env:TEMP "$skill.zip"
git -C "$library" archive --format=zip --prefix="$skill/" --output="$zip" "HEAD:.agents/skills/$skill"
if ($LASTEXITCODE -ne 0) { throw 'Could not package the skill.' }
Get-Item -LiteralPath $zip
```

在 ChatGPT Desktop 的目标工作区打开 **Plugins → Skills → Add → Upload from your computer**，选取 ZIP，检查扫描和安装状态。若当前工作区提供编辑或更新入口，用它维护上传的副本。安装新版本前确认工作区里启用的是预期版本。

ChatGPT 工作区的 Skills 入口及上传权限取决于套餐和管理员设置。单独上传的工作区副本需要重新发布才能跟上 GitHub 的版本。需要工作区级自动更新时，可由管理员另行配置 GitHub 插件 marketplace。两端各自管理连接器、MCP、执行环境和应用授权。 [ChatGPT Skills 帮助](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) · [工作区 marketplace](https://learn.chatgpt.com/docs/enterprise/plugin-management)

## 两端验收

在 Codex 新开聊天并选择 `$meeting-notes`。在 ChatGPT Work 中选择已安装的 `meeting-notes`，或在提示中明确要求使用该技能。两端输入同一份示例。

> 已决定使用蓝色封面。林负责周五提交封面初稿。预算待确认。

应分别看到「决定」「行动项」「待确认问题」。行动项负责人应为「林」，期限应保留为「周五」，预算应保留在待确认问题。

验收 `brief-review` 时输入「给店长做上架简报，周五交付，渠道暂定，验收标准未定」。结果应指出渠道和验收标准有待明确，并提出可以直接回答的问题。
