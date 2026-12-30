# Install YT Downloader

## New Windows 11 PC

Use the Windows account that will run the app. You need Windows 11 x64 and an internet connection.
Setup works without a GitHub account, Git or administrator access.

1. [Download Setup.exe](https://github.com/don-milsey-miller/yt-downloader/releases/latest/download/Setup.exe).
2. Go to **Downloads** and double-click **Setup.exe**.
3. Wait for the progress bar to finish. **YT Downloader** opens automatically.

Keep your internet connection on. The installer includes Python, Node.js and the app.
It checks for FFmpeg and FFprobe and downloads a verified copy if needed.
The app downloads the speech tools only when you ask for a transcript.

This Windows installer is unsigned. If Windows blocks the download or the installer,
ask the person who manages the PC to review it.

**Next time**, double-click **YT Downloader** on the desktop. For help, double-click
**YT Downloader - Start Here** to open the [one-page picture guide](start-here.pdf).

**To update or repair**, close YT Downloader and run the latest **Setup.exe** again.
Your saved media, history and settings stay in place.

## Install from main

This option installs the newest source code from GitHub. If you already used Setup.exe,
you can skip this section.

1. Press the **Windows** key, type **PowerShell** and open **Windows PowerShell**.
2. Click the **Copy** button at the top right of the code box below.
3. Click in PowerShell, press **Ctrl+V**, then **Enter**.

```powershell
& ([scriptblock]::Create((Invoke-RestMethod https://raw.githubusercontent.com/don-milsey-miller/yt-downloader/main/scripts/bootstrap.ps1)))
```

Leave PowerShell open while setup runs. After a few minutes **YT Downloader** opens.
To update from `main`, close the app and run the same command again.

PowerShell runs [the setup script](../scripts/bootstrap.ps1) from the public `main` branch.
Only run it if you trust this repository. It downloads the latest source from `main` and
starts [install.ps1](../install.ps1). Setup finds or installs Python 3.12, Node.js, FFmpeg
and FFprobe, installs the Python packages, checks the app and creates desktop and Start menu shortcuts.

## Install from a ZIP

Use this option for source code from a specific release or if you already have the ZIP.

1. Under [Releases](https://github.com/don-milsey-miller/yt-downloader/releases), pick a version and download the file ending in `-windows.zip`.
2. Right-click the ZIP and choose **Extract All**, then **Extract**.
3. Open the folder containing `install.ps1`. Right-click a blank spot and choose **Open in Terminal**.
4. Paste this command into PowerShell and press **Enter**.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

This runs the version in that folder. The execution policy option applies only to that process.

[Help with setup](troubleshooting.md) · [Your first download](../README.md#your-first-download)
