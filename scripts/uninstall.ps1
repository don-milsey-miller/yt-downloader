# This file is copied into the application directory at install time.
[CmdletBinding()]
param([switch]$Force)
$ErrorActionPreference = 'Stop'
$root = (Get-Item -LiteralPath $PSScriptRoot).FullName
$marker = Join-Path $root '.yt-downloader'
if (-not [IO.File]::Exists($marker) -or [IO.File]::ReadAllText($marker) -ne 'yt-downloader-v1') {
    throw 'Run the installed uninstaller from the YT Downloader Start menu folder.'
}
if (-not $Force) {
    $shell = New-Object -ComObject WScript.Shell
    if ($shell.Popup('Remove YT Downloader? Your downloads, preferences and history will be kept.', 0, 'Uninstall YT Downloader', 36) -ne 6) {
        return
    }
}
$lock = [IO.File]::Open($marker, 'Open', 'Read', 'None')
try {
    if (Get-Process -Name python,pythonw,yt-downloader,yt-downloader-gui -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith("$root\", 'OrdinalIgnoreCase') }) {
        throw 'Close YT Downloader before uninstalling.'
    }
    $menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'YT Downloader'
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    foreach ($link in "$menu\YT Downloader.lnk", "$desktop\YT Downloader.lnk", "$menu\Uninstall YT Downloader.lnk",
        "$menu\YT Downloader - Start Here.lnk", "$desktop\YT Downloader - Start Here.lnk") {
        if ([IO.File]::Exists($link)) {
            $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
            if ($shortcut.TargetPath.StartsWith("$root\", 'OrdinalIgnoreCase') -or
                $shortcut.Arguments.EndsWith(('"' + $root + '\uninstall.ps1"'), 'OrdinalIgnoreCase')) {
                Remove-Item -LiteralPath $link -Force
            }
        }
    }
    if ([IO.Directory]::Exists($menu) -and -not [IO.Directory]::GetFileSystemEntries($menu).Length) {
        [IO.Directory]::Delete($menu)
    }
    foreach ($dir in Get-ChildItem -Directory -LiteralPath $root) {
        if (($dir.Name -eq 'tools' -or $dir.Name -match '^app-[a-f0-9]{12}$') -and
            $dir.Parent.FullName -eq $root -and -not ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            Remove-Item -LiteralPath $dir.FullName -Recurse -Force
        }
    }
    foreach ($record in 'active.txt','active.txt.bak','active.txt.new') {
        [IO.File]::Delete((Join-Path $root $record))
    }
} finally {
    $lock.Dispose()
}
[IO.File]::Delete($marker)
[IO.File]::Delete($PSCommandPath)
if (-not [IO.Directory]::GetFileSystemEntries($root).Length) { [IO.Directory]::Delete($root) }
Write-Host 'YT Downloader removed. Downloads and user data were kept.'
