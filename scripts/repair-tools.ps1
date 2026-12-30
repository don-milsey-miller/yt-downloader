# Called by the installed desktop app when it cannot find a required media tool.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$marker = Join-Path $root '.yt-downloader'
if ((Split-Path -Leaf $PSScriptRoot) -notmatch '^app-[0-9a-f]{12}$' -or
    [IO.File]::ReadAllText($marker) -ne 'yt-downloader-v1') { throw 'Unknown installation.' }
$lock = [IO.File]::Open($marker, 'Open', 'Read', 'None')
try {
    . "$PSScriptRoot\Dependencies.ps1"
    $tools = Initialize-AppDependencies -Root (Join-Path $root 'tools') -SkipPython
    $paths = Join-Path $PSScriptRoot 'tool-paths.txt'
    [IO.File]::WriteAllText($paths, "$($tools.MediaDir);$($tools.NodeDir)")
} finally {
    $lock.Dispose()
}
