"""Shared palette, vector icons and control styles for the native client."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QPushButton

PATHS = {
    "send": "M12 19V5 M5 12l7-7 7 7",
    "stop": "M7 7h10v10H7z",
    "copy": "M9 9h11v12H9z M15 5V3H4v12h1",
    "check": "M4 12l5 5L20 6",
    "new": "M12 5v14 M5 12h14",
    "chat": "M5 4h14q2 0 2 2v10q0 2-2 2H9l-5 3v-4q-1 0-1-2V6q0-2 2-2z",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6",
    "panel": "M4 4h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V5q0-1 1-1 M9 4v16",
    "down": "M6 9l6 6 6-6",
    "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2",
    "spark": "M10 4Q10 13 2 13 10 13 10 22 10 13 18 13 10 13 10 4 M18 2v6 M15 5h6",
    "model": "M12 2l10 5-10 5L2 7z M2 12l10 5 10-5 M2 17l10 5 10-5",
    "settings": "M3 6h4m4 0h10 M3 12h10m4 0h4 M3 18h4m4 0h10 M11 6a2 2 0 1 0-4 0 2 2 0 1 0 4 0 M17 12a2 2 0 1 0-4 0 2 2 0 1 0 4 0 M11 18a2 2 0 1 0-4 0 2 2 0 1 0 4 0",
    "refresh": "M20 9a8 8 0 1 0 0 6 M20 3v6h-6",
    "tools": "M14 5a5 5 0 0 0-6 6L3 16a3 3 0 0 0 4 4l6-6a5 5 0 0 0 6-6l-4 3-3-3z",
    "close": "M6 6l12 12 M18 6L6 18",
}

LOGO = """<defs><linearGradient id="v" x1="0" y1="0" x2=".9" y2="1">
<stop stop-color="#9986fa"/><stop offset="1" stop-color="#5743bd"/></linearGradient></defs>
<rect width="24" height="24" rx="8" fill="url(#v)"/>
<path fill="white" d="M12 4a8 8 0 1 0 8 9A7 7 0 0 1 12 4"/>
<path fill="#ffe8aa" d="M17 3Q17 7 13 7 17 7 17 11 17 7 21 7 17 7 17 3"/>"""


def icon(name: str, color: str = "#66647d", size: int = 18) -> QIcon:
    body = (
        LOGO
        if name == "logo"
        else (
            f'<path stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round" fill="none" d="{PATHS[name]}"/>'
        )
    )
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
    image = QPixmap(size * 2, size * 2)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    image.setDevicePixelRatio(2)
    return QIcon(image)


class Picker(QPushButton):
    """Draw the chevron independently of available font glyphs."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isEnabled():
            with QPainter(self) as painter:
                icon("down", size=14).paint(
                    painter, self.width() - 23, (self.height() - 14) // 2, 14, 14
                )


def button(text="", glyph="", kind="flat", tip="", color="#66647d", *, picker=False):
    b = Picker(text) if picker else QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if glyph:
        b.setIcon(icon(glyph, color))
        b.setIconSize(QSize(18, 18))
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    return b


def label(text="", kind=""):
    # Session names, diagnostics and generated messages are always untrusted text.
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(kind)
    widget.setText(text)
    return widget


STYLE = """
QFrame#rail { background:#f6f6fc; border-right:1px solid #ecebf4; }
QFrame#header { border-bottom:1px solid #efedf5; }
QDialog QPlainTextEdit { background:#f7f6fc; border-radius:8px; padding:8px; }
QMenu { border:1px solid #e3e1ee; padding:5px; }
QMenu::item { padding:8px 18px; }
QMenu::item:selected { background:#ebe8fa; }
QLabel#brand { font-family:"Segoe UI"; font-size:23px; font-weight:700; color:#302a50; }
QLineEdit, QComboBox { border:1px solid #e3e2ee; background:#fff; padding:8px; border-radius:9px; }
QLineEdit:focus, QComboBox:focus { border-color:#a99aed; }
QComboBox::drop-down { border:none; width:26px; }
QComboBox::down-arrow { image:none; }
QComboBox QAbstractItemView { background:white; selection-background-color:#e8e4fc; selection-color:#483798; }
QListWidget { background:transparent; border:none; outline:none; }
QListWidget::item { color:#555269; padding:10px 6px; border-radius:8px; }
QListWidget::item:hover { background:#eeedf6; }
QListWidget::item:selected { background:#e8e4fc; color:#4d3eac; }
QWidget { color:#28263f; font-size:14px; }
QMainWindow, QDialog, QWidget#base, QMenu { background:#fff; }
QLabel, QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; border:0; }
QLabel#muted { color:#77768c; font-size:12px; }
QLabel#title { font-size:16px; font-weight:600; }
QLabel#headline { font-size:27px; font-weight:600; }
QLabel#sub { font-size:14px; color:#74728a; }
QLabel#notice { background:#fff4e6; color:#87471c; border-radius:8px; padding:9px; }
QPushButton { background:transparent; border:1px solid transparent; border-radius:9px;
              padding:7px 10px; }
QPushButton:hover { background:#efedf9; }
QPushButton:pressed { background:#e4dff9; }
QPushButton#primary, QPushButton#send { background:#6554ce; color:white; font-weight:600; }
QPushButton#primary:hover, QPushButton#send:hover { background:#5242b8; }
QPushButton#send { border-radius:18px; padding:0; }
QPushButton#send:disabled { background:#c5bfeb; }
QPushButton#outline { background:#fff; border:1px solid #e4e3ee; }
QPushButton#outline:hover { background:#f7f5ff; border-color:#c2baea; }
Picker, Picker#outline { padding-right:29px; }
QPushButton:disabled { color:#a3a2b2; }
QPushButton:focus { border:1px solid #a99aed; }
QPushButton#small { padding:3px; border-radius:6px; }
QWidget#composer { background:white; border:1px solid #dcd9eb; border-radius:20px; }
QWidget#composer[active="true"] { border:1px solid #aa9ee9; }
QPlainTextEdit { border:0; background:transparent; font-size:15px; selection-background-color:#8174d9; }
QTextEdit#user, QTextEdit#answer { padding:12px 16px; border-radius:15px; font-size:15px; }
QTextEdit#user { background:#ece8ff; color:#392d70; border-top-right-radius:4px; }
QTextEdit#answer { background:#f5f5fa; border-top-left-radius:4px; }
QScrollBar:vertical { width:7px; background:transparent; }
QScrollBar::handle:vertical { background:#d6d4e3; border-radius:3px; min-height:28px; }
QScrollBar::sub-line:vertical, QScrollBar::add-line:vertical { height:0; }
QScrollBar::sub-page:vertical, QScrollBar::add-page:vertical { background:none; }
QToolTip { background:#333147; color:white; padding:5px; border:0; }
"""
