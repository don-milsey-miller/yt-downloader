# Install from the private GitHub repository

## New Windows 11 PC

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
