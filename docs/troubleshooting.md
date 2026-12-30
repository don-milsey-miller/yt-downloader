# Windows 11 troubleshooting

For help saving or finding a video, try the [picture guide](start-here.pdf) or
[quick fixes](../README.md#if-you-get-stuck) first. The setup steps below are for grown-ups.

## Installation or update stopped

Close YT Downloader, then rerun the [PowerShell setup command](../README.md#install-and-launch) as your regular
Windows user. The same command installs, updates or repairs the app. If you downloaded a ZIP,
extract the latest version first. Run this command in the folder containing `install.ps1`.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

| Message or symptom | What to do |
| --- | --- |
| GitHub asks you to sign in | Close the old installer. Copy the [current command](../README.md#install-and-launch). Setup needs no password or code. |
| PowerShell cannot download the setup script or app | Check your connection to `raw.githubusercontent.com` and `codeload.github.com`. You can also [install from a ZIP](install-from-github.md#install-from-a-zip). |
| PowerShell cannot find `install.ps1` | Extract the ZIP and open the inner `yt-downloader` folder. Keep `scripts`, `src` and `pyproject.toml` with the installer. |
| A download or SHA-256 check fails | Check your connection and retry with the latest setup files. Leave verification enabled. If the failure repeats, record the name of the failed component and the error. |
| Setup asks for an empty directory | Keep existing files in place and choose an empty folder with `-InstallDir`. The default is `%LOCALAPPDATA%\Programs\YT Downloader`. |
| The app is already running | Switch to the open window. Let the current job finish, or pause a multi-video queue and wait for **Paused** before closing it. |

Setup opens the app. For later launches, choose **YT Downloader** in Start or on the desktop.
To remove the app, close it and choose **Uninstall YT Downloader** in Start. Your downloads,
history, settings and queue stay in their usual locations.

## The sidebar shows “Check setup”

Open **Diagnostics** and select **Check again**. It checks FFmpeg, FFprobe and Node.js.
If a tool is missing, rerun setup. The installer can provide private copies, so these tools
may work in the app even when PowerShell cannot find them.

If a system tool keeps failing, run the following from the extracted source folder to use
the app's private tools.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -ForcePortable
```

## Downloads will not start

- **Check your links** appears when a line is invalid. Use one video link per line.
  Choose **Add channel** for a channel address. Files for **Import file** must use UTF-8.
- If the folder is unavailable or read-only, choose **New download → Change** and select
  a writable folder. The default is `%USERPROFILE%\Videos\yt_downloader`.
- A failed setup check leaves any saved queue in place. Fix the issue, then choose
  **Queue → Resume** for that queue or return to **New download** for a new batch.

## Some videos failed

Select the failed row in **Queue** to read the error. After the batch finishes, use
**Retry failed** to process those links again. **Open** on each completed row opens its folder.

- **HTTP 403** means the server refused the request. Check that you have permission to access
  the video. If the video is available, close the app and rerun setup to refresh yt-dlp.
- **HTTP 429 or a bot challenge** means you should pause the queue and wait before retrying.
  In **Settings**, increase the delays, keep **Concurrent fragments** at 1 and select
  **Save settings**. The maximum download delay must be at least the minimum.

## The queue is paused or taking a long time

**Pause** finishes the current video before saving the remaining links. Reopen the app and
choose **Resume** to continue. **Cancel** stops active work as soon as the current operation
allows. **Discard** removes a saved queue. Neither action deletes completed files.

The default wait before each download is 10–20 seconds. The first transcript for a model
requires a separate download. The app then transcribes locally on the CPU. Choose
**Settings → Standard** for the smaller English model, or **Audio only** on **New download**
when you only need an MP3.

## Finding previous downloads

Choose **History → Open** beside a completed job. History lists up to 200 recent successful
desktop downloads, keeping one entry per output folder. **Clear history** removes the list
and leaves files on disk. CLI jobs are separate from this list.

Reusing a job requires the same destination, title and URL. The app checks the files again
and recreates missing or invalid stages. Changing the model regenerates the transcript while
reusing valid media.

## Sharing a diagnostic log

Open **Diagnostics → Export log** to copy the current log. **Open logs** takes you to
`%LOCALAPPDATA%\yt_downloader\logs`. The active file is `yt_downloader.log`. Numbered files
contain older messages. Review paths, usernames and video identifiers before sharing a log.
Keep passwords, sign-in codes and tokens private.
