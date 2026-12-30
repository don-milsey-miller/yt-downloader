# Fetch the public source archive and run setup for the current Windows user.
# Compatible with Windows PowerShell 5.1 and PowerShell 7 on Windows 11 x64.
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9._/-]*$')]
    [string]$Ref = 'refs/heads/main',
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
$systemDir = Join-Path $env:SystemRoot 'System32'
if (-not [Environment]::Is64BitProcess -and [Environment]::Is64BitOperatingSystem) {
    $systemDir = Join-Path $env:SystemRoot 'Sysnative'
}
$tempRoot = Get-Item -LiteralPath ([IO.Path]::GetTempPath())
$name = 'yt-downloader-' + [guid]::NewGuid().ToString('N')
$work = New-Item -ItemType Directory -Path (Join-Path $tempRoot.FullName $name)

try {
    Write-Host 'Downloading YT Downloader from GitHub...'
    $source = Join-Path $work.FullName 'source.zip'
    $uri = "https://codeload.github.com/don-milsey-miller/yt-downloader/zip/$Ref"
    & "$systemDir\curl.exe" -q --proto '=https' --fail --retry 2 --connect-timeout 20 --max-time 120 `
        --silent --show-error --output $source $uri
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not download YT Downloader. Check your internet connection and try again.'
    }

    $app = New-Item -ItemType Directory -Path (Join-Path $work.FullName 'app')
    & "$systemDir\tar.exe" -xf $source -C $app.FullName --strip-components 1
    $installer = Join-Path $app.FullName 'install.ps1'
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $installer -PathType Leaf)) {
        throw 'The download is incomplete or missing install.ps1. Run the setup command again.'
    }

    $options = @()
    if ($NoLaunch) { $options += '-NoLaunch' }
    & "$systemDir\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File $installer @options
    if ($LASTEXITCODE -ne 0) { throw 'Installation failed. Review the message above and retry.' }
} finally {
    if ($work.FullName -eq [IO.Path]::Combine($tempRoot.FullName, $name)) {
        Remove-Item -LiteralPath $work.FullName -Recurse -Force
    }
}
