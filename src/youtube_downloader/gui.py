"""Tkinter desktop interface for Windows."""

from __future__ import annotations

import logging
import os
import queue
import shutil
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .config import Settings, load_settings, save_settings
from .downloader import Downloader
from .errors import AppError, ProcessingCancelled
from .logging_config import active_log_path, configure_logging, flush_logs, sanitize_url
from .pipeline import Pipeline
from .state import QueueCheckpoint
from .urls import collect_urls, read_url_file, validate_youtube_profile_url


class Application(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("YouTube Downloader and Transcriber")
        self.geometry("850x650")
        self.minsize(700, 520)
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()
        self.queue_checkpoint = QueueCheckpoint()
        self.worker: threading.Thread | None = None
        self.profile_worker: threading.Thread | None = None
        self.output_path: Path | None = None
        self.log_path = active_log_path()

        saved = load_settings()
        self.output_var = tk.StringVar(value=str(saved.output_dir))
        self.model_var = tk.StringVar(value=saved.model_name)
        self.audio_only_var = tk.BooleanVar(value=saved.audio_only)
        self.request_delay_var = tk.StringVar(value=str(saved.request_delay_seconds))
        self.min_download_delay_var = tk.StringVar(
            value=str(saved.min_download_delay_seconds)
        )
        self.max_download_delay_var = tk.StringVar(
            value=str(saved.max_download_delay_seconds)
        )
        self.concurrent_fragments_var = tk.StringVar(value=str(saved.concurrent_fragments))
        self.user_agent_var = tk.StringVar(value=saved.user_agent)
        self.profile_url_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready")
        self._build_menu()
        self._build()
        self._restore_checkpoint()
        self.after(100, self._poll_events)

    def _build(self) -> None:
        container = ttk.Frame(self, padding=16)
        container.pack(fill=tk.BOTH, expand=True)

        ttk.Label(container, text="YouTube profile or channel URL").pack(anchor=tk.W)
        profile_input = ttk.Frame(container)
        profile_input.pack(fill=tk.X, pady=(4, 10))
        ttk.Entry(profile_input, textvariable=self.profile_url_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        self.profile_button = ttk.Button(
            profile_input, text="Load published videos", command=self._load_profile
        )
        self.profile_button.pack(side=tk.LEFT, padx=(8, 0))

        ttk.Label(container, text="YouTube URLs (one per line)").pack(anchor=tk.W)
        self.url_text = tk.Text(container, height=7, wrap=tk.WORD)
        self.url_text.pack(fill=tk.X, pady=(4, 8))

        input_buttons = ttk.Frame(container)
        input_buttons.pack(fill=tk.X, pady=(0, 12))
        ttk.Button(input_buttons, text="Import URL file…", command=self._import_urls).pack(
            side=tk.LEFT
        )
        ttk.Button(
            input_buttons, text="Clear", command=lambda: self.url_text.delete("1.0", tk.END)
        ).pack(side=tk.LEFT, padx=8)

        options = ttk.LabelFrame(container, text="Options", padding=10)
        options.pack(fill=tk.X)
        ttk.Label(options, text="Output directory").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(options, textvariable=self.output_var).grid(
            row=1, column=0, sticky=tk.EW, padx=(0, 8), pady=(2, 8)
        )
        ttk.Button(options, text="Browse…", command=self._browse_output).grid(
            row=1, column=1, pady=(2, 8)
        )
        ttk.Label(options, text="Transcription model").grid(row=2, column=0, sticky=tk.W)
        ttk.Combobox(
            options,
            textvariable=self.model_var,
            values=("small.en", "medium.en"),
            state="readonly",
            width=18,
        ).grid(row=3, column=0, sticky=tk.W, pady=(2, 0))
        ttk.Checkbutton(
            options,
            text="Audio only (skip video and transcription)",
            variable=self.audio_only_var,
        ).grid(row=4, column=0, columnspan=2, sticky=tk.W, pady=(8, 0))

        options.columnconfigure(0, weight=1)

        controls = ttk.Frame(container)
        controls.pack(fill=tk.X, pady=12)
        self.start_button = ttk.Button(controls, text="Start", command=self._start)
        self.start_button.pack(side=tk.LEFT)
        self.cancel_button = ttk.Button(
            controls, text="Cancel", command=self._cancel, state=tk.DISABLED
        )
        self.cancel_button.pack(side=tk.LEFT, padx=8)
        self.pause_button = ttk.Button(
            controls,
            text="Pause",
            command=self._pause_or_resume,
            state=tk.DISABLED,
        )
        self.pause_button.pack(side=tk.LEFT, padx=(0, 8))
        self.open_button = ttk.Button(
            controls,
            text="Open output folder",
            command=self._open_output,
            state=tk.DISABLED,
        )
        self.open_button.pack(side=tk.LEFT)
        ttk.Button(controls, text="Open logs", command=self._open_logs).pack(side=tk.LEFT, padx=8)
        ttk.Button(controls, text="Export log…", command=self._export_log).pack(side=tk.LEFT)
        ttk.Label(controls, textvariable=self.status_var).pack(side=tk.LEFT, padx=8)

        self.progress_bar = ttk.Progressbar(container, mode="determinate", maximum=100)
        self.progress_bar.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(container, text="Activity").pack(anchor=tk.W)
        self.log = tk.Text(container, height=12, state=tk.DISABLED, wrap=tk.WORD)
        self.log.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

    def _build_menu(self) -> None:
        menu_bar = tk.Menu(self, tearoff=False)
        file_menu = tk.Menu(menu_bar, tearoff=False)
        file_menu.add_command(label="Settings…", command=self._open_settings)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menu_bar.add_cascade(label="File", menu=file_menu)
        self.configure(menu=menu_bar)

    def _open_settings(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Settings")
        dialog.transient(self)
        dialog.resizable(False, False)

        request_delay = tk.StringVar(value=self.request_delay_var.get())
        minimum_delay = tk.StringVar(value=self.min_download_delay_var.get())
        maximum_delay = tk.StringVar(value=self.max_download_delay_var.get())
        concurrent_fragments = tk.StringVar(value=self.concurrent_fragments_var.get())
        user_agent = tk.StringVar(value=self.user_agent_var.get())

        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(
            frame,
            text="Request pacing",
            font=("TkDefaultFont", 10, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky=tk.W)
        ttk.Label(
            frame,
            text=(
                "Conservative pacing reduces request pressure but cannot prevent "
                "every rate limit."
            ),
            wraplength=440,
        ).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=(2, 12))

        ttk.Label(frame, text="Delay between extraction requests (seconds)").grid(
            row=2, column=0, sticky=tk.W, pady=4
        )
        ttk.Entry(frame, textvariable=request_delay, width=12).grid(
            row=2, column=1, sticky=tk.EW, pady=4
        )
        ttk.Label(frame, text="Minimum delay before downloads (seconds)").grid(
            row=3, column=0, sticky=tk.W, pady=4
        )
        ttk.Entry(frame, textvariable=minimum_delay, width=12).grid(
            row=3, column=1, sticky=tk.EW, pady=4
        )
        ttk.Label(frame, text="Maximum delay before downloads (seconds)").grid(
            row=4, column=0, sticky=tk.W, pady=4
        )
        ttk.Entry(frame, textvariable=maximum_delay, width=12).grid(
            row=4, column=1, sticky=tk.EW, pady=4
        )
        ttk.Label(frame, text="Concurrent media fragments").grid(
            row=5, column=0, sticky=tk.W, pady=4
        )
        ttk.Spinbox(
            frame,
            from_=1,
            to=8,
            textvariable=concurrent_fragments,
            width=10,
        ).grid(row=5, column=1, sticky=tk.EW, pady=4)
        ttk.Label(frame, text="Browser User-Agent (optional)").grid(
            row=6, column=0, columnspan=2, sticky=tk.W, pady=(12, 4)
        )
        ttk.Entry(frame, textvariable=user_agent, width=60).grid(
            row=7, column=0, columnspan=2, sticky=tk.EW
        )

        buttons = ttk.Frame(frame)
        buttons.grid(row=8, column=0, columnspan=2, sticky=tk.E, pady=(16, 0))

        def save_dialog() -> None:
            try:
                settings = Settings(
                    output_dir=Path(self.output_var.get()),
                    model_name=self.model_var.get(),
                    audio_only=self.audio_only_var.get(),
                    request_delay_seconds=float(request_delay.get()),
                    min_download_delay_seconds=float(minimum_delay.get()),
                    max_download_delay_seconds=float(maximum_delay.get()),
                    concurrent_fragments=int(concurrent_fragments.get()),
                    user_agent=user_agent.get(),
                ).normalized()
                path = save_settings(settings)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Could not save settings", str(exc), parent=dialog)
                return
            self.request_delay_var.set(str(settings.request_delay_seconds))
            self.min_download_delay_var.set(str(settings.min_download_delay_seconds))
            self.max_download_delay_var.set(str(settings.max_download_delay_seconds))
            self.concurrent_fragments_var.set(str(settings.concurrent_fragments))
            self.user_agent_var.set(settings.user_agent)
            self.status_var.set("Settings saved")
            self._append_log(f"Settings saved: {path}")
            dialog.destroy()

        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT)
        ttk.Button(buttons, text="Save", command=save_dialog).pack(side=tk.LEFT, padx=(8, 0))
        frame.columnconfigure(0, weight=1)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.grab_set()
        dialog.wait_visibility()
        dialog.focus_set()

    def _import_urls(self) -> None:
        selected = filedialog.askopenfilename(
            filetypes=(("Text files", "*.txt"), ("All files", "*.*"))
        )
        if not selected:
            return
        try:
            urls = read_url_file(Path(selected))
        except AppError as exc:
            messagebox.showerror("Could not import URLs", str(exc), parent=self)
            return
        existing = self.url_text.get("1.0", tk.END).strip()
        prefix = f"{existing}\n" if existing else ""
        self.url_text.delete("1.0", tk.END)
        self.url_text.insert("1.0", prefix + "\n".join(urls))

    def _browse_output(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.output_var.get())
        if selected:
            self.output_var.set(selected)

    def _load_profile(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showwarning(
                "Downloads in progress",
                "Wait for the current download queue to finish before loading a profile.",
                parent=self,
            )
            return
        try:
            url = validate_youtube_profile_url(self.profile_url_var.get())
            settings = self._settings_from_form()
        except (AppError, OSError, ValueError) as exc:
            messagebox.showerror("Invalid profile URL", str(exc), parent=self)
            return
        self.profile_button.configure(state=tk.DISABLED)
        self.start_button.configure(state=tk.DISABLED)
        self.status_var.set("Reading profile videos…")
        self._append_log(f"Reading published videos from: {url}")
        self.profile_worker = threading.Thread(
            target=self._run_profile_lookup,
            args=(url, settings),
            daemon=True,
        )
        self.profile_worker.start()

    def _run_profile_lookup(self, url: str, settings: Settings) -> None:
        try:
            downloader = Downloader(
                request_delay_seconds=settings.request_delay_seconds,
                min_download_delay_seconds=settings.min_download_delay_seconds,
                max_download_delay_seconds=settings.max_download_delay_seconds,
                concurrent_fragments=settings.concurrent_fragments,
                user_agent=settings.user_agent,
            )
            urls = downloader.list_profile_videos(url)
            self.events.put(("profile_complete", urls))
        except AppError as exc:
            self.events.put(("profile_error", exc))
        except Exception as exc:
            logging.getLogger(__name__).exception("event=unexpected_profile_lookup_error")
            self.events.put(("profile_error", AppError(f"Could not read profile: {exc}")))

    def _start(self) -> None:
        raw_urls = self.url_text.get("1.0", tk.END).splitlines()
        try:
            urls = collect_urls(raw_urls)
        except AppError as exc:
            messagebox.showerror("Invalid URL", str(exc), parent=self)
            return
        if not urls:
            messagebox.showwarning(
                "No URLs", "Enter or import at least one YouTube URL.", parent=self
            )
            return

        if self.queue_checkpoint.pending_urls():
            replace = messagebox.askyesno(
                "Replace saved queue?",
                "Starting these URLs will discard the queue currently waiting to resume. Continue?",
                parent=self,
            )
            if not replace:
                return

        try:
            settings = self._settings_from_form()
            save_settings(settings)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Invalid settings", str(exc), parent=self)
            return
        self.queue_checkpoint.start(urls)
        self._start_worker(urls, settings)

    def _start_worker(self, urls: list[str], settings: Settings) -> None:
        self.cancel_event.clear()
        self.pause_event.clear()
        self.start_button.configure(state=tk.DISABLED)
        self.profile_button.configure(state=tk.DISABLED)
        self.cancel_button.configure(state=tk.NORMAL)
        self.pause_button.configure(text="Pause", state=tk.NORMAL)
        self.progress_bar.configure(mode="determinate", value=0)
        self.status_var.set("Starting…")
        self.worker = threading.Thread(
            target=self._run_pipeline,
            args=(urls, settings),
            daemon=True,
        )
        self.worker.start()

    def _run_pipeline(self, urls: list[str], settings: Settings) -> None:
        def progress(url: str, message: str, ratio: float | None) -> None:
            self.events.put(("progress", (url, message, ratio)))

        try:
            pipeline = Pipeline(settings, progress=progress, cancel_event=self.cancel_event)
            results = []
            failures: list[tuple[str, str]] = []
            for url in urls:
                try:
                    results.append(pipeline.process(url))
                except ProcessingCancelled:
                    raise
                except AppError as exc:
                    logging.getLogger(__name__).exception(
                        "event=job_failed url=%s", sanitize_url(url)
                    )
                    failures.append((url, str(exc)))
                    self.events.put(("job_error", (url, str(exc))))
                has_more = self.queue_checkpoint.advance()
                if self.pause_event.is_set() and has_more:
                    self.queue_checkpoint.mark_paused()
                    self.events.put(
                        (
                            "paused",
                            (results, failures, len(self.queue_checkpoint.pending_urls())),
                        )
                    )
                    return
            self.events.put(("complete", (results, failures)))
        except ProcessingCancelled:
            logging.getLogger(__name__).info("event=processing_cancelled")
            self.queue_checkpoint.clear()
            self.events.put(("cancelled", None))
        except Exception as exc:
            logging.getLogger(__name__).exception("event=unexpected_gui_worker_error")
            self.events.put(("error", exc))

    def _cancel(self) -> None:
        self.cancel_event.set()
        self.status_var.set("Cancelling after the current external operation…")
        self.cancel_button.configure(state=tk.DISABLED)

    def _pause_or_resume(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            self.pause_event.set()
            self.queue_checkpoint.request_pause()
            self.status_var.set("Pause requested — finishing the current video…")
            self.pause_button.configure(text="Pause requested…", state=tk.DISABLED)
            self._append_log(
                "Pause requested. The active video will finish before the queue is saved."
            )
            return

        urls = self.queue_checkpoint.pending_urls()
        if not urls:
            self.queue_checkpoint.clear()
            self.pause_button.configure(text="Pause", state=tk.DISABLED)
            self.status_var.set("No saved queue")
            return
        try:
            settings = self._settings_from_form()
            save_settings(settings)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Invalid settings", str(exc), parent=self)
            return
        self.queue_checkpoint.mark_running()
        self._append_log(f"Resuming {len(urls)} saved job(s).")
        self._start_worker(urls, settings)

    def _poll_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "progress":
                    url, message, ratio = payload  # type: ignore[misc]
                    self.status_var.set(str(message))
                    self._append_log(f"{message}: {url}")
                    if ratio is None:
                        self.progress_bar.configure(mode="indeterminate")
                        self.progress_bar.start(12)
                    else:
                        self.progress_bar.stop()
                        self.progress_bar.configure(mode="determinate", value=float(ratio) * 100)
                elif kind == "profile_complete":
                    profile_urls = payload  # type: ignore[assignment]
                    existing = [
                        line
                        for line in self.url_text.get("1.0", tk.END).splitlines()
                        if line.strip()
                    ]
                    combined = collect_urls([*existing, *profile_urls])
                    self.url_text.delete("1.0", tk.END)
                    self.url_text.insert("1.0", "\n".join(combined))
                    added = len(combined) - len(collect_urls(existing))
                    self.profile_button.configure(state=tk.NORMAL)
                    self.start_button.configure(state=tk.NORMAL)
                    self.status_var.set(f"Loaded {len(profile_urls)} profile video(s)")
                    self._append_log(
                        f"Found {len(profile_urls)} published video(s); "
                        f"added {added} new URL(s) to the list."
                    )
                elif kind == "profile_error":
                    self.profile_button.configure(state=tk.NORMAL)
                    self.start_button.configure(state=tk.NORMAL)
                    self.status_var.set("Profile lookup failed")
                    self._append_log(f"Profile lookup failed: {payload}")
                    messagebox.showerror("Could not load profile", str(payload), parent=self)
                elif kind == "complete":
                    results, failures = payload  # type: ignore[misc]
                    status = "Complete" if not failures else "Complete with errors"
                    self._finish(status)
                    self._append_log(f"Completed {len(results)} job(s); {len(failures)} failed.")
                    if results:
                        self._open_folder_button(results[-1].directory)
                elif kind == "paused":
                    results, failures, remaining = payload  # type: ignore[misc]
                    self.progress_bar.stop()
                    self.progress_bar.configure(mode="determinate", value=0)
                    self.status_var.set(f"Paused — {remaining} job(s) saved")
                    self.start_button.configure(state=tk.NORMAL)
                    self.cancel_button.configure(state=tk.DISABLED)
                    self.pause_button.configure(text="Resume", state=tk.NORMAL)
                    self._append_log(
                        f"Paused successfully. {remaining} job(s) saved for later; "
                        f"{len(results)} completed and {len(failures)} failed this run."
                    )
                elif kind == "job_error":
                    url, detail = payload  # type: ignore[misc]
                    self._append_log(f"Failed: {url}\n{detail}")
                elif kind == "cancelled":
                    self._finish("Cancelled")
                    self._append_log("Processing cancelled.")
                elif kind == "error":
                    self._finish("Failed")
                    self._append_log(f"Error: {payload}")
                    messagebox.showerror("Processing failed", str(payload), parent=self)
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _finish(self, status: str) -> None:
        self.progress_bar.stop()
        self.progress_bar.configure(
            mode="determinate", value=100 if status.startswith("Complete") else 0
        )
        self.status_var.set(status)
        self.start_button.configure(state=tk.NORMAL)
        self.profile_button.configure(state=tk.NORMAL)
        self.cancel_button.configure(state=tk.DISABLED)
        self.pause_button.configure(text="Pause", state=tk.DISABLED)
        pending = self.queue_checkpoint.pending_urls()
        if status == "Failed" and pending:
            self.status_var.set(f"Failed — {len(pending)} job(s) saved")
            self.pause_button.configure(text="Resume", state=tk.NORMAL)

    def _settings_from_form(self) -> Settings:
        return Settings(
            output_dir=Path(self.output_var.get()),
            model_name=self.model_var.get(),
            audio_only=self.audio_only_var.get(),
            request_delay_seconds=float(self.request_delay_var.get()),
            min_download_delay_seconds=float(self.min_download_delay_var.get()),
            max_download_delay_seconds=float(self.max_download_delay_var.get()),
            concurrent_fragments=int(self.concurrent_fragments_var.get()),
            user_agent=self.user_agent_var.get(),
        ).normalized()

    def _restore_checkpoint(self) -> None:
        pending = self.queue_checkpoint.pending_urls()
        if not pending:
            return
        self.status_var.set(f"Paused queue available — {len(pending)} job(s)")
        self.pause_button.configure(text="Resume", state=tk.NORMAL)
        self._append_log(
            f"Found a saved queue with {len(pending)} pending job(s). Select Resume to continue."
        )

    def _append_log(self, text: str) -> None:
        self.log.configure(state=tk.NORMAL)
        self.log.insert(tk.END, text + "\n")
        self.log.see(tk.END)
        self.log.configure(state=tk.DISABLED)

    def _open_folder_button(self, path: Path) -> None:
        self._append_log(f"Output: {path}")
        self.output_path = path
        self.open_button.configure(state=tk.NORMAL)
        self.status_var.set(f"Complete — {path}")

    def _open_output(self) -> None:
        if self.output_path and self.output_path.is_dir():
            os.startfile(self.output_path)  # type: ignore[attr-defined]

    def _open_logs(self) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        os.startfile(self.log_path.parent)  # type: ignore[attr-defined]

    def _export_log(self) -> None:
        selected = filedialog.asksaveasfilename(
            title="Export diagnostic log",
            defaultextension=".log",
            initialfile=self.log_path.name,
            filetypes=(("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")),
        )
        if not selected:
            return
        try:
            flush_logs()
            shutil.copy2(self.log_path, selected)
        except OSError as exc:
            messagebox.showerror("Could not export log", str(exc), parent=self)
            return
        self._append_log(f"Exported log: {selected}")


def main() -> None:
    configure_logging()
    Application().mainloop()


if __name__ == "__main__":
    main()
