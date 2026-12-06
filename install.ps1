#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('codex', 'claude', 'both')]
    [string] $Agent
)

$ErrorActionPreference = 'Stop'
$skill = 'minecraft-runtime-observer'
$roots = @()
if ($Agent -in 'codex', 'both') { $roots += Join-Path $HOME '.agents/skills' }
if ($Agent -in 'claude', 'both') { $roots += Join-Path $HOME '.claude/skills' }

$files = @(
    'SKILL.md', 'LICENSE', 'requirements-image.txt',
    'agents/openai.yaml',
    'references/backends.md', 'references/collector.md', 'references/mineflayer.md',
    'scripts/observer.py', 'scripts/mineflayer_observer.cjs'
)

foreach ($file in $files) {
    $source = Get-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Force
    if ($source.PSIsContainer -or ($source.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Invalid package file: $file"
    }
}

foreach ($root in $roots) {
    $target = Join-Path $root $skill
    if (Get-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue) {
        throw "Installation already exists: $target"
    }
}

foreach ($root in $roots) {
    $null = [IO.Directory]::CreateDirectory($root)
    $target = Join-Path $root $skill
    $null = New-Item -ItemType Directory -Path $target
    try {
        foreach ($folder in 'agents', 'references', 'scripts') {
            $null = [IO.Directory]::CreateDirectory((Join-Path $target $folder))
        }
        foreach ($file in $files) {
            [IO.File]::Copy((Join-Path $PSScriptRoot $file), (Join-Path $target $file))
        }
    }
    catch {
        Remove-Item -LiteralPath $target -Recurse -Force
        throw
    }
    Write-Output "Installed $target"
}
