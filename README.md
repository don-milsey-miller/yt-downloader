# YT Downloader for Windows 11

Save authorized YouTube videos as MP4 and MP3 with an English transcript, or choose MP3 only.
The app runs on your PC and supports single links, lists and channel imports.

## Install and launch

**Windows 11 x64 · Standard user · Internet required**

**[Copy the all-in-one PowerShell command for a new PC](docs/install-from-github.md#new-windows-11-pc)**
to install the latest version from `main`. It works from any folder. Because the repository is private,
GitHub may ask you to sign in.

**Installing a specific version?** Download its Windows ZIP from
[Releases](https://github.com/don-milsey-miller/yt-downloader/releases) and extract it.
Open the folder containing `install.ps1`, right-click a blank area and choose **Open in Terminal**.
Paste this single command into PowerShell.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

Setup finds or installs Python 3.12, Node.js, FFmpeg and FFprobe, installs the app and its libraries,
checks them, creates shortcuts and opens **YT Downloader**. The first install may take several
minutes. No administrator prompt, manual PATH edits or Python environment activation are needed.
The execution policy option applies only to this PowerShell process.

Next time, open **YT Downloader** from Start or the desktop.

![YT Downloader showing the video link editor, format choices and destination](docs/new-download.png)

## Your first download

1. **Paste** a video link. For a batch, enter one link per line, use **Import file** for a UTF-8
   text file or **Add channel** to bring in published video links. You can edit the list before starting.
2. Choose **Video + audio** for MP4, MP3 and a text transcript, or **Audio only** for MP3.
3. Check **Save to** and select **Start download** or press **Ctrl+Enter**.

The default folder is `%USERPROFILE%\Videos\yt_downloader`. Each video gets its own folder
with a Windows-safe title, a short URL fingerprint and a metadata file. The app prefers video
at or below 1080p and checks completed files before reusing them.

The first transcript downloads the selected English speech model. Later runs use the local cache.
Transcription runs on the CPU. **Audio only** skips the model download and transcription.

| Page | What you can do |
| --- | --- |
| **Queue** | Track progress, open completed folders and retry failed links. Pause between videos and resume after reopening. Cancel discards pending work and keeps saved files. |
| **History** | Open any of the last 200 successful desktop downloads. Clearing history leaves the files in place. |
| **Settings** | Choose a transcription model or adjust request pacing. The default delay before a download is 10–20 seconds. |
| **Diagnostics** | Check required tools and open or export logs. Review paths and video IDs before sharing logs. |

## Update, repair or uninstall

- **Update** by closing the app and rerunning the GitHub installer, or running the setup command
  from the latest extracted ZIP. Rerunning an older ZIP reinstalls its version and refreshes libraries.
- **Repair** by rerunning setup. Add `-ForcePortable` to use private copies of the tools even if
  Windows already has them.
- **Remove** the app with **Uninstall YT Downloader** in Start. Downloads, model cache and user
  data are kept. Preferences, history, queue and logs live under `%LOCALAPPDATA%\yt_downloader`.

See [Windows troubleshooting](docs/troubleshooting.md) for help with setup and downloads.

## Command line

The installer leaves the Windows PATH unchanged. To use the installed CLI in PowerShell, locate the
active version once per session.

```powershell
$root = "$env:LOCALAPPDATA\Programs\YT Downloader"
$versionDir = (Get-Content -LiteralPath "$root\active.txt" -Raw).Trim()
$yt = "$root\$versionDir\Scripts\yt-downloader.exe"
& $yt --help
```

```powershell
& $yt "https://www.youtube.com/watch?v=VIDEO_ID"
& $yt --audio-only "URL_1" "URL_2"
& $yt --url-file .\urls.txt --output-dir D:\Videos --model medium.en
& $yt --gui
```

The CLI accepts positional links and a URL file together. Empty lines and comments beginning
with `#` in a file are ignored. Duplicate links are removed. Individual failures let other jobs
continue and return a nonzero exit code. For pacing, see `--request-delay`, `--min-download-delay`,
`--max-download-delay`, `--concurrent-fragments` and `--user-agent`.

## Development

With Python 3.12, Node.js 22 or newer, FFmpeg and FFprobe available, run the following from the repo.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\yt-downloader-gui.exe
```

See the [architecture](docs/architecture.md), [product specification](SPEC.md) and
[Windows release workflow](.github/workflows/release.yml). A matching version tag such as
`v0.3.0` runs the checks and publishes the tested Windows source ZIP and its SHA-256 checksum.

## Responsible use

Only download and process material you own or have permission to use. Respect YouTube's terms,
copyright and privacy. The app does not bypass DRM or access controls.
