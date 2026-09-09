# Architecture

## Design goals

The application keeps user interfaces thin and puts all media behavior in one processing service.
This prevents the CLI and GUI from developing different naming, quality, or resume behavior.

```text
CLI / Tkinter GUI
        |
        v
     Pipeline
   /     |      \
yt-dlp  FFmpeg  faster-whisper
   \     |      /
    Job metadata
```

## Components

- `urls.py` collects, deduplicates, and validates YouTube URLs.
- `naming.py` normalizes titles into Unicode-aware, Windows-safe snake case.
- `downloader.py` retrieves metadata and selects 1080p-or-lower streams with a quality fallback.
  Metadata is extracted without yt-dlp's own format selection and handed to the download stage, so
  a job queries YouTube once rather than twice. Selecting formats twice would leave a stale media
  URL on the result that YouTube answers with HTTP 403, so the download stage owns that choice.
- `media.py` validates media, guarantees an MP4 container, and extracts MP3 audio.
- `transcriber.py` lazily loads one Whisper model and writes UTF-8 paragraphs atomically.
- `state.py` owns paths, metadata persistence, completed-artifact validation, and the GUI queue
  checkpoint.
- `config.py` validates and atomically persists user-editable request-pacing settings.
- `pipeline.py` coordinates the stages and is the only service used by both interfaces.

Audio-only mode takes a short path after metadata retrieval: yt-dlp selects the best audio stream,
FFmpeg converts it directly to MP3, and the video and transcription stages are never entered.

## Video format policy

The selector tries these alternatives in order:

1. Separate MP4 video at or below 1080p plus M4A audio.
2. Combined MP4 at or below 1080p.
3. Best separate streams at or below 1080p.
4. Best combined stream at or below 1080p.
5. Best available streams without a height restriction.

yt-dlp and FFmpeg merge separate streams. If the result is not MP4, the application first attempts
a lossless remux. It uses H.264/AAC transcoding only when the source codecs cannot be copied into an
MP4 container.

## Resume model

Each job has `video`, `audio`, and `transcript` stages. A stage is skipped only when its artifact is
valid:

- Video must be a nonempty, probeable MP4.
- MP3 must be probeable and its duration must match the video within 1% or two seconds.
- Transcript must be nonempty UTF-8 text and must have been made by the currently selected model.

Metadata is written with a temporary file followed by an atomic replacement. Media and transcript
outputs also use temporary or partial files where applicable, so interrupted work is not marked
complete.

The GUI also keeps a single queue checkpoint in the user's local application-data directory. It
stores the validated URL list and the index of the next item. The index advances only after a job
completes or records a handled failure. A pause request never interrupts a job; it changes the queue
to `paused` at the next boundary. If the app exits unexpectedly, the current index is retained and
resuming is safe because per-job artifact validation skips already completed stages.

## Threading

The CLI runs synchronously. The GUI runs the pipeline on a worker thread and sends progress through
a queue; Tk widgets are accessed only by the main thread. A shared cancellation event is checked
between stages and during downloader/transcriber progress. A separate pause event is checked only
between queue items.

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

