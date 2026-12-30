# Install from the private GitHub repository

## New Windows 11 PC

Open **PowerShell** and use the copy button on the code block below. Paste once and press Enter.
This is a single command that runs from any folder. It includes the setup steps so you can read
them before running it. No Git, GitHub CLI or manual file download is required.

If you see a GitHub sign-in prompt, use the link and code displayed in the terminal with an
account that can read the repository. The command uses the GitHub CLI credential store.
To update from this preview branch, close the app and rerun the command.

```powershell
& {
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9._/-]*$')]
    [string]$Ref = 'main',
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
$tempRoot = Get-Item -LiteralPath ([IO.Path]::GetTempPath())
$name = 'yt-downloader-' + [guid]::NewGuid().ToString('N')
$work = New-Item -ItemType Directory -Path (Join-Path $tempRoot.FullName $name)

try {
    $existing = Get-Command gh.exe -CommandType Application -ErrorAction Ignore | Select-Object -First 1
    if ($existing) {
        $cli = $existing.Path
    } else {
        Write-Host 'Downloading a temporary copy of GitHub CLI to access the private repository...'
        $archive = Join-Path $work.FullName 'gh.zip'
        $uri = 'https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_windows_amd64.zip'
        $hash = 'fbf16c540c4c167fd0b55da15e52cd62ee47a36bdb54e3092583699eff301ef7'
        curl.exe -q --proto '=https' -fsSL --retry 2 -o $archive $uri
        if ($LASTEXITCODE -or (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $hash) {
            throw 'The GitHub CLI download failed verification. Check your connection and retry.'
        }
        tar.exe -xf $archive -C $work.FullName bin/gh.exe
        if ($LASTEXITCODE) { throw 'Could not extract GitHub CLI.' }
        $cli = Join-Path $work.FullName 'bin\gh.exe'
    }

    $authStatus = & {
        $ErrorActionPreference = 'Continue'
        & $cli auth status -h github.com *> $null
        $LASTEXITCODE
    }
    if ($authStatus) {
        Write-Host 'Sign in to GitHub using the one-time code and browser link below.'
        # Noninteractive input skips Git configuration prompts, even on PCs without Git.
        '' | & $cli auth login --hostname github.com --web
        if ($LASTEXITCODE) { throw 'GitHub sign-in was not completed.' }
    }

    Write-Host "Downloading yt-downloader ($Ref)..."
    $source = Join-Path $work.FullName 'source.zip'
    $api = "api --hostname github.com repos/don-milsey-miller/yt-downloader/zipball/$Ref"
    # Redirect directly to a file. A PowerShell 5.1 pipeline would corrupt binary ZIP data.
    $download = Start-Process -FilePath $cli -ArgumentList $api -WorkingDirectory $work.FullName `
        -NoNewWindow -Wait -PassThru -RedirectStandardOutput $source
    if ($download.ExitCode) {
        throw "Download failed. Check that your GitHub account has access to yt-downloader and '$Ref' exists."
    }
    $app = New-Item -ItemType Directory -Path (Join-Path $work.FullName 'app')
    tar.exe -xf $source -C $app.FullName --strip-components 1
    $installer = Join-Path $app.FullName 'install.ps1'
    if ($LASTEXITCODE -or -not (Test-Path -LiteralPath $installer -PathType Leaf)) {
        throw 'The repository archive is incomplete or this revision does not contain install.ps1.'
    }
    $options = @()
    if ($NoLaunch) { $options += '-NoLaunch' }
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer @options
    if ($LASTEXITCODE) { throw 'Installation failed. Review the message above and retry.' }
} finally {
    if ($work.FullName -eq [IO.Path]::Combine($tempRoot.FullName, $name)) {
        Remove-Item -LiteralPath $work.FullName -Recurse -Force
    }
}
} -Ref codex/windows-onboarding
```

## Prefer a shorter command with a downloaded script?

Sign in to GitHub in your browser and open [bootstrap.ps1](../scripts/bootstrap.ps1).
Choose **Download raw file** and save it in Downloads. Then paste this command into PowerShell
from any directory.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$HOME\Downloads\bootstrap.ps1" -Ref codex/windows-onboarding
```

You can inspect the script before running it. It uses an existing GitHub CLI sign-in or downloads
a temporary, SHA-256-verified GitHub CLI. If prompted, open the sign-in link and enter the one-time
code in your browser. Use an account with read access to this repository. No Git installation or
personal access token in the command is required.

The script retrieves the Windows preview from `codex/windows-onboarding`, runs
[install.ps1](../install.ps1) and removes its temporary files. The app, shortcuts and GitHub CLI
sign-in stay in place. Close the app and repeat the command to update. You can replace the branch
with a trusted release tag containing the installer.

## Already signed in with GitHub CLI and Git

On a PC with Git and an authenticated GitHub CLI, this command downloads the repository and runs
setup without a browser download. It keeps the source in a new folder under Downloads.

```powershell
& { $dir = "$HOME\Downloads\yt-downloader-$(New-Guid)"; gh repo clone don-milsey-miller/yt-downloader $dir -- --depth 1 --branch codex/windows-onboarding; if ($LASTEXITCODE -eq 0) { powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$dir\install.ps1" } }
```

If you already have the extracted source, use the shorter [local setup command](../README.md#install-and-launch).
