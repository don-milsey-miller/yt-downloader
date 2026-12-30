# Architecture

YT Downloader 0.4.0 runs locally on Windows 11 x64. Both interfaces use one processing
pipeline for naming, media selection, output validation and transcription.

```text
Qt desktop app ── QueueRunner ──┐
                                ├── Pipeline ── yt-dlp, FFmpeg, faster-whisper
CLI ────────────────────────────┘       │
                                 Per-job metadata
```

## Windows installation

[Setup](../README.md#install-and-launch) runs as the current user. The release installer is a
Windows Forms executable built by `scripts/build-setup.ps1` using the .NET Framework compiler.
It verifies the embedded archive, extracts it into a temporary directory, then starts the
shared installer with `-Prebuilt`. Python, Node.js, the Qt libraries the app uses and the
Python packages are prepared at build time. FFmpeg and FFprobe are checked or provisioned
during installation. The desktop launches from `pythonw.exe` in the new app directory.

For a source install, the one-line PowerShell command loads
[`scripts/bootstrap.ps1`](../scripts/bootstrap.ps1) from the public `main` branch.
The script uses Windows curl to download the `refs/heads/main` ZIP from GitHub over HTTPS
without credentials. It extracts the archive into a temporary folder, runs `install.ps1`
and removes that folder on exit. An extracted release ZIP can run `install.ps1` directly.

1. The installer checks the installation marker and locks it during setup. The default
   directory is `%LOCALAPPDATA%\Programs\YT Downloader`.
2. `scripts/Dependencies.ps1` looks for compatible Python 3.12 x64, Node.js 22 or newer,
   FFmpeg and FFprobe. It verifies pinned SHA-256 hashes before unpacking missing tools
   under `tools`. The `-ForcePortable` option skips system copies.
3. Setup stages the prebuilt runtime or creates a virtual environment in a fresh `app-*` directory.
   `scripts/verify_install.py` configures the environment's process-local `PATH`, checks
   dependencies and initializes Qt offscreen.
4. After verification, setup creates shortcuts, switches `active.txt` to the new directory
   and starts the app. If the desktop detects missing tools, `repair-tools.ps1` tries to
   restore them and records the paths for the next launch. Rerunning setup with updated source replaces the previous environment.
   The installed `uninstall.ps1` removes the app, private tools and matching shortcuts.

## Desktop app and user data

`gui.py` coordinates the main window. A per-user `desktop.lock` prevents two desktop
instances from writing the same queue. `pages.py` defines New download, Queue, History,
Settings and Diagnostics. `widgets.py` and `appearance.py` provide shared Qt controls,
icons and styling. The GUI uses Qt for Python (`PySide6-Essentials`).

Application data lives under `%LOCALAPPDATA%\yt_downloader`, separate from the install.

| Location | Owner | Contents |
| --- | --- | --- |
| `settings.json` | `config.py` | Destination, format, model, request pacing, fragment count and optional User-Agent |
| `queue.json` | `state.py` | Submitted URLs, next job index, queue status and update time |
| `history.json` | `history.py` | Up to 200 successful GUI jobs, newest first, one entry per output folder |
| `logs` | `logging_config.py` | Rotating diagnostic logs with YouTube query parameters filtered |

Clearing history removes only the index. Job metadata stays with the files in the chosen
output directory. CLI jobs use command-line settings and do not enter desktop history.

## Processing

- `urls.py` collects, deduplicates, and validates YouTube URLs.
- `naming.py` normalizes titles into Unicode-aware, Windows-safe snake case.
- `pipeline.py` checks FFmpeg, FFprobe, Node.js and output write access once per batch.
- `downloader.py` retrieves metadata and hands it to the download stage for format selection.
  yt-dlp can request fresh metadata if the original result has expired. Channel lookup
  separately enumerates published links without fetching media.
- `media.py` validates media, guarantees an MP4 container, and extracts MP3 audio.
- `transcriber.py` lazily loads one Whisper model and writes UTF-8 paragraphs atomically.
- `state.py` owns job paths, metadata persistence and completed-file validation.

In **Music only**, yt-dlp selects the best audio stream and FFmpeg converts it directly to
MP3. The desktop defaults to this mode without a transcript. Both formats can add a transcript.
The CLI keeps its previous video-with-transcript default.

On first use, `speech.py` checks for the speech extra or installs wheels in an isolated staging
directory. A separate process validates the speech decoder before publishing its cache in the
user data folder. The English model downloads separately. If the transcript fails, the queue
offers a retry and still opens saved media. Existing settings and saved jobs retain their format.

## Video format policy

The selector uses the first available format.

1. Separate MP4 video at or below 1080p plus M4A audio.
2. Combined MP4 at or below 1080p.
3. Best separate streams at or below 1080p.
4. Best combined stream at or below 1080p.
5. Best available streams without a height restriction.

yt-dlp and FFmpeg merge separate streams. If the result is not MP4, the application first attempts
a lossless remux. It uses H.264/AAC transcoding only when the source codecs cannot be copied into an
MP4 container.

## Resume model

The pipeline checks the output of each stage before deciding to skip it.

- Video must be a nonempty, probeable MP4.
- MP3 duration must match the video within the greater of 1% or two seconds. Audio-only
  jobs compare against the source duration when available.
- Transcript must be nonempty UTF-8 text and must have been made by the currently selected model.

Metadata is written with a temporary file followed by an atomic replacement. Media and transcript
outputs also use temporary or partial files where applicable, so interrupted work is not marked
complete.

## Queue and threading

The CLI runs synchronously. The GUI creates one `QueueRunner` per start or resume attempt.
The worker checks prerequisites before writing a checkpoint. A failed check leaves an
existing queue intact. Queued Qt signals deliver progress and per-job results to the main
thread. A handled job error advances the checkpoint and the batch continues. An unexpected
failure leaves the current job pending.

Pause takes effect between jobs. On resume, the worker checks that the pending URLs match
the saved queue. Cancellation is checked between stages and during download or transcription
progress. Completing or cancelling an active queue or discarding a paused queue removes its
checkpoint. Per-job files remain available for later validation and reuse.

## Request pacing

The downloader passes yt-dlp a delay between extraction requests, a randomized minimum/maximum
delay before downloads, and a fragment-concurrency limit. Conservative defaults are 0.75 seconds,
10–20 seconds, and one fragment. An optional user-provided User-Agent is sent as an HTTP header.
Rate-limit and bot-challenge error text is recognized and replaced with actionable local guidance.
No proxy, cookie extraction, or external bypass mechanism is implemented.

## Security boundaries

- Only HTTP(S) URLs on recognized YouTube hosts are accepted.
- User-controlled titles are never interpolated into shell command strings.
- FFmpeg is invoked with argument arrays and subprocess output is captured.
- Windows-invalid characters and reserved device names are removed from generated paths.
- Playlists are disabled so each input URL maps to one job directory.

## CI and releases

[Windows CI](../.github/workflows/tests.yml) runs Ruff and pytest. In parallel, it creates
a source ZIP from tracked files with `git archive` and computes its SHA-256 checksum.
A separate Windows job verifies the archive, installs private tools using Windows PowerShell
5.1 into a path containing spaces, checks the installed version and entry points, updates
using PowerShell 7 and uninstalls. Automatic launch and shortcuts are disabled in CI.
A separate job builds Setup.exe, tests installation with a restricted PATH, removes a helper
and verifies its automatic recovery. It also checks the first speech installation, upgrade and
uninstall before making the executable available to the release workflow.

For a `v*` tag, [the release workflow](../.github/workflows/release.yml) calls the same checks.
The tag must match `pyproject.toml`. Only the publish job gets write permission, and it
publishes the tested installer, source archive, both checksums and the picture guide.
