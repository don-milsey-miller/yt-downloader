# YT Downloader for Windows 11

**[Open the one-page picture guide](docs/start-here.pdf)** · [Install with one PowerShell command](#install-and-launch)

## Your first download

Pick one YouTube video you made or have permission to save.

1. **Copy the link.** Open the video on YouTube. Under the video, click **Share**, then **Copy**.
2. **Open the app.** Double-click **YT Downloader** on the desktop. If it’s already open, click its blue arrow icon at the bottom of your screen. Click **New download** on the left.
3. **Paste one link.** If you see old links, click **Clear** first. Click **Paste**. Look for **1** next to **Video links**.
4. **Choose what to save.** Click **Audio only** to listen or **Video + audio** to watch. Leave **Save to** as it is.
5. **Start the download.** Click **Start download** once. The **Queue** page opens. Keep the app open until you see **Complete** next to your video. This can take a few minutes.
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
| **Failed** | Check that your internet works. If yours is the only video in the list, click **Retry failed** once. |
| **Replace saved queue?** | Click **No** to keep the old list. |
| A red **Check setup** message, a password box or another error | Stop here. Leave the message on screen to show a grown-up later. |

---

## Install and launch

**For grown-ups · One-time setup · Windows 11 x64 · Internet required**

Use the Windows account that will run the app. No GitHub account or administrator access is needed.

1. Press the **Windows** key, type **PowerShell** and open **Windows PowerShell**.
2. Copy the whole line below. Click in PowerShell, press **Ctrl+V**, then **Enter**.
3. Wait for **YT Downloader** to open. The first install can take a few minutes.

```powershell
& ([scriptblock]::Create((Invoke-RestMethod https://raw.githubusercontent.com/don-milsey-miller/yt-downloader/main/scripts/bootstrap.ps1)))
```

**Next time**, double-click **YT Downloader** on the desktop. Save the
[picture guide](docs/start-here.pdf) there or print a copy for your child.

The command runs this repository’s [setup script](scripts/bootstrap.ps1) from `main`.
To update, close the app and run the same command again.

[Back to the six steps](#your-first-download) · [Install from a ZIP](docs/install-from-github.md#install-from-a-zip) · [Help with setup](docs/troubleshooting.md)

<details>
<summary>More about formats, folders and downloading several videos</summary>

**Video + audio** saves an MP4 video, an MP3 audio file and an English transcript.
**Audio only** saves an MP3. For several videos, paste one link per line, use **Import file**
for a UTF-8 text file or **Add channel** to bring in published video links. You can edit the list
before starting. Check **Save to** and click **Start download** or press **Ctrl+Enter**.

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

</details>

<details>
<summary>Update, repair or uninstall</summary>

## Update, repair or uninstall

- **Update** by closing the app and rerunning the [one-line installer](#install-and-launch).
  Rerunning an older ZIP reinstalls its version and refreshes libraries.
- **Repair** by rerunning setup. With the [ZIP installer](docs/install-from-github.md#install-from-a-zip),
  add `-ForcePortable` to use private copies of the tools even if Windows already has them.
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

</details>

## Responsible use

Only download and process material you own or have permission to use. Respect YouTube's terms,
copyright and privacy. The app does not bypass DRM or access controls.
