"""Windows desktop controller. Only queued signals cross the worker/UI boundary."""

from __future__ import annotations

import logging
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from threading import Thread

from PySide6.QtCore import QLockFile, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QCloseEvent, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .appearance import BLUE, GREEN, INK, MUTED, RED, STYLE, icon
from .config import default_config_dir, load_settings, save_settings
from .downloader import Downloader, detect_javascript_runtime
from .errors import AppError, DependencyError
from .history import Entry, History
from .logging_config import active_log_path, configure_logging, flush_logs, sanitize_message
from .media import require_media_tools
from .pages import DiagnosticsPage, DownloadPage, HistoryPage, QueuePage, SettingsPage
from .queue_runner import QueueRunner
from .repair import repair_tools
from .state import QueueCheckpoint
from .urls import collect_urls, read_url_file, validate_youtube_profile_url
from .widgets import button, label, open_folder, row, rule

logger = logging.getLogger(__name__)
SETUP_URL = "https://github.com/don-milsey-miller/yt-downloader/releases/latest/download/Setup.exe"
NAV = (
    ("New download", "add"),
    ("Queue", "queue"),
    ("History", "history"),
    ("Settings", "settings"),
    ("Diagnostics", "activity"),
)


def video_links(lines: list[str]) -> list[str]:
    values = [s.strip() for s in lines if s.strip() and not s.strip().startswith("#")]
    return collect_urls(values)


class Application(QMainWindow):
    events = Signal(str, object)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("YT Downloader")
        self.setWindowIcon(icon("brand"))
        self.setStyleSheet(STYLE)
        self.setMinimumSize(830, 540)
        desktop = self.screen().availableGeometry()
        self.resize(min(1060, desktop.width() - 36), min(746, desktop.height() - 60))
        self.settings = load_settings()
        self.history = History()
        self.checkpoint = QueueCheckpoint()
        self.runner: QueueRunner | None = None
        self.lookup = False
        self.checking = False
        self.events.connect(self.on_event, Qt.ConnectionType.QueuedConnection)
        self._build()
        pending = self.checkpoint.pending_urls()
        if pending:
            self.queue.populate(pending)
            self.queue.status.setText(f"Saved queue · {len(pending)} remaining")
            self.queue.message.setText("Resume when you’re ready or discard these links.")
            self.queue.controls(False, True)
        self.navigate(1 if pending else 0)
        self.check_tools()

    def _build(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(211)
        rail = QVBoxLayout(sidebar)
        rail.setContentsMargins(15, 29, 15, 20)
        rail.setSpacing(5)
        brand = row(10)
        brand.setContentsMargins(7, 0, 0, 0)
        logo = label("")
        logo.setPixmap(icon("brand").pixmap(34, 34))
        brand.addWidget(logo)
        brand.addWidget(label("YT Downloader", "brand"), 1)
        rail.addLayout(brand)
        rail.addSpacing(29)
        self.tabs = QButtonGroup(self)
        for index, (name, symbol) in enumerate(NAV):
            if index == 3:
                rail.addStretch()
            tab = button(
                f"  {name}", lambda checked=False, i=index: self.navigate(i), symbol, "nav"
            )
            tab.setCheckable(True)
            tab.setAccessibleName(name)
            self.tabs.addButton(tab, index)
            rail.addWidget(tab)
        rail.addSpacing(11)
        rail.addWidget(rule())
        rail.addSpacing(8)
        self.health = button("Checking…", lambda: self.navigate(4), role="flat")
        rail.addWidget(self.health)
        layout.addWidget(sidebar)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.home = DownloadPage(self, self.settings)
        self.queue = QueuePage(self)
        self.recent = HistoryPage(self)
        self.preferences = SettingsPage(self, self.settings)
        self.diag = DiagnosticsPage(self)
        self.diag.events.appendPlainText(f"YT Downloader {__version__}")
        for page in (self.home, self.queue, self.recent, self.preferences, self.diag):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._shortcut_start)

    def _shortcut_start(self) -> None:
        if self.stack.currentIndex() == 0 and self.home.start.isEnabled():
            self.start()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "home"):
            self.home.compact(event.size().height())

    def navigate(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.tabs.button(index).setChecked(True)
        for i, (_, symbol) in enumerate(NAV):
            self.tabs.button(i).setIcon(icon(symbol, BLUE if i == index else INK))
        if index == 0:
            self.home.urls.setFocus()
        elif index == 2:
            self.recent.refresh(self.history)
        elif index == 3:
            self.preferences.feedback.clear()

    def go_home(self) -> None:
        self.navigate(0)

    def warn(self, title: str, detail: str) -> None:
        message = QMessageBox(self)
        message.setWindowTitle(title)
        message.setIcon(QMessageBox.Icon.Warning)
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.setText(detail)
        message.exec()

    def confirm(self, title: str, detail: str) -> bool:
        choice = QMessageBox.StandardButton
        return (
            QMessageBox.question(self, title, detail, choice.Yes | choice.No, choice.No)
            == choice.Yes
        )

    def get_setup(self) -> None:
        if not QDesktopServices.openUrl(QUrl(SETUP_URL)):
            self.warn("Could not open your browser", f"Download Setup.exe from {SETUP_URL}")

    def check_tools(self) -> None:
        if self.checking:
            return
        self.checking = True
        self.sync_actions()
        self.diag.recheck.setEnabled(False)
        self.set_health("Checking tools…", MUTED)

        def check() -> None:
            try:
                try:
                    require_media_tools()
                    detect_javascript_runtime()
                except DependencyError:
                    self.events.emit("repairing", None)
                    if not repair_tools():
                        raise
                    require_media_tools()
                    detect_javascript_runtime()
            except Exception as exc:
                self.events.emit("health", str(exc))
            else:
                self.events.emit("health", None)

        Thread(target=check, daemon=True).start()

    def set_health(self, text: str, color: str) -> None:
        self.health.setText(f"●   {text}")
        self.health.setStyleSheet(f"color: {color}; text-align: left; padding-left: 14px;")

    def paste(self) -> None:
        text = QApplication.clipboard().text().strip()
        if not text:
            self.warn("Clipboard is empty", "Copy a YouTube link first.")
            return
        self.merge_links(text.splitlines())

    def import_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import links", "", "Text files (*.txt)")
        if path:
            try:
                self.merge_links(read_url_file(Path(path)))
            except (AppError, ValueError) as exc:
                self.warn("Could not read file", str(exc))

    def merge_links(self, values: list[str]) -> None:
        try:
            links = video_links(self.home.lines() + values)
        except (AppError, ValueError) as exc:
            self.warn("Check your links", str(exc))
            return
        self.home.urls.setPlainText("\n".join(links))

    def add_channel(self) -> None:
        address, ok = QInputDialog.getText(
            self, "Add channel", "YouTube channel link (for example, https://www.youtube.com/@name)"
        )
        if not ok:
            return
        try:
            video_links(self.home.lines())
            profile = validate_youtube_profile_url(address)
        except (AppError, ValueError) as exc:
            self.warn("Check your links", str(exc))
            return
        self.lookup = True
        self.home.channel.setText("Reading channel…")
        self.sync_actions()
        settings = self.settings

        def lookup() -> None:
            try:
                downloader = Downloader(
                    request_delay_seconds=settings.request_delay_seconds,
                    min_download_delay_seconds=settings.min_download_delay_seconds,
                    max_download_delay_seconds=settings.max_download_delay_seconds,
                    concurrent_fragments=settings.concurrent_fragments,
                    user_agent=settings.user_agent,
                )
                self.events.emit("channel", downloader.list_profile_videos(profile))
            except Exception as exc:
                logger.exception("event=profile_lookup_failed")
                self.events.emit("channel_error", str(exc))

        Thread(target=lookup, daemon=True).start()

    def save_preferences(self) -> None:
        form = self.preferences
        request, minimum, maximum = [box.value() for box in form.delays]
        try:
            settings = replace(
                self.settings,
                model_name=form.model.currentData(),
                request_delay_seconds=request,
                min_download_delay_seconds=minimum,
                max_download_delay_seconds=maximum,
                concurrent_fragments=form.fragments.value(),
                user_agent=form.agent.text(),
            ).normalized()
            save_settings(settings)
        except (OSError, ValueError) as exc:
            self.warn("Could not save settings", str(exc))
            return
        self.settings = settings
        form.feedback.setText("Settings saved")

    def sync_actions(self) -> None:
        idle = not self.checking and not self.lookup and self.runner is None
        self.home.start.setEnabled(idle)
        self.home.channel.setEnabled(idle)
        self.queue.resume.setEnabled(idle)
        self.queue.retry.setEnabled(idle)

    def start(self) -> None:
        try:
            urls = video_links(self.home.lines())
            if not urls:
                raise ValueError("Paste at least one YouTube video link to start.")
        except (AppError, ValueError) as exc:
            self.warn("Check your links", str(exc))
            self.home.urls.setFocus()
            return
        self.run_jobs(urls)

    def resume(self) -> None:
        self.run_jobs(self.checkpoint.pending_urls(), resume=True)

    def retry(self) -> None:
        self.run_jobs(list(self.queue.errors), retry=True)

    def run_jobs(self, urls: list[str], *, resume: bool = False, retry: bool = False) -> None:
        if self.runner or self.lookup or not urls:
            return
        if (
            not resume
            and self.checkpoint.pending_urls()
            and not self.confirm(
                "Replace saved queue?",
                "Starting a new download will replace the saved queue. Continue?",
            )
        ):
            return
        try:
            selected = replace(self.settings, output_dir=Path(self.home.path.text()))
            if resume:
                selected = self.checkpoint.resume_settings(selected)
            elif not retry:
                selected = replace(
                    selected,
                    audio_only=self.home.audio.isChecked(),
                    include_transcript=self.home.transcript.isChecked(),
                )
            selected = selected.normalized()
        except (OSError, ValueError) as exc:
            self.warn("Check your output folder", str(exc))
            return
        self.runner = QueueRunner(selected, self.checkpoint, self.events.emit)
        self.sync_actions()
        self.navigate(1)
        q = self.queue
        if not resume or not set(urls).issubset(q.index):
            q.populate(urls)
        q.status.setText("Checking setup…")
        q.progress("Checking media tools and the output folder", None)
        q.controls(True, False)
        q.pause.setVisible(len(urls) > 1)
        Thread(target=self.runner.run, args=(urls,), kwargs={"resume": resume}, daemon=True).start()

    def pause(self) -> None:
        if self.runner:
            self.runner.request_pause()
            self.queue.pause.setEnabled(False)
            self.queue.status.setText("Pausing after this video…")

    def cancel(self) -> None:
        if not self.confirm(
            "Discard queue?", "Stop and discard the remaining links? Saved files stay on disk."
        ):
            return
        if self.runner:
            self.runner.cancel()
            self.queue.status.setText("Stopping safely…")
            self.queue.cancel.setEnabled(False)
            self.queue.pause.setEnabled(False)
        else:
            try:
                self.checkpoint.clear()
            except OSError as exc:
                self.warn("Could not discard queue", str(exc))
                return
            self.finished("cancelled", None)

    @Slot(str, object)
    def on_event(self, kind: str, data) -> None:
        q = self.queue
        if kind == "repairing":
            self.set_health("Repairing tools…", MUTED)
            self.diag.health.setText("Restoring missing tools. This can take a few minutes.")
        elif kind == "health":
            self.checking = False
            self.sync_actions()
            self.diag.recheck.setEnabled(True)
            self.set_health("Check setup" if data else "Tools ready", RED if data else GREEN)
            self.diag.health.setText(data or "FFmpeg, FFprobe and Node.js are available.")
            self.diag.events.appendPlainText(self.diag.health.text())
        elif kind in ("channel", "channel_error"):
            self.lookup = False
            self.home.channel.setText("Add channel")
            self.sync_actions()
            if kind == "channel":
                self.merge_links(data)
            else:
                self.warn("Could not read channel", data)
        elif kind == "ready":
            self.settings = self.runner.settings
            try:
                save_settings(self.settings)
            except OSError as exc:
                self.diag.events.appendPlainText(f"Could not save preferences: {exc}")
        elif kind == "job_start":
            q.started(data)
            self.diag.events.appendPlainText(sanitize_message(f"Started {data}"))
        elif kind == "progress":
            _, message, ratio = data
            if ratio is None or not 0 < ratio < 1:
                self.diag.events.appendPlainText(message)
            q.progress(message, ratio)
        elif kind == "job_error":
            url, detail = data
            q.failed(url, detail)
            self.diag.events.appendPlainText(sanitize_message(f"Failed {url}\n{detail}"))
        elif kind in ("job_success", "job_partial"):
            item = Entry.from_result(data)
            q.saved(data.url, item.title, data.directory, data.transcript_error)
            self.diag.events.appendPlainText(f"Saved {data.directory}")
            if data.transcript_error:
                self.diag.events.appendPlainText(sanitize_message(data.transcript_error))
            try:
                self.history.record(item)
            except OSError as exc:
                self.diag.events.appendPlainText(f"Could not save history: {exc}")
            if self.stack.currentIndex() == 2:
                self.recent.refresh(self.history)
        elif kind in ("complete", "cancelled", "paused", "error"):
            self.finished(kind, data)

    def finished(self, outcome: str, error: str | None) -> None:
        self.runner = None
        self.sync_actions()
        q = self.queue
        pending = self.checkpoint.pending_urls()
        failed = len(q.errors) - q.missing_text
        count = f"{q.done} saved · {failed} failed"
        if q.missing_text:
            count += f" · {q.missing_text} saved without a transcript"
        if outcome == "complete":
            if failed:
                q.status.setText("Finished with errors")
            elif q.missing_text:
                q.status.setText("Media saved")
            else:
                q.status.setText("Download complete")
            q.message.setText(count)
        elif outcome == "paused":
            q.status.setText(f"Paused · {len(pending)} remaining")
            q.message.setText(count)
        else:
            if pending:
                q.populate(pending)
            else:
                for index in q.index.values():
                    if q.table.item(index, 1).text() in {"Waiting", "In progress"}:
                        q.table.cell(index, 1, "Stopped")
            q.status.setText("Download stopped" if error else "Cancelled")
            q.message.setText(error or count)
        q.controls(False, bool(pending))
        self.diag.events.appendPlainText(f"{q.status.text()} · {q.message.text()}")
        if error:
            self.warn("Download stopped", error)

    def clear_history(self) -> None:
        if self.confirm(
            "Clear history?", "Clear the list of completed downloads? Files will stay on disk."
        ):
            try:
                self.history.clear()
                self.recent.refresh(self.history)
            except OSError as exc:
                self.warn("Could not clear history", str(exc))

    def show_logs(self) -> None:
        open_folder(active_log_path().parent, self)

    def export_log(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, "Export log", "yt_downloader.log", "Log (*.log)"
        )
        if name:
            try:
                flush_logs()
                shutil.copy2(active_log_path(), name)
            except OSError as exc:
                self.warn("Could not export log", str(exc))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.runner:
            self.navigate(1)
            self.warn("A download is running", "Pause or cancel the queue before closing the app.")
            event.ignore()
            return
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv[:1])
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    configure_logging()
    lock = QLockFile(str(default_config_dir() / "desktop.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, "YT Downloader", "YT Downloader is already running.")
        return
    window = Application()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()
