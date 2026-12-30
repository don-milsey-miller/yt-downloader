"""Page layouts and display logic, independent of the download worker."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QSpinBox,
    QVBoxLayout,
)

from .appearance import BLUE, GREEN, INK, RED, icon
from .config import Settings
from .history import History
from .logging_config import sanitize_url
from .widgets import FormatOption, JobTable, Page, button, card, label, row, rule


class DownloadPage(Page):
    def __init__(self, window, settings: Settings) -> None:
        super().__init__(
            "New download", "Paste a YouTube link or add several to download in order."
        )
        self.links = links = card(self.body)
        header = row()
        header.addWidget(label("Video links", "section"))
        self.count = label("", "small")
        header.addWidget(self.count)
        header.addStretch()
        self.clear = button("Clear", self.clear_links, role="flat")
        header.addWidget(self.clear)
        links.addLayout(header)
        self.urls = QPlainTextEdit()
        self.urls.setAccessibleName("Video links, one per line")
        self.urls.setPlaceholderText("Paste YouTube links here, one per line")
        self.urls.setTabChangesFocus(True)
        self.urls.setMinimumHeight(95)
        self.urls.setMaximumHeight(145)
        self.urls.textChanged.connect(self.update_count)
        links.addWidget(self.urls)
        tools = row()
        tools.addWidget(button("Paste", window.paste, "paste"))
        tools.addWidget(button("Import file", window.import_file, "file", "flat"))
        self.channel = button("Add channel", window.add_channel, "channel", "flat")
        tools.addWidget(self.channel)
        tools.addStretch()
        links.addLayout(tools)
        self.update_count()

        self.output = output = card(self.body)
        options = row()
        options.addWidget(label("Download format", "section"), 1)
        self.transcript = QCheckBox("Include transcript")
        self.transcript.setCursor(Qt.CursorShape.PointingHandCursor)
        self.transcript.setToolTip("Save the spoken words in an English text file.")
        self.transcript.setChecked(settings.include_transcript)
        options.addWidget(self.transcript)
        output.addLayout(options)
        formats = row(14)
        self.audio = FormatOption("audio", "Music only", "MP3")
        self.bundle = FormatOption("video", "Video and music", "MP4 + MP3")
        group = QButtonGroup(self)
        for option in (self.audio, self.bundle):
            group.addButton(option)
            formats.addWidget(option, 1)
        (self.audio if settings.audio_only else self.bundle).setChecked(True)
        output.addLayout(formats)
        output.addSpacing(3)
        output.addWidget(rule())
        destination = row(12)
        folder = label("")
        folder.setPixmap(icon("folder").pixmap(21, 21))
        destination.addWidget(folder)
        self.path = QLineEdit(str(settings.output_dir))
        self.path.setAccessibleName("Save to")
        self.path.setReadOnly(True)
        self.path.setStyleSheet("border:none; padding:0; font-size:14px; background:transparent;")
        self.path.setCursorPosition(len(self.path.text()))
        self.path.setToolTip(self.path.text())
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label("Save to", "small"))
        text.addWidget(self.path)
        destination.addLayout(text, 1)
        destination.addWidget(button("Change", self.change_folder))
        output.addLayout(destination)
        self.body.addStretch()
        footer = row(18)
        self.tip = label("", "small", True)
        footer.addWidget(self.tip, 1)
        self.start = button("Download", window.start, "download", "primary")
        self.start.setMinimumWidth(193)
        self.start.setToolTip("Download (Ctrl+Enter)")
        footer.addWidget(self.start)
        self.body.addLayout(footer)
        self.transcript.toggled.connect(self.update_tip)
        self.update_tip()

    def update_tip(self) -> None:
        self.tip.setText(
            "The first transcript needs an extra download. This may take a few minutes."
            if self.transcript.isChecked()
            else "Only download content you own or have permission to use."
        )

    def compact(self, height: int) -> None:
        # Keep the main action in view on laptops with Windows display scaling.
        small = height < 720
        margins = (26, 14, 26, 14) if small else (34, 29, 34, 30)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(12 if small else 18)
        self.subtitle.setVisible(height >= 610)
        for panel in (self.links, self.output):
            margin = 12 if small else 19
            panel.setContentsMargins(22, margin, 22, margin)
            panel.setSpacing(8 if small else 13)
        self.urls.setMinimumHeight(68 if small else 95)
        self.urls.setMaximumHeight(max(68, min(145, height - 505)) if small else 145)

    def change_folder(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Save downloads to", self.path.text())
        if directory:
            self.path.setText(str(Path(directory)))
            self.path.setToolTip(self.path.text())

    def lines(self) -> list[str]:
        return [s.strip() for s in self.urls.toPlainText().splitlines() if s.strip()]

    def clear_links(self) -> None:
        self.urls.clear()
        self.urls.setFocus()

    def update_count(self) -> None:
        total = len({line for line in self.lines() if not line.startswith("#")})
        self.count.setText(str(total) if total else "")
        self.clear.setVisible(bool(self.urls.toPlainText()))


class QueuePage(Page):
    def __init__(self, window) -> None:
        super().__init__("Queue", "Follow each download and open its folder when it finishes.")
        controls = card(self.body)
        actions = row()
        self.status = label("Your queue is empty", "section", True)
        actions.addWidget(self.status, 1)
        self.pause = button("Pause", window.pause, "pause")
        self.cancel = button("Cancel", window.cancel, "close")
        self.resume = button("Resume", window.resume, "play", "primary")
        self.retry = button("Retry failed", window.retry, "retry")
        self.new = button("New download", window.go_home, "add")
        for action in (self.pause, self.cancel, self.resume, self.retry, self.new):
            actions.addWidget(action)
        controls.addLayout(actions)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Current stage progress")
        controls.addWidget(self.bar)
        self.message = label("", "sub", True)
        controls.addWidget(self.message)
        results = card(self.body, 1)
        self.table = JobTable(["Video", "Status", "Folder"], [150, 88])
        self.table.cellClicked.connect(self.show_details)
        results.addWidget(self.table)
        self.detail = label("", "sub", True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        results.addWidget(self.detail)
        self.errors: dict[str, str] = {}
        self.index: dict[str, int] = {}
        self.done = 0
        self.missing_text = 0
        self.controls(False, False)

    def populate(self, urls: list[str]) -> None:
        self.index = {url: i for i, url in enumerate(urls)}
        self.errors.clear()
        self.done = 0
        self.missing_text = 0
        self.detail.clear()
        self.table.setRowCount(0)
        self.table.setRowCount(len(urls))
        for i, url in enumerate(urls):
            self.table.cell(i, 0, sanitize_url(url), INK)
            self.table.cell(i, 1, "Waiting")
        self.table.scrollToTop()

    def controls(self, running: bool, pending: bool) -> None:
        self.pause.setVisible(running and len(self.index) > 1)
        self.pause.setEnabled(True)
        self.resume.setVisible(pending and not running)
        self.cancel.setVisible(running or pending)
        self.cancel.setEnabled(True)
        self.cancel.setText("Cancel" if running else "Discard")
        self.retry.setVisible(bool(self.errors) and not running and not pending)
        self.new.setVisible(not running and not pending)
        self.bar.setVisible(running)
        self.message.setVisible(bool(self.message.text()) or running)
        self.detail.setVisible(bool(self.detail.text()))

    def show_details(self, index: int, column: int) -> None:
        key = self.table.item(index, 1).data(Qt.ItemDataRole.UserRole)
        self.detail.setText(self.errors.get(key, ""))
        self.detail.setVisible(bool(self.detail.text()))

    def started(self, url: str) -> None:
        index = self.index[url]
        self.status.setText(f"Downloading {index + 1} of {len(self.index)}")
        self.table.cell(index, 1, "In progress", BLUE)
        self.table.scrollToItem(self.table.item(index, 0))
        self.progress("Preparing download", None)

    def progress(self, message: str, ratio: float | None) -> None:
        if ratio is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(max(0, min(100, round(ratio * 100))))
            message += f"   {self.bar.value()}%"
        self.message.setText(message)

    def failed(self, url: str, error: str, status: str = "Failed") -> None:
        self.errors[url] = error
        index = self.index[url]
        self.table.cell(index, 1, status, RED)
        item = self.table.item(index, 1)
        item.setToolTip(error)
        item.setData(Qt.ItemDataRole.UserRole, url)
        self.detail.setText(error)
        self.detail.show()

    def saved(
        self, url: str, title: str, folder: Path, transcript_error: str | None = None
    ) -> None:
        index = self.index[url]
        self.table.cell(index, 0, title, INK)
        self.table.folder(index, folder)
        self.done += 1
        if transcript_error:
            self.missing_text += 1
            self.failed(url, transcript_error, "Transcript failed")
        else:
            self.table.cell(index, 1, "Complete", GREEN)


class HistoryPage(Page):
    def __init__(self, window) -> None:
        super().__init__("History", "Your 200 most recent successful downloads on this PC.")
        results = card(self.body, 1)
        header = row()
        header.addWidget(label("Recent downloads", "section"))
        header.addStretch()
        self.clear = button("Clear history", window.clear_history, role="flat")
        header.addWidget(self.clear)
        results.addLayout(header)
        self.table = JobTable(["Video", "Format", "Completed", "Folder"], [140, 157, 88])
        results.addWidget(self.table)
        self.placeholder = label("Completed downloads will appear here.", "sub")
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        results.addWidget(self.placeholder, 1)

    def refresh(self, history: History) -> None:
        self.placeholder.setVisible(not history.items)
        self.table.setVisible(bool(history.items))
        self.clear.setEnabled(bool(history.items))
        self.table.setRowCount(0)
        self.table.setRowCount(len(history.items))
        for i, item in enumerate(history.items):
            self.table.cell(i, 0, item.title, INK)
            self.table.cell(i, 1, item.kind)
            self.table.cell(i, 2, item.finished)
            self.table.folder(i, Path(item.folder))


class SettingsPage(Page):
    def __init__(self, window, settings: Settings) -> None:
        super().__init__("Settings", "Changes apply to your next download.")
        transcript = card(self.body)
        transcript.addWidget(label("English transcription", "section"))
        self.model = QComboBox()
        self.model.setAccessibleName("Transcription model")
        self.model.addItem("Standard · Faster on most PCs", "small.en")
        self.model.addItem("Larger · Uses more memory and disk space", "medium.en")
        self.model.setCurrentIndex(int(settings.model_name == "medium.en"))
        transcript.addWidget(self.model)
        transcript.addWidget(label("Used when you select Include transcript.", "small"))
        advanced = card(self.body)
        advanced.addWidget(label("Request pacing", "section"))
        advanced.addWidget(
            label(
                "The defaults help reduce rate limits. Higher delays slow down a queue.",
                "sub",
                True,
            )
        )
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.delays = []
        for title, value in (
            ("Between requests", settings.request_delay_seconds),
            ("Minimum download delay", settings.min_download_delay_seconds),
            ("Maximum download delay", settings.max_download_delay_seconds),
        ):
            field = QDoubleSpinBox()
            field.setMaximum(max(86400.0, value))
            field.setValue(value)
            field.setSuffix(" seconds")
            field.setSingleStep(0.25)
            form.addRow(title, field)
            self.delays.append(field)
        self.fragments = QSpinBox()
        self.fragments.setRange(1, 8)
        self.fragments.setValue(settings.concurrent_fragments)
        form.addRow("Concurrent fragments", self.fragments)
        self.agent = QLineEdit(settings.user_agent)
        self.agent.setPlaceholderText("Optional")
        form.addRow("Browser User-Agent", self.agent)
        advanced.addLayout(form)
        actions = row()
        self.feedback = label("", "sub")
        actions.addWidget(self.feedback, 1)
        actions.addWidget(button("Save settings", window.save_preferences, "check", "primary"))
        self.body.addLayout(actions)
        self.body.addStretch()


class DiagnosticsPage(Page):
    def __init__(self, window) -> None:
        super().__init__(
            "Diagnostics", "Check this PC and review activity from the current session."
        )
        tools = card(self.body)
        check = row()
        self.health = label("Checking tools…", "sub", True)
        check.addWidget(self.health, 1)
        self.recheck = button("Check again", window.check_tools, "retry")
        check.addWidget(self.recheck)
        self.setup = button("Get Setup.exe", window.get_setup, "external")
        self.setup.setToolTip("Download the latest installer to update or repair the app.")
        check.addWidget(self.setup)
        tools.addLayout(check)
        activity = card(self.body, 1)
        bar = row()
        bar.addWidget(label("Activity", "section"), 1)
        bar.addWidget(button("Open logs", window.show_logs, "folder", "flat"))
        bar.addWidget(button("Export log", window.export_log, "external", "flat"))
        activity.addLayout(bar)
        self.events = QPlainTextEdit()
        self.events.setReadOnly(True)
        self.events.setMaximumBlockCount(500)
        self.events.setMinimumHeight(160)
        activity.addWidget(self.events)
        activity.addWidget(label("Review file paths and video IDs before sharing a log.", "small"))
