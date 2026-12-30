# YT Downloader for Windows 11

**[Download Setup.exe](https://github.com/don-milsey-miller/yt-downloader/releases/latest/download/Setup.exe)** · [Picture guide](docs/start-here.pdf) · [One PowerShell command](#install-from-main)

**First time?** Double-click **Setup.exe** in Downloads. Wait for **YT Downloader** to open.
Next time, double-click **YT Downloader** on the desktop.

## Your first download

Pick one YouTube video you made or have permission to save.

1. **Copy the link.** Open the video on YouTube. Under the video, click **Share**, then **Copy**.
2. **Open YT Downloader.** If it’s already open, click its blue arrow icon at the bottom of your screen. Click **New download** on the left.
3. **Paste one link.** If you see old links, click **Clear** first. Click **Paste**. Look for **1** next to **Video links**.
4. **Choose what to save.** Pick **Music only** to listen or **Video and music** to watch. Want the spoken words in a text file too? Check **Include transcript**.
5. **Click Download once.** The **Queue** page opens. Keep the app open until you see **Complete** next to your video. This can take a few minutes.
6. **Play your file.** Click **Open** next to your video. A folder opens. Double-click the file with `_audio` in its name to listen or `_video` to watch.

**Want to play it again?** Click **History** on the left. Find the title, click **Open** and pick your file.

<details>
<summary>Show me the New download screen</summary>

![YT Downloader showing the video link editor, format choices and destination](docs/new-download.png)

</details>

## If you get stuck

| What you see | What to do |
| --- | --- |
| I can’t find the app | Press the Windows key, type **YT Downloader** and click the app. |
| **Clipboard is empty** or **Check your links** | Go back to the video. [Copy the link again](https://support.google.com/youtube/answer/57741?co=GENIE.Platform%3DDesktop&hl=en), then try step 3. |
| **Waiting** or **In progress** | Give it a few minutes. The first video can take longer. |
| **Transcript failed** | Click **Open** to find your music or video. You can try the transcript again later. |
| **Failed** | Check that your internet works. If yours is the only video in the list, click **Retry failed** once. |
| **Replace saved queue?** | Click **No** to keep the old list. |
| A red **Check setup** message, a password box or another error | Stop here. Leave the message on screen to show a grown-up later. |

---

## Install and launch

**For grown-ups · One-time setup · Windows 11 x64 · Internet required**

Use the Windows account that will run the app. Setup handles all the tools for you.
No GitHub account or administrator access is needed.

1. [Download Setup.exe](https://github.com/don-milsey-miller/yt-downloader/releases/latest/download/Setup.exe).
2. Open **Downloads** and double-click **Setup.exe**. Wait for the progress bar to finish.
3. When the app opens, follow the [six steps](#your-first-download). The desktop shortcut
   **YT Downloader - Start Here** opens the picture guide.

The installer is unsigned. If Windows blocks it, ask the person who manages the PC to
[review the setup instructions](docs/install-from-github.md#new-windows-11-pc).

### Install from main

For the latest source code, use this command. Skip this section if you ran Setup.exe.

1. Press the **Windows** key, type **PowerShell** and open **Windows PowerShell**.
2. Copy the whole line below. Click in PowerShell, press **Ctrl+V**, then **Enter**.
3. Wait for **YT Downloader** to open. The first install can take a few minutes.

```powershell
& ([scriptblock]::Create((Invoke-RestMethod https://raw.githubusercontent.com/don-milsey-miller/yt-downloader/main/scripts/bootstrap.ps1)))
```

The command runs this repository’s [setup script](scripts/bootstrap.ps1) from `main`.
It sets up Python, Node.js, FFmpeg, FFprobe and the app’s libraries for you.
To update from `main`, close the app and run the same command again.

[Back to the six steps](#your-first-download) · [Install from a ZIP](docs/install-from-github.md#install-from-a-zip) · [Help with setup](docs/troubleshooting.md)

<details>
<summary>More about formats, folders and downloading several videos</summary>

| Choice | Files you get |
| --- | --- |
| **Music only** | An MP3 audio file. This is the default on a new PC. |
| **Video and music** | An MP4 video with sound and a separate MP3. |
| **Include transcript** | An English text file with either choice. |

The app remembers your last choice. If you previously saved videos with transcripts,
uncheck **Include transcript** when you only want the video and music.

For several videos, paste one link per line, use **Import file** for a UTF-8 text file
or **Add channel** to bring in published video links. You can edit the list before starting.
Check **Save to** and click **Download** or press **Ctrl+Enter**.

The default folder is `%USERPROFILE%\Videos\yt_downloader`. Each video gets its own folder
with a Windows-safe title, a short URL fingerprint and a metadata file. The app prefers video
at or below 1080p and checks completed files before reusing them.

The first time you request a transcript, the app downloads the speech tools and the selected
English model. This takes extra time and disk space. Later transcripts reuse those files.
The app converts speech to text locally on the CPU.

| Page | What you can do |
| --- | --- |
| **Queue** | Track progress, open completed folders and retry failed links. Pause between videos and resume after reopening. Cancel discards pending work and keeps saved files. |
| **History** | Open any of the last 200 successful desktop downloads. Clearing history leaves the files in place. |
| **Settings** | Choose a transcription model or adjust request pacing. The default delay before a download is 10–20 seconds. |
| **Diagnostics** | Check required tools and open or export logs. Review paths and video IDs before sharing logs. |

</details>

<details>
<summary>Update, repair or uninstall</summary>

## Update, repair or uninstall

- **Update** by closing the app and running the [latest Setup.exe](https://github.com/don-milsey-miller/yt-downloader/releases/latest/download/Setup.exe).
- **Repair** by closing the app and running **Setup.exe** again. You can download a fresh copy
  from **Diagnostics → Get Setup.exe**.
- **Remove** the app with **Uninstall YT Downloader** in Start. Downloads, model cache and user
  data are kept. Preferences, history, queue and logs live under `%LOCALAPPDATA%\yt_downloader`.

See [Windows troubleshooting](docs/troubleshooting.md) for help with setup and downloads.

</details>

<details>
<summary>Command line and development</summary>

## Command line

The installer leaves the Windows PATH unchanged. To use the installed CLI in PowerShell, locate the
active version once per session.

```powershell
$root = "$env:LOCALAPPDATA\Programs\YT Downloader"
$versionDir = Join-Path $root (Get-Content -LiteralPath "$root\active.txt" -Raw).Trim()
$python = Join-Path $versionDir 'python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = Join-Path $versionDir 'Scripts\python.exe' }
& $python -I -m youtube_downloader.cli --help
```

```powershell
& $python -I -m youtube_downloader.cli --no-transcript "https://www.youtube.com/watch?v=VIDEO_ID"
& $python -I -m youtube_downloader.cli --audio-only "URL_1" "URL_2"
& $python -I -m youtube_downloader.cli --audio-only --transcript "URL_1"
& $python -I -m youtube_downloader.cli --url-file .\urls.txt --output-dir D:\Videos --model medium.en
& $python -I -m youtube_downloader.cli --gui
```

The CLI keeps its earlier defaults. It saves MP4, MP3 and a transcript unless you use
`--audio-only` or `--no-transcript`. Add `--transcript` to `--audio-only` for MP3 plus text.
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
`v0.4.0` runs the release checks and publishes the Windows installer and source ZIP.

</details>

## Responsible use

Only download and process material you own or have permission to use. Respect YouTube's terms,
copyright and privacy. The app does not bypass DRM or access controls.
