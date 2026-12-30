"""Desktop controls shared by the five application pages."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .appearance import BLUE, INK, MUTED, icon


def row(spacing: int = 10) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    layout.setContentsMargins(0, 0, 0, 0)
    return layout


def label(text: str, role: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(role)
    widget.setWordWrap(wrap)
    return widget


def button(
    text: str,
    action: Callable,
    symbol: str = "",
    role: str = "",
) -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(role)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(action)
    if symbol:
        widget.setIcon(icon(symbol, "#ffffff" if role == "primary" else INK))
        size = 19 if role in {"nav", "primary"} else 16
        widget.setIconSize(QSize(size, size))
    return widget


def rule() -> QFrame:
    divider = QFrame()
    divider.setObjectName("rule")
    divider.setFixedHeight(1)
    return divider


def card(parent: QVBoxLayout, stretch: int = 0) -> QVBoxLayout:
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22, 19, 22, 19)
    layout.setSpacing(13)
    parent.addWidget(frame, stretch)
    return layout


class Page(QWidget):
    def __init__(self, title: str, subtitle: str) -> None:
        super().__init__()
        self.setObjectName("page")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(34, 29, 34, 30)
        self.body.setSpacing(18)
        header = QVBoxLayout()
        header.setSpacing(4)
        header.addWidget(label(title, "title"))
        self.subtitle = label(subtitle, "sub", True)
        header.addWidget(self.subtitle)
        self.body.addLayout(header)


class FormatOption(QPushButton):
    def __init__(self, symbol: str, title: str, hint: str) -> None:
        super().__init__()
        self.setObjectName("option")
        self.setCheckable(True)
        self.setAccessibleName(f"{title}. {hint}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 10, 14, 10)
        layout.setSpacing(12)
        self.symbol = symbol
        self.picture = label("")
        self.picture.setFixedSize(36, 36)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.picture)
        description = QVBoxLayout()
        description.setSpacing(2)
        description.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        description.addWidget(label(title, "section"))
        description.addWidget(label(hint, "small", True))
        layout.addLayout(description, 1)
        self.tick = label("")
        self.tick.setFixedSize(18, 18)
        self.tick.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.tick)
        self.toggled.connect(self._refresh)
        self._refresh(False)

    def _refresh(self, selected: bool) -> None:
        self.picture.setPixmap(icon(self.symbol, BLUE if selected else INK).pixmap(21, 21))
        self.picture.setStyleSheet(
            f"background: {'#e1eaff' if selected else '#f0f3f8'}; border-radius: 10px;"
        )
        self.tick.clear()
        if selected:
            self.tick.setPixmap(icon("check", "white").pixmap(14, 14))
        self.tick.setStyleSheet(
            "border-radius:9px;"
            + ("background:#315eea;" if selected else "border:1px solid #bdc8da;")
        )


def open_folder(path: Path, parent: QWidget) -> None:
    if not path.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        QMessageBox.warning(parent, "Folder unavailable", f"Could not open {path}.")


class JobTable(QTableWidget):
    """One row per job. Narrow columns stay fixed while the title expands."""

    def __init__(self, columns: list[str], widths: list[int]) -> None:
        super().__init__(0, len(columns))
        self.setHorizontalHeaderLabels(columns)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setMinimumHeight(185)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(50)
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col, width in enumerate(widths, 1):
            self.setColumnWidth(col, width)

    def cell(self, index: int, column: int, text: str, color: str = MUTED) -> None:
        item = QTableWidgetItem(text)
        item.setForeground(QColor(color))
        item.setToolTip(text)
        self.setItem(index, column, item)

    def folder(self, index: int, directory: Path) -> None:
        action = button("Open", lambda: open_folder(directory, self), "external", "flat")
        action.setToolTip(str(directory))
        self.setCellWidget(index, self.columnCount() - 1, action)
