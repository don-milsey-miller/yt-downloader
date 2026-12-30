# Exercise the final Setup.exe without using Python, Git, FFmpeg or Node from the host.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Setup,
    [Parameter(Mandatory)][string]$Version
)
$ErrorActionPreference = 'Stop'
$exe = (Get-Item -LiteralPath $Setup).FullName
$expected = (Get-Content -LiteralPath "$exe.sha256" -Raw).Split(' ')[0]
if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $expected) { throw 'Bad checksum.' }
$workspace = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ('YT test ' + [IO.Path]::GetRandomFileName()))
$root = Join-Path $workspace.FullName 'YT Downloader'
$env:LOCALAPPDATA = $workspace.FullName
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
$env:QT_QPA_PLATFORM = 'offscreen'
$env:GH_TOKEN = $null
$env:GITHUB_TOKEN = $null
$env:YT_TEST_VERSION = $Version

function Install-TestBundle {
    $log = Join-Path $workspace.FullName 'setup-error.txt'
    $options = '--silent --no-launch --no-shortcuts --install-dir "' + $root + '"'
    $p = Start-Process -FilePath $exe -WindowStyle Hidden -ArgumentList $options -Wait -PassThru -RedirectStandardError $log
    if ($p.ExitCode -ne 0) { throw "Setup failed ($($p.ExitCode)). $(Get-Content -LiteralPath $log -Raw)" }
    $id = (Get-Content -LiteralPath "$root\active.txt" -Raw).Trim()
    if ($id -notmatch '^app-[a-f0-9]{12}$') { throw 'Invalid installation identifier.' }
    $slot = Join-Path $root $id
    if (-not (Test-Path -LiteralPath "$slot\start-here.pdf")) { throw 'Missing guide.' }
    return $slot
}

$slot = Install-TestBundle
& "$slot\python.exe" -IB "$PSScriptRoot\verify_bundle.py"
if ($LASTEXITCODE) { throw 'Bundle verification failed.' }
$next = Install-TestBundle
if ($next -eq $slot -or [IO.Directory]::Exists($slot)) { throw 'Update did not replace the app.' }
if (-not [IO.File]::Exists("$env:LOCALAPPDATA\yt_downloader\settings.json")) { throw 'Settings lost.' }
& "$next\python.exe" -IB -m youtube_downloader.cli --version
if ($LASTEXITCODE) { throw 'Installed CLI failed.' }
& "$root\uninstall.ps1" -Force
if ([IO.Directory]::Exists($root)) { throw 'Uninstall failed.' }
Write-Host 'Verified Setup.exe, automatic repair, update, and uninstall.'
