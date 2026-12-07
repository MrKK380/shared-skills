$ErrorActionPreference = 'Stop'
$skillsRoot = Join-Path (Split-Path -Parent $PSScriptRoot) '.agents/skills'
$skillFolders = @(Get-ChildItem -LiteralPath $skillsRoot -Directory)
if ($skillFolders.Count -eq 0) {
    throw 'No skill directories found.'
}

foreach ($folder in $skillFolders) {
    $entry = Join-Path $folder.FullName 'SKILL.md'
    $content = Get-Content -LiteralPath $entry -Raw -Encoding UTF8
    $frontMatter = [regex]::Match($content, '\A---\r?\n(?<fields>.*?)\r?\n---(?:\r?\n|\z)', 'Singleline')
    if (-not $frontMatter.Success) {
        throw "Missing YAML front matter in $entry"
    }

    # The library uses single-line, unquoted name and description fields.
    $fields = $frontMatter.Groups['fields'].Value
    $name = [regex]::Match($fields, '(?m)^name: +(?<name>[a-z0-9]+(?:-[a-z0-9]+)*)[ \t]*\r?$')
    if (-not $name.Success -or $name.Groups['name'].Value -cne $folder.Name -or $folder.Name.Length -gt 64) {
        throw "Skill name must match its directory and use 1-64 lowercase letters, digits, or separating hyphens: $entry"
    }

    $description = [regex]::Match($fields, '(?m)^description:[ \t]+(?<description>\S[^\r\n]*)\r?$')
    if (-not $description.Success -or $description.Groups['description'].Value.TrimEnd().Length -gt 1024) {
        throw "Expected a single-line description of 1-1024 characters in $entry"
    }

    $resourceLinks = [regex]::Matches($content, '\]\(<?(?<path>(?:\./)?(?:references|scripts|assets)/[^\s>)#]+)')
    foreach ($link in $resourceLinks) {
        $relativePath = [Uri]::UnescapeDataString($link.Groups['path'].Value)
        $resource = [IO.Path]::GetFullPath((Join-Path $folder.FullName $relativePath))
        $folderPrefix = $folder.FullName + [IO.Path]::DirectorySeparatorChar
        if (-not $resource.StartsWith($folderPrefix, [StringComparison]::OrdinalIgnoreCase) -or
            -not (Test-Path -LiteralPath $resource -PathType Leaf)) {
            throw "Missing or out-of-skill resource in ${entry}: $relativePath"
        }
    }

    Write-Output "Checked $($folder.Name)"
}
