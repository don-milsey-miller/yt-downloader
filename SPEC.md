# yt-downloader Product and Technical Specification

Applies to YT Downloader 0.4.0 for Windows 11 x64.

## 1. Purpose

YT Downloader processes authorized YouTube links locally. **Music only** saves an MP3.
**Video and music** saves an MP4 and an MP3. **Include transcript** optionally adds an English
text file to either choice. Both modes save job metadata. The desktop app and command-line interface share the same processing pipeline.

The application is intended for personal, local use. Users are responsible for ensuring they own
or are authorized to download and process each video and for complying with YouTube's terms,
copyright, privacy requirements, and applicable law.

## 2. Goals

The application MUST meet the following goals. Steps 1–4 cover video with a transcript.

1. Download a single YouTube video at a preferred maximum resolution of 1080p.
2. Guarantee an MP4 output, using the highest available quality when no suitable 1080p-or-lower
   format exists.
3. Extract high-quality MP3 audio from the downloaded MP4.
4. Transcribe English speech locally with `faster-whisper` and `small.en` by default.
5. Store each source URL in a separate, deterministic directory.
6. Use Unicode-preserving, Windows-safe snake-case names.
7. Avoid repeating valid completed work.
8. Run as a standard Windows user without administrator privileges.
9. Provide persistent, privacy-conscious diagnostic logs.
10. Expose equivalent processing behavior through a CLI and desktop GUI.
11. Install and launch with one PowerShell command. Repeating the command with updated source
    MUST update the app without deleting user data.
12. Support MP3-only jobs without downloading a video stream or loading a transcription model.

## 3. Supported environment

### 3.1 Operating environment

- Windows 11 x64 with Windows PowerShell 5.1 or PowerShell 7.
- Internet access for setup, YouTube requests and the first download of each transcription model.
- The installer provisions Python 3.12 x64, Node.js, FFmpeg and FFprobe. The Python package
  requires Python 3.11 or later for manual development environments.
- The PowerShell installer MUST pull from `main` without a GitHub account, token, Git or GitHub CLI.

### 3.2 Target workstation defaults

Transcription defaults to CPU execution with INT8 quantization and MUST NOT require NVIDIA CUDA.

### 3.3 Python dependencies

- `yt-dlp[default]` performs metadata extraction and media download.
- `faster-whisper` performs local speech-to-text inference.
- Qt for Python (`PySide6-Essentials`) provides the desktop interface.

### 3.4 Installation, update and removal

The Windows release MUST include a per-user Setup.exe with progress, prebuilt application
libraries and a picture guide. It MUST check for compatible media tools and supply missing
ones. The installer MUST keep the speech libraries out of the base package.

The [setup command](README.md#install-and-launch) MUST work under a standard user account. Users with an
extracted source ZIP can run the installer directly from its folder.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

By default, setup MUST install under `%LOCALAPPDATA%\Programs\YT Downloader`, create desktop
and Start menu shortcuts, and open the app. Setup MUST reuse compatible tools or verify the
SHA-256 digests of private runtime downloads before extraction. It MUST leave the system and
user `PATH` unchanged.

Updates MUST verify the new environment before activating it. **Uninstall YT Downloader**
MUST remove the installed app and its shortcuts while preserving downloads, settings,
history, queued work and logs stored outside the install directory.

## 4. Functional requirements

### FR-1: Input collection

The CLI MUST accept one or more positional YouTube URLs, a UTF-8 text file with an optional
BOM through `--url-file`, or both in one invocation.

The GUI MUST accept one URL per line, imports from a `.txt` file and profile or channel
addresses through **Add channel**. This lookup MUST add published video links to the editor
without starting downloads.

URL-file parsing MUST ignore blank lines and lines whose first non-whitespace character is `#`.
Duplicate URL strings MUST be removed while preserving their first-seen order.

### FR-2: URL validation

Video links MUST use HTTP or HTTPS on `youtube.com`, `www.youtube.com`, `m.youtube.com`,
`music.youtube.com`, `youtu.be` or `www.youtu.be`.

The URL path MUST identify content. Root-only URLs MUST be rejected. Playlists MUST be disabled so
one accepted input produces no more than one job directory.

### FR-3: Output location and permissions

Both interfaces MUST default to `%USERPROFILE%\Videos\yt_downloader` and support choosing
another folder. Before the first job, the pipeline MUST check FFmpeg, FFprobe and Node.js,
create the output root if needed and verify that it is writable. A setup failure MUST stop
the batch without advancing or replacing a saved queue. An output failure MUST suggest a
writable user folder.

### FR-4: Metadata retrieval

Before downloading media, the application MUST retrieve metadata for exactly one video. Job
metadata SHOULD retain the original URL, YouTube video ID, title, uploader, duration and upload
date.

Metadata failures MUST prevent later stages for that URL but MUST NOT prevent other URLs in the
same batch from running.

### FR-5: Directory and file naming

The job directory MUST follow `<snake_case_title>_<url_fingerprint>`. The fingerprint is
the first eight lowercase hexadecimal characters of the SHA-256 hash of the trimmed URL.

The title stem MUST use Unicode NFKC normalization and case folding, keeping letters, numbers
and combining marks. Other character runs become one underscore. The stem MUST trim leading
and trailing underscores, spaces and periods, fit within 80 characters, avoid reserved device
names such as `con` and `lpt1`, and fall back to `video` if empty.

A complete **Video and music** with a transcript job MUST produce the following files.

```text
<stem>_video.mp4
<stem>_audio.mp3
<stem>_transcript.txt
<stem>_metadata.json
```

**Music only** writes the MP3 and metadata. Each format creates a transcript only when
requested. Skipping a stage MUST leave previous video and transcript files intact.

### FR-6: Video selection and download

The downloader MUST use the first available format in the list.

1. MP4 video at or below 1080p plus M4A audio.
2. Combined MP4 at or below 1080p.
3. Best separate video and audio streams at or below 1080p.
4. Best combined stream at or below 1080p.
5. Best available separate or combined streams without a height restriction.

The downloader MUST continue supported partial downloads and retry downloads and fragments
up to five times. It MUST allow 1–8 concurrent fragments. Defaults are one fragment,
0.75 seconds between extraction requests and a randomized 10–20 second wait before each
download. It MUST report progress and preserve healthy outputs while replacing invalid ones.

### FR-7: MP4 guarantee

The final video extension and container MUST be MP4. When yt-dlp does not directly produce the
required result, FFmpeg MUST first attempt a stream-copy remux. If the source codecs cannot be
remuxed into MP4, FFmpeg MUST transcode video to H.264 using CRF 18 and audio to 192 kbps AAC.

An MP4 MUST be considered valid only when it is nonempty and FFprobe returns a positive duration.

### FR-8: MP3 extraction

In **Video and music**, FFmpeg MUST derive the MP3 from the completed MP4 using `libmp3lame`
variable quality setting 2. The application MUST write to a temporary MP3 and atomically
replace the final path only after FFprobe validates it.

In **Music only**, yt-dlp MUST select the best audio-only stream and use FFmpeg to convert it
to MP3. Reuse checks MUST compare its duration with the source duration when available.

An MP3 MUST be nonempty and probeable. When the reference duration is available, the
difference MUST be at most the greater of two seconds or 1% of that duration.

### FR-9: English transcription

A fresh desktop install MUST default to **Music only** with **Include transcript** off. The
CLI retains video with transcription and supports `--no-transcript` and `--audio-only`.
The app MUST prepare speech tools and the selected model on the first transcript request.
If transcription fails after saving media, the media MUST remain accessible for playback and
the job MUST report the transcript error.

The application MUST use these defaults for English transcription.

| Setting | Default |
| --- | --- |
| Engine | `faster-whisper` |
| Model | `small.en` |
| Language | English (`en`) |
| Device | CPU |
| Compute type | INT8 |
| Beam size | 5 |
| Voice activity detection | Enabled |
| Condition on previous text | Enabled |

`medium.en` MUST be available as an optional model in both interfaces. The model MUST load lazily
and be reused for all URLs processed by the same pipeline instance.

The transcript MUST use plain UTF-8 text without timestamps or subtitle markup and end with
a newline. The application MUST group segments into paragraphs of about 600 characters and
write to a temporary file before moving it atomically to the final path.

An empty transcription MUST be treated as a failed transcript stage.

### FR-10: Resume and skip behavior

Each job MUST track `video`, `audio`, and `transcript` stages. **Music only** skips the video
stage. The transcript stage runs only on request. Before skipping any stage, the application MUST validate the existing artifact.

- A valid MP4 MUST skip the video stage.
- A valid duration-matched MP3 MUST skip the audio stage.
- A nonempty UTF-8 transcript MUST skip transcription only when metadata records the currently
  selected model.
- Changing the transcription model MUST reuse a valid video and MP3 while regenerating the
  transcript.
- Missing, empty, corrupt, duration-mismatched, or stale artifacts MUST be regenerated.

### FR-11: Job metadata

The metadata document MUST be UTF-8 JSON and MUST use schema version 1. It MUST include source
metadata, mode (`full` or `audio_only`), output filenames and a `stages` object. A completed
stage record MUST include `complete: true`, a UTC completion timestamp and stage-specific
details such as duration, language or model.

Metadata writes MUST use a temporary JSON file followed by atomic replacement. Existing metadata
MUST be reused only when its source URL equals the current job URL.

### FR-12: Batch isolation

After shared checks pass, a handled failure for one URL MUST be reported and processing MUST
continue with remaining URLs. Successful results MUST identify their output directories and
skipped stages. A mixed batch MUST retain the failed rows and offer **Retry failed** after
the queue finishes.

### FR-13: Cancellation

The GUI MUST offer **Cancel**. The worker MUST check for cancellation between stages,
during yt-dlp progress callbacks and during Whisper segment iteration.

An FFmpeg subprocess already in progress MAY finish before cancellation takes effect. Cancellation
MUST NOT mark an incomplete stage as complete.

**Pause** MUST let the current job finish and save any remaining URLs. **Resume** MUST work
after restarting the app. **Cancel** during active processing and **Discard** on a saved
queue MUST clear the remaining work without removing completed files.

### FR-14: Command-line interface

The installed command MUST support the following options.

```text
yt-downloader [URL ...]
  --url-file PATH
  --output-dir PATH
  --audio-only
  --transcript | --no-transcript
  --model {small.en,medium.en}
  --request-delay SECONDS
  --min-download-delay SECONDS
  --max-download-delay SECONDS
  --concurrent-fragments 1-8
  --user-agent TEXT
  --gui
  --version
```

The CLI MUST print progress, summarize completed batches and return the appropriate exit code.

- `0` when all requested jobs complete successfully.
- `1` for validation, dependency, output, download, conversion, transcription, or partial-batch
  failure.
- `2` for missing input or invalid command-line syntax.
- `130` for cancellation.

On processing failures, the CLI MUST print the diagnostic log path.

### FR-15: Desktop interface

The desktop shortcut MUST launch the GUI without a console window. The desktop interface MUST provide
five pages.

| Page | Required behavior |
| --- | --- |
| New download | Paste, import, add channel links or clear input. Choose a format and destination, then start. |
| Queue | Show the current stage and progress, per-job status, error details, output folders and controls for pending or failed work. |
| History | Show up to 200 recent successful desktop jobs, keeping the latest entry per output folder. Clearing history MUST preserve media. |
| Settings | Save the English model, request pacing, concurrent fragments and optional browser User-Agent for future downloads. |
| Diagnostics | Check dependencies, show session activity, open the log folder and export the active log. |

The GUI MUST open **Queue** if pending links exist and **New download** otherwise. It MUST
check the media tools and Node.js on startup. The pipeline MUST run on a worker thread.
Only the main thread may update Qt widgets.

### FR-16: Diagnostic logging

The UTF-8 log at `%LOCALAPPDATA%\yt_downloader\logs\yt_downloader.log` MUST rotate at
5 MiB and retain five backups. Entries MUST include timestamps, severity, logger name and
structured event fields.

Startup logs MUST record application and Python versions, process ID, operating system and
log path. Processing logs MUST record job and stage starts, completions, skips, elapsed time,
yt-dlp warnings and errors, FFmpeg operations and error tails, model loading, transcription
progress, expected failures and unexpected exception tracebacks.

Logged YouTube URLs MUST remove fragments and all query parameters other than the `v` video ID.
URLs embedded in yt-dlp messages MUST receive the same sanitization. Logs MAY contain local paths
and video IDs. Documentation MUST warn users to review logs before sharing them.

## 5. Nonfunctional requirements

### NFR-1: Standard-user operation

Normal execution MUST NOT require administrator privileges. Application data, output, model cache,
and logs MUST use locations writable by the current user unless the user explicitly selects
another accessible location.

### NFR-2: Local processing

Transcription MUST run locally. The application MUST NOT upload MP3s, transcripts, metadata, or
logs to an application-controlled service.

### NFR-3: Safety and command execution

- User-controlled titles and URLs MUST NOT be interpolated into shell command strings.
- FFmpeg and FFprobe MUST be invoked with argument arrays.
- Subprocess stdout and stderr SHOULD be captured rather than displayed in separate windows.
- Only recognized YouTube hosts MUST be accepted.
- The application MUST NOT bypass DRM or access controls.

### NFR-4: Data integrity

Metadata, transcripts, and MP3s MUST use temporary-file replacement where specified. yt-dlp partial
files MUST NOT be treated as completed outputs. Completion metadata MUST be written only after
artifact validation.

### NFR-5: Maintainability

The CLI and GUI MUST call the same `Pipeline` service. Download, media, transcription, naming,
state, URL validation, configuration, and logging responsibilities MUST remain separated into
testable modules.

### NFR-6: Observability

An error visible in the GUI or CLI SHOULD have a corresponding persistent log event. Logs MUST be
usable after the GUI closes and MUST be exportable without stopping the application.

## 6. Data layout

The desktop app stores `settings.json`, `queue.json`, `history.json` and the `logs` directory
under `%LOCALAPPDATA%\yt_downloader`. The queue file exists while jobs are pending. History
records the title, format, local completion time and output folder.

A **Video and music** job uses a separate folder for each link.

```text
%USERPROFILE%\Videos\yt_downloader\
└── café_interview_d26a0caa\
    ├── café_interview_video.mp4
    ├── café_interview_audio.mp3
    ├── café_interview_transcript.txt
    └── café_interview_metadata.json
```

The metadata records the source and completed stages for this example.

```json
{
  "schema_version": 1,
  "mode": "full",
  "source": {
    "url": "https://youtu.be/example",
    "video_id": "example",
    "title": "Café Interview",
    "uploader": "Example Channel",
    "duration_seconds": 600,
    "upload_date": "20260722"
  },
  "files": {
    "video": "café_interview_video.mp4",
    "audio": "café_interview_audio.mp3",
    "transcript": "café_interview_transcript.txt",
    "metadata": "café_interview_metadata.json"
  },
  "stages": {
    "video": {
      "complete": true,
      "completed_at": "2026-07-22T20:00:00+00:00",
      "duration_seconds": 600.0
    },
    "audio": {
      "complete": true,
      "completed_at": "2026-07-22T20:01:00+00:00",
      "duration_seconds": 600.0
    },
    "transcript": {
      "complete": true,
      "completed_at": "2026-07-22T20:05:00+00:00",
      "model": "small.en",
      "language": "en"
    }
  }
}
```

## 7. Error handling

Messages MUST explain how to handle each of these conditions.

- Unsupported or malformed URLs.
- Missing FFmpeg, FFprobe or Node.js.
- Unreadable URL files.
- Unwritable output directories.
- Metadata and download failures.
- Invalid or missing media output.
- MP3 extraction failures.
- Model loading and transcription failures.
- No English speech detected.
- User cancellation.

The GUI MUST display errors without terminating its main loop. Batch errors MUST be associated with
the failing URL. Unexpected GUI worker exceptions MUST be logged with tracebacks and delivered to
the main thread for display.

## 8. Verification and acceptance criteria

Each release must meet all acceptance criteria.

1. Ruff reports no configured lint violations.
2. The complete pytest suite passes on the target Windows environment.
3. Python byte-compilation succeeds for all source modules.
4. `yt-downloader --version` and `yt-downloader --help` exit successfully.
5. The GUI starts as a standard user and defaults to the per-user Videos directory.
6. GUI controls for opening and exporting logs are present.
7. A synthetic FFmpeg integration test successfully remuxes video to MP4 and extracts a
   duration-matched MP3.
8. Naming tests demonstrate Unicode retention, reserved-name avoidance, separator collapse, and
   deterministic fingerprints.
9. URL tests accept supported YouTube forms and reject other schemes and hosts.
10. State tests demonstrate atomic persistence and duration-based resume validation.
11. Logging tests demonstrate startup events, yt-dlp routing, rotation configuration, and removal
    of YouTube sharing/tracking parameters.
12. A representative authorized English video produces a valid 1080p MP4 when available, a valid
    duration-matched MP3, a nonempty plain-text transcript, and completed stage metadata.
13. Rerunning the representative URL skips all three valid stages.
14. Windows PowerShell 5.1 and PowerShell 7 install from the source ZIP into paths with
    spaces, verify the installed version and entry points, then uninstall successfully.
15. A shared prerequisite failure preserves the saved queue. A mixed batch reports both
    outcomes, and a paused queue resumes with the remaining URLs.

The [release workflow](.github/workflows/release.yml) MUST publish only a version-matched
`v*` tag after the [automated checks](.github/workflows/tests.yml) pass. It publishes the
tested Windows installer, source ZIP, SHA-256 checksums and picture guide. An interactive launch and an authorized
end-to-end media run remain separate checks.

## 9. Out of scope for the baseline

- Playlist downloads and automatic channel synchronization. **Add channel** is a one-time lookup.
- Non-YouTube sites.
- Private, members-only, paid, DRM-protected, or cookie-authenticated content.
- Non-English transcription, language detection, or translation.
- SRT, VTT, JSON, or word-timestamp transcript output.
- Speaker diarization or transcript summarization.
- Cloud transcription APIs.
- Native AMD GPU acceleration.
- macOS or Linux support guarantees.
- A signed executable, MSI or offline bundle.
- Automatic deletion of completed media.
- Automatic upload, sharing, or synchronization of outputs.

## 10. Source-of-truth documents

- `SPEC.md` defines required product behavior.
- `README.md` provides installation and user-facing operation.
- `docs/architecture.md` describes component responsibilities and implementation structure.
- `docs/troubleshooting.md` provides operational diagnostics.
- The automated test suite verifies executable acceptance criteria.
