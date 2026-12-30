"""Shared desktop palette, vector symbols and widget styles."""

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

BLUE = "#315eea"
INK = "#41516b"
MUTED = "#697992"
GREEN = "#128265"
RED = "#bb3d48"

_PATHS = {
    "add": "M12 5v14M5 12h14",
    "queue": "M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1",
    "history": "M3 4v5h5M3.5 9a9 9 0 1 1 .5 7M12 7v5l3 2",
    "settings": (
        "M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10"
        "M7 6a2 2 0 1 1 4 0a2 2 0 1 1-4 0"
        "M13 12a2 2 0 1 1 4 0a2 2 0 1 1-4 0"
        "M7 18a2 2 0 1 1 4 0a2 2 0 1 1-4 0"
    ),
    "activity": "M2 12h5L10 4l4 16 3-8h5",
    "folder": "M2 7V5q0-1 2-1h5l3 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V7zM2 10h20",
    "audio": "M9 17V5l12-2v12M9 9l12-2M9 17a3 3 0 1 1-6 0a3 3 0 1 1 6 0"
    "M21 15a3 3 0 1 1-6 0a3 3 0 1 1 6 0",
    "video": "M5 4h14q3 0 3 3v10q0 3-3 3H5q-3 0-3-3V7q0-3 3-3zM10 8.5v7l5.5-3.5z",
    "channel": "M3 7h18v12H3zM6 3h12M10 11v4l4-2z",
    "paste": "M8 5H5v16h14V5h-3M8 3h8v4H8zM9 12h6m-6 4h4",
    "file": "M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4",
    "download": "M12 3v12m-5-5 5 5 5-5M4 16v3q0 2 2 2h12q2 0 2-2v-3",
    "check": "M5 12l4.5 4.5L19 7",
    "pause": "M8 5v14M16 5v14",
    "play": "M7 4v16l13-8z",
    "retry": "M20 4v6h-6M20 10a8.5 8.5 0 1 0-.5 6",
    "close": "M6 6l12 12M18 6 6 18",
    "external": "M14 3h7v7m0-7L11 13M10 5H4v15h15v-6",
    "link": "M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2"
    "M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2",
}
_LOGO = """
<defs><linearGradient id="brand" x2="0.85" y2="1">
<stop stop-color="#537eff"/><stop offset="1" stop-color="#2447d7"/>
</linearGradient></defs><rect width="24" height="24" rx="7" fill="url(#brand)"/>
<path d="M12 5v10m-4-4 4 4 4-4M6.5 18.5h11"
 fill="none" stroke="white" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>
"""
_icons: dict[tuple[str, str], QIcon] = {}


def icon(name: str, color: str = INK) -> QIcon:
    if (name, color) not in _icons:
        body = (
            _LOGO
            if name == "brand"
            else (
                f'<path d="{_PATHS[name]}" fill="none" stroke="{color}" '
                'stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>'
            )
        )
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        result = QIcon()
        for size in (24, 32, 48, 64, 128, 256) if name == "brand" else (16, 20, 24, 32, 48, 64):
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            result.addPixmap(pixmap)
        _icons[name, color] = result
    return _icons[name, color]


STYLE = """
QWidget { font-family: "Segoe UI"; font-size: 14px; color: #17233b;
          selection-background-color: #315eea; selection-color: white; }
QMainWindow, QStackedWidget, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {
    background: #f6f8fc; border: none;
}
QWidget#sidebar { background: white; border-right: 1px solid #e3e8f0; }
QLabel { background: transparent; border: none; }
QLabel#brand { font-size: 17px; font-weight: 700; }
QLabel#title { font-size: 28px; font-weight: 700; letter-spacing: -0.6px; }
QLabel#section { font-size: 16px; font-weight: 600; }
QLabel#sub { color: #617089; }
QLabel#small { color: #63718a; font-size: 13px; }
QLabel#caption { color: #52627d; font-size: 12px; font-weight: 600; }
QFrame#card { background: white; border: 1px solid #e0e6ef; border-radius: 15px; }
QFrame#rule { background: #e4e9f2; max-height: 1px; }
QPushButton {
    background: white; border: 1px solid #d8e0eb; border-radius: 8px;
    padding: 8px 14px; font-weight: 600; color: #36465f; min-height: 19px;
}
QPushButton:hover { background: #f5f8ff; border-color: #a7b9e1; }
QPushButton:pressed { background: #e8eefb; }
QPushButton:disabled { color: #93a0b2; background: #f4f6fa; }
QPushButton#nav { text-align: left; padding: 12px 14px; border: 1px solid transparent;
                   color: #56647e; border-radius: 9px; }
QPushButton#nav:hover, QPushButton#flat:hover { background: #f4f6fa; }
QPushButton#nav:checked { background: #edf2ff; color: #274fd9; }
QPushButton#flat { border: 1px solid transparent; padding: 7px; font-size: 13px; }
QPushButton#primary {
    background: #315eea; border: 1px solid #315eea; color: white;
    padding: 11px 22px; font-size: 15px; border-radius: 10px;
}
QPushButton#primary:hover { background: #234bce; border-color: #234bce; }
QPushButton#primary:pressed { background: #1d3cab; }
QPushButton#primary:disabled { background: #93a9ef; border-color: #93a9ef; }
QPushButton#option { padding: 0; min-height: 84px; border-radius: 11px; }
QPushButton#option:checked { border: 2px solid #416af4; background: #f2f6ff; }
QPushButton:focus, QPushButton#nav:focus, QPushButton#flat:focus,
QPushButton#option:focus { border: 1px solid #6088ff; }
QPushButton#primary:focus { border: 2px solid #143aab; }
QPushButton#option:checked:focus { border: 2px solid #234bce; }
QPlainTextEdit, QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {
    padding: 9px; border: 1px solid #d6deea; border-radius: 8px;
    background: white; color: #23324c;
}
QPlainTextEdit { padding: 12px; }
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {
    border-color: #5178ef;
}
QComboBox QAbstractItemView { background: white; color: #23324c; }
QProgressBar { border: 0; background: #e7edf6; border-radius: 4px; max-height: 8px; }
QProgressBar::chunk { border-radius: 4px; background: #315eea; }
QTableWidget { background: white; border: none; outline: none; gridline-color: #e7edf5;
               selection-color: #20375f; selection-background-color: #eef3ff; }
QHeaderView::section { background: #f6f8fc; border: none; padding: 9px 6px;
                        font-size: 13px; font-weight: 600; color: #62708a; }
QScrollBar:vertical { width: 9px; background: transparent; }
QScrollBar::handle:vertical { background: #c7d1e1; border-radius: 4px; min-height: 25px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: #1d2d45; color: white; padding: 6px; border: none; }
"""
