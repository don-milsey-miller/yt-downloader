# Install or update YT Downloader for the current Windows user.
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\YT Downloader'),
    [switch]$NoLaunch,
    [switch]$NoShortcuts,
    [switch]$ForcePortable,
    [switch]$Prebuilt
)

$ErrorActionPreference = 'Stop'
if (-not [Environment]::Is64BitOperatingSystem -or $env:OS -ne 'Windows_NT') {
    throw 'This installer requires 64-bit Windows. Use Windows 11 x64.'
}
. (Join-Path $PSScriptRoot 'scripts\Dependencies.ps1')

function Invoke-SetupStep([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Setup failed at $Exe (exit $LASTEXITCODE). See the error above." }
}

function Set-AppLink([string]$Path, [string]$Target, [string]$Arguments) {
    if ($NoShortcuts -and -not [IO.File]::Exists($Path)) { return }
    try {
        $link = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
        if ([IO.File]::Exists($Path) -and
            -not $link.TargetPath.StartsWith("$root\", 'OrdinalIgnoreCase') -and
            -not $link.Arguments.EndsWith(('"' + $root + '\uninstall.ps1"'), 'OrdinalIgnoreCase')) {
            if (-not $NoShortcuts) { Write-Warning "Kept an existing unrelated shortcut at $Path." }
            return
        }
        $link.TargetPath = $Target
        $link.Arguments = $Arguments
        $link.WorkingDirectory = $env:LOCALAPPDATA
        if (-not $Target.EndsWith('.pdf')) { $link.IconLocation = "$slot\download.ico,0" }
        $link.Save()
    } catch {
        Write-Warning "Could not update shortcut $Path. $($_.Exception.Message)"
    }
}

$root = [IO.Directory]::CreateDirectory($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InstallDir)).FullName
$marker = Join-Path $root '.yt-downloader'
if (-not [IO.File]::Exists($marker)) {
    if (Get-ChildItem -LiteralPath $root -Force | Select-Object -First 1) {
        throw "Choose an empty installation directory. Existing files in $root were left untouched."
    }
    [IO.File]::WriteAllText($marker, 'yt-downloader-v1')
}
if ([IO.File]::ReadAllText($marker) -ne 'yt-downloader-v1') { throw "Unrecognized installation at $root." }
$lock = [IO.File]::Open($marker, 'Open', 'Read', 'None')
try {
    $active = Join-Path $root 'active.txt'
    $previous = if ([IO.File]::Exists($active)) { [IO.File]::ReadAllText($active).Trim() }
    if ($previous -and $previous -notmatch '^app-[a-f0-9]{12}$') { throw 'Invalid installation record.' }
    if ($previous -and (Get-Process -Name python,pythonw,yt-downloader,yt-downloader-gui -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith("$root\$previous\", 'OrdinalIgnoreCase') })) {
        throw 'Close YT Downloader before updating, then run the same command again.'
    }

    Write-Host '[1/4] Checking media tools...'
    $tools = Initialize-AppDependencies -Root (Join-Path $root 'tools') -ForcePortable:$ForcePortable -MediaOnly:$Prebuilt
    $name = 'app-' + [guid]::NewGuid().ToString('N').Substring(0, 12)
    $slot = Join-Path $root $name
    $verify = Join-Path $PSScriptRoot 'scripts\verify_install.py'

    Write-Host '[2/4] Installing the app...'
    try {
        if ($Prebuilt) {
            # Setup.exe ships a complete relocatable Python environment and Node.js.
            $runtime = Join-Path $PSScriptRoot 'runtime'
            if ([IO.Path]::GetPathRoot($runtime) -eq [IO.Path]::GetPathRoot($slot)) {
                [IO.Directory]::Move($runtime, $slot)
            } else {
                Copy-Item -LiteralPath $runtime -Destination $slot -Recurse
            }
            $bin = $slot
            $mediaDir = $tools
            $nodeDir = Join-Path $slot 'node'
            [IO.File]::WriteAllText("$slot\.prebuilt", 'v1')
        } else {
            Invoke-SetupStep $tools.Python @('-I', '-m', 'venv', $slot)
            $bin = Join-Path $slot 'Scripts'
            $mediaDir = $tools.MediaDir
            $nodeDir = $tools.NodeDir
            Invoke-SetupStep "$bin\python.exe" @('-I', '-m', 'pip', '--disable-pip-version-check',
                '--no-input', 'install', '--quiet', '--no-warn-script-location',
                '--only-binary=:all:', '--no-compile', $PSScriptRoot)
        }
        $python = Join-Path $bin 'python.exe'
        $pythonw = Join-Path $bin 'pythonw.exe'
        Copy-Item -LiteralPath "$PSScriptRoot\docs\start-here.pdf" -Destination $slot
        Copy-Item -LiteralPath "$PSScriptRoot\scripts\Dependencies.ps1", "$PSScriptRoot\scripts\repair-tools.ps1" -Destination $slot
        if (-not [IO.File]::Exists($pythonw)) { throw 'Missing Windows desktop runtime.' }
        Write-Host '[3/4] Verifying the desktop app and its dependencies...'
        Invoke-SetupStep $python @('-I', $verify, $mediaDir, $nodeDir)
        Invoke-SetupStep $python @('-I', $verify)
    } catch {
        # This staging directory was created by this run, never the active installation.
        if ([IO.Path]::GetDirectoryName($slot) -eq $root -and $name -match '^app-[a-f0-9]{12}$') {
            Remove-Item -LiteralPath $slot -Recurse -Force -ErrorAction SilentlyContinue
        }
        throw
    }

    Write-Host '[4/4] Finishing installation...'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'scripts\uninstall.ps1') -Destination $root -Force
    if (-not $NoShortcuts -or $previous) {
        $menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'YT Downloader'
        if (-not $NoShortcuts) { [void][IO.Directory]::CreateDirectory($menu) }
        $desktop = [Environment]::GetFolderPath('DesktopDirectory')
        Set-AppLink "$menu\YT Downloader.lnk" $pythonw '-I -m youtube_downloader.gui'
        Set-AppLink "$desktop\YT Downloader.lnk" $pythonw '-I -m youtube_downloader.gui'
        Set-AppLink "$menu\YT Downloader - Start Here.lnk" "$slot\start-here.pdf" ''
        Set-AppLink "$desktop\YT Downloader - Start Here.lnk" "$slot\start-here.pdf" ''
        Set-AppLink "$menu\Uninstall YT Downloader.lnk" "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" ('-NoProfile -ExecutionPolicy Bypass -File "' + $root + '\uninstall.ps1"')
    }
    [IO.File]::WriteAllText("$active.new", $name)
    if ($previous) { [IO.File]::Replace("$active.new", $active, "$active.bak") }
    else { [IO.File]::Move("$active.new", $active) }
    if ($previous -and $previous -ne $name) {
        $old = Join-Path $root $previous
        if ([IO.Path]::GetDirectoryName($old) -eq $root -and
            ([IO.File]::Exists("$old\pyvenv.cfg") -or [IO.File]::Exists("$old\.prebuilt")) -and
            -not ([IO.File]::GetAttributes($old) -band [IO.FileAttributes]::ReparsePoint)) {
            Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "Installed YT Downloader in $root." -ForegroundColor Green
    if (-not $NoLaunch) {
        Start-Process -FilePath $pythonw -ArgumentList '-I -m youtube_downloader.gui' -WorkingDirectory $root
    }
} finally {
    $lock.Dispose()
}
