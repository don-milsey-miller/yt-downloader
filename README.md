# yt-downloader

A local Windows application that downloads authorized YouTube videos, creates MP3 audio files,
and produces plain-text English transcripts with `faster-whisper`.

The project provides both a command-line interface and a Tkinter desktop interface. Every URL is
stored in its own Unicode-aware, snake-case directory, and completed stages are validated and
skipped on later runs.

## Features

- Prefers the best available video at or below 1080p.
- Falls back to the highest available quality when no suitable 1080p-or-lower stream exists.
- Always produces an MP4, remuxing first and transcoding only when necessary.
- Extracts a high-quality variable-bitrate MP3 with FFmpeg.
- Offers an audio-only mode that downloads MP3 music without retaining video or transcribing it.
- Transcribes English locally with `faster-whisper` and the `small.en` model.
- Accepts one URL, multiple URL arguments, or a UTF-8 text file of URLs.
- Includes a Windows desktop GUI.
- Retains Unicode letters while creating snake-case, Windows-safe names.
- Saves per-job metadata and resumes without repeating valid completed work.
- Pauses a multi-URL GUI queue safely between videos and resumes it after an app restart.
- Uses configurable request pacing and conservative single-fragment downloads to reduce rate-limit
  pressure.

## Requirements

- Windows 11 (the initial supported platform)
- Python 3.11 or newer
- [FFmpeg](https://ffmpeg.org/) with `ffmpeg` and `ffprobe` available on `PATH`
- Internet access for YouTube downloads and the first model download
- A supported JavaScript runtime for yt-dlp; Node.js is already suitable on the target workstation

The default transcription configuration is CPU inference with INT8 quantization. NVIDIA CUDA is
not required.

## Installation

Open PowerShell in the repository and create an isolated environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Confirm the external media tools are visible:

```powershell
ffmpeg -version
ffprobe -version
node --version
```

The application explicitly enables Node.js for yt-dlp. Install the current Node.js LTS release
for your user account and restart the application if `node --version` is not recognized. No
administrator privileges are required when using a per-user installation.

The first transcription downloads the `small.en` model into the normal Hugging Face cache. Later
runs reuse that local model.

## Command-line usage

Process one URL:

```powershell
yt-downloader "https://www.youtube.com/watch?v=VIDEO_ID"
```

Download only an MP3, without keeping a video or running speech-to-text:

```powershell
yt-downloader --audio-only "https://www.youtube.com/watch?v=VIDEO_ID"
```

By default, output is saved under `%USERPROFILE%\Videos\yt_downloader`, a per-user folder that
does not require administrator privileges. The GUI shows this location and allows it to be changed.

Process multiple URLs:

```powershell
yt-downloader "URL_1" "URL_2" "URL_3"
```

Process a text file containing one URL per line:

```powershell
yt-downloader --url-file .\urls.txt
```

Blank lines and lines beginning with `#` in a URL file are ignored. Change the output location or
select the larger English model with:

```powershell
yt-downloader --output-dir D:\youtube_downloads --model medium.en "URL"
```

Run `yt-downloader --help` for all options.

The CLI defaults to 0.75 seconds between extraction requests, a randomized 10–20 second delay
before each download, and one concurrent media fragment. Use `--request-delay`,
`--min-download-delay`, `--max-download-delay`, and `--concurrent-fragments` to tune these values.
`--user-agent` accepts the current User-Agent string from your own browser when needed.

## Desktop usage

Start the desktop interface using either command:

```powershell
yt-downloader-gui
```

```powershell
yt-downloader --gui
```

Paste one URL per line or import a `.txt` file. To build the list from a creator, paste their
YouTube profile or channel URL (for example, `https://www.youtube.com/@handle`) and choose
**Load published videos**. The app reads the profile without downloading media and adds every
available published video URL to the multiline URL field, preserving URLs already there.

Select the destination and transcription model, and optionally select
**Audio only (skip video and transcription)** before choosing **Start**.
Cancellation takes effect between stages or while yt-dlp/Whisper reports progress; an FFmpeg
conversion already in progress is allowed to finish safely.

For multiple URLs, **Pause** records a pause request while the current video continues safely. At
the next job boundary the status changes to **Paused**, the remaining queue is saved, and the
button changes to **Resume**. The saved queue remains available after closing and reopening the
GUI. **Cancel** still stops the active work and discards the queue.

Open **File → Settings** to adjust request pacing without adding controls to the main application
window. The dialog saves its values under `%LOCALAPPDATA%\yt_downloader\settings.json`. Its
defaults match yt-dlp's conservative sleep preset. An optional User-Agent should come from the
user's current browser; the app does not use proxies or third-party anti-detection services.

## Output layout

For a video titled `Café Interview`, output resembles:

```text
%USERPROFILE%/Videos/yt_downloader/
└── café_interview_91b37e2a/
    ├── café_interview_video.mp4
    ├── café_interview_audio.mp3
    ├── café_interview_transcript.txt
    └── café_interview_metadata.json
```

The eight-character suffix is a stable URL fingerprint that prevents collisions between videos
with the same title. The metadata file records source information, output names, completion times,
durations, and the transcription model.

On a rerun, the application checks the media container, duration, transcript contents, and model
name before skipping work. Changing from `small.en` to `medium.en` reuses the video and MP3 but
creates a new transcript with the selected model.

Audio-only jobs contain the MP3 and metadata files only. They do not download or retain an MP4 and
do not load a Whisper model or create a transcript.

When processing multiple URLs, a failure is reported for that job and the remaining URLs continue.
The CLI returns a nonzero exit code if any job fails.

## Diagnostic logs

The application writes UTF-8 diagnostic logs without requiring administrator privileges:

```text
%LOCALAPPDATA%\yt_downloader\logs\yt_downloader.log
```

Logs rotate at 5 MB with five backups. They record application versions, stage timing, skips,
model loading, transcription progress, yt-dlp warnings, FFmpeg failures, and unexpected exception
tracebacks. Tracking and sharing parameters are removed from logged YouTube URLs. The GUI provides
**Open logs** and **Export log…** buttons; CLI failures also print the log location.

GUI queue checkpoints are stored separately at `%LOCALAPPDATA%\yt_downloader\queue.json` and are
removed automatically when a queue completes or is cancelled.

## Development

```powershell
python -m pytest
python -m ruff check .
```

See [docs/architecture.md](docs/architecture.md) for component and resume-flow details and
[docs/troubleshooting.md](docs/troubleshooting.md) for common Windows issues.
The normative product and technical requirements are defined in [SPEC.md](SPEC.md).

## Responsible use

Use this project only for videos you own or are authorized to download and process. You are
responsible for complying with YouTube's terms, copyright, privacy requirements, and applicable
law. The application does not bypass DRM or access controls.
