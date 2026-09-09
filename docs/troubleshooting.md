# Windows troubleshooting

## Finding diagnostic logs

Persistent logs are stored in:

```text
%LOCALAPPDATA%\yt_downloader\logs
```

Use **Open logs** in the GUI to open this folder or **Export log…** to copy the active log for
review. The active file is `yt_downloader.log`; numbered files are older rotations. Logs include
local paths and video identifiers, but YouTube tracking/query parameters are removed. Review a log
before sharing it if local usernames or paths are sensitive.

## Access is denied for the output directory

The default output folder is `%USERPROFILE%\Videos\yt_downloader`, which is writable without
administrator rights. Do not select protected locations such as `C:\Windows`, `C:\Program Files`,
or their subdirectories. If an older running GUI shows `C:\Windows\System32\downloads`, close and
restart it after updating the application, or use **Browse** to select a folder under your profile.

## `ffmpeg` or `ffprobe` is missing

Both executables must be on `PATH`. Open a new PowerShell window after changing `PATH`, then run:

```powershell
Get-Command ffmpeg
Get-Command ffprobe
```

The Python package named `ffmpeg` is not a replacement for the executables.

## YouTube extraction suddenly fails

YouTube changes frequently. Update yt-dlp inside the virtual environment:

```powershell
python -m pip install --upgrade "yt-dlp[default]"
```

Also confirm that Node.js is available with `node --version`. The application explicitly passes the
detected Node.js runtime to yt-dlp. If it is missing, install the current Node.js LTS release for
your user account, open a new terminal, and restart the application. Administrator privileges are
not required for a per-user installation. Do not submit cookies, passwords, or private account
information in bug reports.

## Metadata is read but the download fails with HTTP 403

A job that logs `event=metadata_complete` and then fails with
`unable to download video data: HTTP Error 403: Forbidden` is almost always a yt-dlp release that
has fallen behind YouTube's current extraction requirements. Only the media URLs are rejected, so
titles and durations still resolve, and other videos may keep working — YouTube enforces this per
video. Update yt-dlp inside the virtual environment and retry:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade "yt-dlp[default]"
```

Raising the request or download delays does not help here; the request is refused, not throttled.

## YouTube reports HTTP 429 or asks to confirm you are not a bot

Stop or pause the queue and wait before retrying. Repeated immediate retries usually increase the
rate-limit pressure. Open **File → Settings** in the GUI, increase the request delay and the
minimum/maximum download delay, keep concurrent fragments at `1`, save, and retry later.

If YouTube accepts normal requests in your browser but yt-dlp still receives a challenge, enter the
current User-Agent from that same browser. Update it when the browser updates. The application does
not offer proxies or third-party bypass services. A persistent block or CAPTCHA must be resolved
with YouTube; pacing reduces request pressure but cannot guarantee that a service will not rate
limit an IP address.

## A paused queue is waiting

The GUI changes **Pause** to **Resume** only after the active video finishes and the queue
checkpoint is safely written. Closing the app after that point is safe. On the next launch, choose
**Resume** to continue the remaining URLs. Choosing **Cancel** while work is active intentionally
discards the saved queue.

## The first transcription appears slow

The first run downloads the `small.en` model. Subsequent runs use the cached copy. Transcription on
the supported AMD workstation uses CPU/INT8 inference; high CPU usage during this stage is expected.

## A job is processed again

The application intentionally regenerates an artifact if it is empty, cannot be probed, has a
duration mismatch, or was transcribed with a different model. Inspect the job's `_metadata.json`
file for recorded stage state.

## PowerShell blocks virtual-environment activation

You can run commands without activating the environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
```

## Filename behavior

Unicode letters are retained. Punctuation and whitespace become underscores. Windows device names,
trailing periods, and trailing spaces are avoided. Very long titles are shortened to keep output
paths manageable.
