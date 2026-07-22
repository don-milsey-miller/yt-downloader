# yt-downloader Product and Technical Specification

**Product:** `yt-downloader`  
**Specification version:** 1.0  
**Application baseline:** 0.2.0  
**Status:** Implemented baseline  
**Last updated:** 2026-07-22

## 1. Purpose

`yt-downloader` is a local Windows application for downloading an authorized YouTube video,
producing an MP4 video and MP3 audio file, and transcribing English speech to a plain-text file.
It provides command-line and desktop interfaces backed by the same processing pipeline.

The application is intended for personal, local use. Users are responsible for ensuring they own
or are authorized to download and process each video and for complying with YouTube's terms,
copyright, privacy requirements, and applicable law.

## 2. Goals

The application MUST:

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

## 3. Supported environment

### 3.1 Operating environment

- Windows 11, 64-bit, is the supported operating system.
- Python 3.11 or newer is required; Python 3.12 is the tested development version.
- `ffmpeg` and `ffprobe` MUST be available on `PATH`.
- A JavaScript runtime supported by yt-dlp MUST be available; Node.js is the tested runtime.
- Internet access is required for YouTube operations and the first Whisper model download.

### 3.2 Target workstation defaults

The baseline workstation uses an AMD CPU and integrated AMD graphics. Transcription therefore
defaults to CPU execution with INT8 quantization and MUST NOT require NVIDIA CUDA.

### 3.3 Python dependencies

- `yt-dlp[default]` performs metadata extraction and media download.
- `faster-whisper` performs local speech-to-text inference.
- Tkinter provides the desktop interface and is expected to be included with Windows Python.

## 4. Functional requirements

### FR-1: Input collection

The CLI MUST accept:

- One positional YouTube URL.
- Multiple positional YouTube URLs.
- A UTF-8 or UTF-8-with-BOM text file through `--url-file`.
- Positional URLs and a URL file in the same invocation.

The GUI MUST accept:

- One URL per line in its URL editor.
- URLs imported from a `.txt` file.

URL-file parsing MUST ignore blank lines and lines whose first non-whitespace character is `#`.
Duplicate URL strings MUST be removed while preserving their first-seen order.

### FR-2: URL validation

Inputs MUST use HTTP or HTTPS and MUST resolve to one of these hosts:

- `youtube.com`
- `www.youtube.com`
- `m.youtube.com`
- `music.youtube.com`
- `youtu.be`
- `www.youtu.be`

The URL path MUST identify content. Root-only URLs MUST be rejected. Playlists MUST be disabled so
one accepted input produces no more than one job directory.

### FR-3: Output location and permissions

The default output root MUST be:

```text
%USERPROFILE%\Videos\yt_downloader
```

The user MUST be able to select another output root in both interfaces. Before making network
requests, the pipeline MUST create the selected root if needed and verify that it is writable. A
failure MUST advise the user to select a folder under their user profile and MUST NOT recommend
administrator elevation.

### FR-4: Metadata retrieval

Before downloading media, the application MUST retrieve metadata for exactly one video. At a
minimum, job metadata SHOULD retain:

- Original source URL
- YouTube video ID
- Title
- Uploader
- Duration
- Upload date

Metadata failures MUST prevent later stages for that URL but MUST NOT prevent other URLs in the
same batch from running.

### FR-5: Directory and file naming

The job directory MUST use this shape:

```text
<snake_case_title>_<url_fingerprint>
```

The URL fingerprint MUST be the first eight lowercase hexadecimal characters of the SHA-256 hash
of the submitted URL string.

The title stem MUST:

- Apply Unicode NFKC normalization and case folding.
- Retain Unicode letters, numbers, and combining marks.
- Convert other character runs to one underscore.
- Remove leading and trailing underscores, spaces, and periods.
- Be limited to 80 characters.
- Avoid Windows reserved device names such as `con`, `nul`, `com1`, and `lpt1`.
- Fall back to `video` when no usable characters remain.

Each job directory MUST contain:

```text
<stem>_video.mp4
<stem>_audio.mp3
<stem>_transcript.txt
<stem>_metadata.json
```

### FR-6: Video selection and download

The downloader MUST try formats in this order:

1. MP4 video at or below 1080p plus M4A audio.
2. Combined MP4 at or below 1080p.
3. Best separate video and audio streams at or below 1080p.
4. Best combined stream at or below 1080p.
5. Best available separate or combined streams without a height restriction.

The downloader MUST:

- Continue partial yt-dlp downloads where supported.
- Retry downloads and fragments up to five times.
- Permit up to four concurrent fragment downloads.
- Regenerate an invalid final output while preserving healthy completed output.
- Report progress through the active interface.

### FR-7: MP4 guarantee

The final video extension and container MUST be MP4. When yt-dlp does not directly produce the
required result, FFmpeg MUST first attempt a stream-copy remux. If the source codecs cannot be
remuxed into MP4, FFmpeg MUST transcode video to H.264 using CRF 18 and audio to 192 kbps AAC.

An MP4 MUST be considered valid only when it is nonempty and FFprobe returns a positive duration.

### FR-8: MP3 extraction

FFmpeg MUST derive the MP3 from the completed MP4 using `libmp3lame` variable quality setting 2.
The application MUST write to a temporary MP3 and atomically replace the final path only after
FFprobe validates it.

The MP3 MUST be considered valid only when:

- It is nonempty and probeable.
- Its duration differs from the MP4 by no more than the greater of two seconds or 1% of the video
  duration.

### FR-9: English transcription

The default transcription configuration MUST be:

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

The transcript MUST:

- Be plain UTF-8 text.
- Contain no timestamps or subtitle markup.
- Combine segments into readable paragraphs targeted at approximately 600 characters.
- Be written through a temporary file and atomically moved to its final path.
- End with a newline.

An empty transcription MUST be treated as a failed transcript stage.

### FR-10: Resume and skip behavior

Each job MUST track `video`, `audio`, and `transcript` stages. Before running a stage, the
application MUST validate the existing artifact rather than trusting metadata alone.

- A valid MP4 MUST skip the video stage.
- A valid duration-matched MP3 MUST skip the audio stage.
- A nonempty UTF-8 transcript MUST skip transcription only when metadata records the currently
  selected model.
- Changing the transcription model MUST reuse a valid video and MP3 while regenerating the
  transcript.
- Missing, empty, corrupt, duration-mismatched, or stale artifacts MUST be regenerated.

### FR-11: Job metadata

The metadata document MUST be UTF-8 JSON and MUST use schema version 1. It MUST include source
metadata, output filenames, and a `stages` object. A completed stage record MUST include:

- `complete: true`
- UTC completion timestamp
- Stage-specific details such as duration, language, or model

Metadata writes MUST use a temporary JSON file followed by atomic replacement. Existing metadata
MUST be reused only when its source URL equals the current job URL.

### FR-12: Batch isolation

When multiple URLs are supplied, a failure for one valid input MUST be reported and processing MUST
continue with the remaining URLs. A shared Whisper model SHOULD be reused across jobs. Results MUST
identify each output directory and any skipped stages.

### FR-13: Cancellation

The GUI MUST expose a Cancel action. Cancellation MUST be checked:

- Between stages.
- During yt-dlp progress callbacks.
- During Whisper segment iteration.

An FFmpeg subprocess already in progress MAY finish before cancellation takes effect. Cancellation
MUST NOT mark an incomplete stage as complete.

### FR-14: Command-line interface

The installed command MUST be `yt-downloader` and MUST support:

```text
yt-downloader [URL ...]
  --url-file PATH
  --output-dir PATH
  --model {small.en,medium.en}
  --gui
  --version
```

The CLI MUST print progress and a completion summary. Exit codes MUST be:

- `0` when all requested jobs complete successfully.
- `1` for validation, dependency, output, download, conversion, transcription, or partial-batch
  failure.
- `130` for cancellation.

On processing failures, the CLI MUST print the diagnostic log path.

### FR-15: Desktop interface

The installed GUI command MUST be `yt-downloader-gui`. The GUI MUST provide:

- Multiline URL input.
- URL-file import and input clearing.
- Output-directory selection.
- `small.en` and `medium.en` model selection.
- Start and Cancel actions.
- Determinate or indeterminate progress as appropriate.
- A scrollable Activity view.
- An action to open the most recent output directory.
- An action to open the diagnostic-log directory.
- An action to export the active log.

The processing pipeline MUST run on a worker thread. Tkinter widgets MUST only be updated on the
main thread through queued events.

### FR-16: Diagnostic logging

Persistent logs MUST be stored at:

```text
%LOCALAPPDATA%\yt_downloader\logs\yt_downloader.log
```

The active log MUST:

- Use UTF-8.
- Rotate at 5 MiB.
- Retain five backup files.
- Include timestamps, severity, logger name, and structured event fields.
- Record application version, process ID, Python version, operating-system information, and log
  path at startup.
- Record job and stage starts, completions, skips, and elapsed time.
- Record yt-dlp warnings and errors.
- Record FFmpeg operations and error-output tails.
- Record model loading and transcription progress.
- Record expected failures and unexpected exception tracebacks.

Logged YouTube URLs MUST remove fragments and all query parameters other than the `v` video ID.
URLs embedded in yt-dlp messages MUST receive the same sanitization. Logs MAY contain local paths
and video IDs; documentation MUST warn users to review logs before sharing them.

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

Example:

```text
%USERPROFILE%\Videos\yt_downloader\
└── café_interview_91b37e2a\
    ├── café_interview_video.mp4
    ├── café_interview_audio.mp3
    ├── café_interview_transcript.txt
    └── café_interview_metadata.json
```

Example metadata shape:

```json
{
  "schema_version": 1,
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

Expected application errors MUST use actionable messages for:

- Unsupported or malformed URLs.
- Missing FFmpeg or FFprobe.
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

A release is acceptable when all of the following are true:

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

## 9. Out of scope for the baseline

The following are not baseline requirements:

- Playlist or channel downloads.
- Non-YouTube sites.
- Private, members-only, paid, DRM-protected, or cookie-authenticated content.
- Non-English transcription, language detection, or translation.
- SRT, VTT, JSON, or word-timestamp transcript output.
- Speaker diarization or transcript summarization.
- Cloud transcription APIs.
- Native AMD GPU acceleration.
- macOS or Linux support guarantees.
- A packaged standalone Windows installer or signed executable.
- Automatic deletion of completed media.
- Automatic upload, sharing, or synchronization of outputs.

## 10. Source-of-truth documents

- `SPEC.md` defines required product behavior.
- `README.md` provides installation and user-facing operation.
- `docs/architecture.md` describes component responsibilities and implementation structure.
- `docs/troubleshooting.md` provides operational diagnostics.
- The automated test suite verifies executable acceptance criteria.

