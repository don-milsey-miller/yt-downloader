# Dot-source this file from setup. All writes stay under the caller's private tools directory.
function Initialize-AppDependencies {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$Root,
        [switch]$ForcePortable,
        [switch]$MediaOnly,
        [switch]$SkipPython
    )

    $ErrorActionPreference = 'Stop'
    if ($Root -notmatch '^(?:[a-z]:[\\/]|\\\\)') {
        throw 'The tools directory must be an absolute path.'
    }
    $Root = [IO.Directory]::CreateDirectory($Root).FullName
    $systemDir = Join-Path $env:SystemRoot 'System32'
    if (-not [Environment]::Is64BitProcess -and [Environment]::Is64BitOperatingSystem) {
        $systemDir = Join-Path $env:SystemRoot 'Sysnative'
    }

    # GitHub release asset digests for Astral and Gyan, and Node's versioned SHASUMS256.txt.
    # Keep each pin in a separate directory so an upgrade never overwrites a running runtime.
    $tools = @(
        @{
            Name = 'Python 3.12'
            Folder = 'python-3.12.16-20261215'
            Exe = 'python.exe'
            Url = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz'
            SHA256 = '51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da'
            Members = @()
        }
        @{
            Name = 'Node.js'
            Folder = 'node-v24.24.0-win-x64'
            Exe = 'node.exe'
            Url = 'https://nodejs.org/dist/v24.24.0/node-v24.24.0-win-x64.zip'
            SHA256 = '97cde0e6f2bfc44422cdb37ea507ca06f257b8bd70852ee532d44684e46561fc'
            Members = @('node.exe', 'LICENSE')
        }
        @{
            Name = 'FFmpeg and FFprobe'
            Folder = 'ffmpeg-9.1-essentials_build'
            Exe = 'bin\ffmpeg.exe'
            Url = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip'
            SHA256 = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
            Members = @('bin/ffmpeg.exe', 'bin/ffprobe.exe', 'LICENSE')
        }
    )

    function Test-AppExecutable([string]$Path) {
        if (-not [IO.File]::Exists($Path)) { return $false }
        $dir = [IO.Path]::GetDirectoryName($Path)
        try {
            switch ([IO.Path]::GetFileName($Path)) {
                'python.exe' {
                    if (-not [IO.File]::Exists("$dir\pythonw.exe")) { return $false }
                    $probe = "import ensurepip, sys, sysconfig, venv; print(sys.version_info[:2] == (3, 12) and sysconfig.get_platform() == 'win-amd64')"
                    $valid = & $Path -I -B -c $probe 2>$null
                    return ($LASTEXITCODE -eq 0 -and $valid -eq 'True')
                }
                'node.exe' {
                    $version = & $Path --version 2>$null
                    return ($LASTEXITCODE -eq 0 -and $version -match '^v(\d+)\.' -and [int]$Matches[1] -ge 22)
                }
                'ffmpeg.exe' {
                    if (-not [IO.File]::Exists("$dir\ffprobe.exe")) { return $false }
                    $null = & $Path -version 2>$null
                    if ($LASTEXITCODE -ne 0) { return $false }
                    $null = & "$dir\ffprobe.exe" -version 2>$null
                    return ($LASTEXITCODE -eq 0)
                }
            }
        } catch {
            # A broken or incompatible system installation should not prevent private setup.
            return $false
        }
        return $false
    }

    function Install-PrivateTool($Tool, [string]$Destination) {
        $temp = Join-Path $Root ([IO.Path]::GetRandomFileName())
        $archive = Join-Path $temp 'download'
        $unpacked = Join-Path $temp 'unpacked'
        [void][IO.Directory]::CreateDirectory($unpacked)
        try {
            Write-Host "Downloading a private copy of $($Tool.Name)..."
            & "$systemDir\curl.exe" -q --fail --location --proto '=https' --retry 2 --connect-timeout 20 --max-time 600 --silent --show-error --output $archive $Tool.Url
            if ($LASTEXITCODE -ne 0) {
                throw "Download failed (curl exit $LASTEXITCODE). Check internet access to $($Tool.Url) and retry."
            }
            if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $Tool.SHA256) {
                throw 'SHA-256 verification failed. The archive was rejected before extraction.'
            }
            $members = @($Tool.Members | ForEach-Object { "$($Tool.Folder)/$_" })
            & "$systemDir\tar.exe" -xf $archive -C $unpacked --strip-components 1 @members
            if ($LASTEXITCODE -ne 0) { throw "Extraction failed (tar exit $LASTEXITCODE)." }
            if (-not (Test-AppExecutable (Join-Path $unpacked $Tool.Exe))) {
                throw 'The extracted program failed its startup check.'
            }
            if ([IO.Directory]::Exists($Destination)) {
                # Preserve a broken private install until its replacement has passed validation.
                [IO.Directory]::Move($Destination, "$Destination.broken-$([IO.Path]::GetRandomFileName())")
            }
            [IO.Directory]::Move($unpacked, $Destination)
        } catch {
            throw "Could not set up $($Tool.Name). $($_.Exception.Message)"
        } finally {
            Remove-Item -LiteralPath $temp -Force -Recurse -ErrorAction SilentlyContinue
        }
    }

    $resolved = @{}
    foreach ($tool in $tools) {
        $exe = [IO.Path]::GetFileName($tool.Exe)
        if ($MediaOnly -and $exe -ne 'ffmpeg.exe') { continue }
        if ($SkipPython -and $exe -eq 'python.exe') { continue }
        $destination = Join-Path $Root $tool.Folder
        $privateExe = Join-Path $destination $tool.Exe
        $candidates = @()
        if (-not $ForcePortable) {
            # Skip Store aliases. Invoking one can open a prompt or install a global Python.
            $candidates += Get-Command $exe -All -CommandType Application -ErrorAction SilentlyContinue |
                Where-Object { $_.Source -notmatch '\\WindowsApps\\' } |
                Select-Object -ExpandProperty Source
            if ($exe -eq 'python.exe') {
                foreach ($hive in 'HKCU:', 'HKLM:') {
                    $key = "$hive\Software\Python\PythonCore\3.12\InstallPath"
                    $candidates += Get-ItemPropertyValue -LiteralPath $key -Name ExecutablePath -ErrorAction SilentlyContinue
                }
            }
        }
        $candidates += $privateExe
        foreach ($path in $candidates) {
            if (Test-AppExecutable $path) {
                $resolved[$exe] = $path
                break
            }
        }
        if (-not $resolved[$exe]) {
            Install-PrivateTool $tool $destination
            $resolved[$exe] = $privateExe
        }
        Write-Host "  $($tool.Name) ready at $($resolved[$exe])"
    }
    if ($MediaOnly) { return [IO.Path]::GetDirectoryName($resolved['ffmpeg.exe']) }
    [pscustomobject]@{
        Python = $resolved['python.exe']
        MediaDir = [IO.Path]::GetDirectoryName($resolved['ffmpeg.exe'])
        NodeDir = [IO.Path]::GetDirectoryName($resolved['node.exe'])
    }
}
