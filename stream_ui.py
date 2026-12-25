"""Visual components for the StreamNest desktop window."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QSize, QRectF, QPoint, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

BG = "#101016"
TEXT = "#f6f5fc"
DIM = "#a7a6bb"
ACCENT = "#b79aff"
CENTER = Qt.AlignmentFlag.AlignCenter
TOP = Qt.AlignmentFlag.AlignTop
EXPAND = QSizePolicy.Policy.Expanding
FIXED = QSizePolicy.Policy.Fixed

STYLE = """
QWidget { color: #f6f5fc; font: 14px "Segoe UI"; background: transparent; }
QMainWindow, QDialog, QMessageBox { background: #101016; }
QFrame#rail { background: #17171f; border-right: 1px solid #282833; }
QFrame#divider { background: #2b2b37; }
QFrame#composer { background: #1e1e29; border: 1px solid #373747; border-radius: 17px; }
QFrame#field { background: #12121b; border: 1px solid #3c3c4b; border-radius: 11px; }
QFrame#field[focus="true"], QLineEdit:focus { border-color: #a080f6; }
QFrame#field[error="true"] { border-color: #fc839e; }
QFrame#card { background: #1b1b25; border: 1px solid #2f2f3d; border-radius: 13px; }
QFrame#card:hover { border-color: #454457; }
QFrame#avatar { background: #302543; border-radius: 10px; }
QLineEdit { padding: 9px 12px; background: #171720; border: 1px solid #393947;
            selection-background-color: #7542d9; border-radius: 8px; }
QLineEdit#link { background: transparent; border: 0; font-size: 15px; padding: 0 4px; }
QLineEdit:disabled { color: #808097; }
QPushButton { border: 1px solid #414150; border-radius: 9px; padding: 0px 13px;
              background: #2a2a37; color: #efeef9; font-weight: 600; }
QPushButton:hover { background: #353545; border-color: #5a596e; }
QPushButton:pressed { background: #232333; }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #9256fc, stop:1 #723dee);
                       color: white; border: 1px solid #a473ff; padding: 0px 20px; }
QPushButton#primary:hover { background: #985eff; }
QPushButton#primary:pressed { background: #6834d1; }
QPushButton#quiet, QPushButton#tool, QPushButton#nav, QPushButton#channel {
    background: transparent; border: 1px solid transparent; color: #c4c3d5; }
QPushButton#tool { padding: 0; border-radius: 7px; }
QPushButton#quiet { padding: 0px 8px; font-size: 13px; }
QPushButton#nav, QPushButton#channel { text-align: left; font-size: 15px; }
QPushButton#channel { padding: 0px 4px; font-size: 14px; }
QPushButton#nav:hover, QPushButton#tool:hover, QPushButton#channel:hover, QPushButton#quiet:hover {
    background: #292935; color: #ffffff; }
QPushButton#nav:checked { background: #302544; color: #c5acff; border-color: #443162; }
QPushButton#option { text-align: left; font-size: 13px; padding: 0px 12px; font-weight: 500; }
QPushButton#danger { color: #ffaab5; background: #412432; border-color: #632f40; }
QPushButton#danger:hover { background: #5a2c40; }
QPushButton#add { background: #1c1c27; border: 1px dashed #48475b; color: #d4c8ff; }
QPushButton#add:hover { background: #29263a; border-color: #b08aff; }
QPushButton:focus { border-color: #b18cf8; }
QPushButton:disabled, QPushButton#option:disabled { color: #848397; background:#23232e; border-color:#353541; }
QMenu { background: #252532; border:1px solid #464658; padding: 6px; border-radius: 8px; }
QMenu::item { padding: 8px 22px 8px 12px; border-radius: 5px; }
QMenu::item:selected { background: #483471; }
QMenu::separator { height:1px; background:#393946; margin:5px 6px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { width: 6px; background: transparent; margin: 2px 0; }
QScrollBar::handle:vertical { background: #454456; border-radius: 3px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: #605e73; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QProgressBar { background: #363446; border-radius: 3px; border: 0; }
QProgressBar::chunk { background: #ac80ff; border-radius: 3px; }
QPlainTextEdit { background: #181821; border: 1px solid #303040; padding: 12px;
                 border-radius: 12px; color: #c1bfd7; font: 13px "Consolas"; }
QToolTip { background: #302f40; color: #fff; border: 1px solid #504e67; padding: 6px; }
QCheckBox { spacing: 9px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #626074; border-radius: 5px; }
QCheckBox::indicator:checked { background: #9256fc; border: 3px solid #463361; width: 12px; height: 12px; }
"""

PATHS = {
    "chat": "M6 3h12q3 0 3 3v9q0 3-3 3h-7l-6 4v-4q-2 0-2-3V6q0-3 3-3zM8 9h8M8 13h5",
    "download": "M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
    "history": "M3 11a9 9 0 1 1 2.3 7M3 5v6h6m3-4v5l3.5 2.2",
    "log": "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M6 9l3 3-3 3m6 0h5",
    "settings": "M10 2h4l.7 2.5 2.2 1.3 2.6-.6 2 3.5-1.9 2v2.6l1.9 2-2 3.5-2.6-.6-2.2 1.3L14 22h-4l-.7-2.5-2.2-1.3-2.6.6-2-3.5 1.9-2v-2.6l-1.9-2 2-3.5 2.6.6 2.2-1.3zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0",
    "link": "M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2m3 6a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2",
    "paste": "M9 5H6q-2 0-2 2v13q0 2 2 2h12q2 0 2-2V7q0-2-2-2h-3M9 3h6v4H9zM8 12h8m-8 4h5",
    "folder": "M2 6q0-2 2-2h6l2 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2zM2 11h20",
    "add": "M12 5v14M5 12h14", "close": "M6 6l12 12M6 18 18 6",
    "queue": "M3 6h14M3 12h10M3 18h7m8-5v8m-4-4h8",
    "quality": "M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M8 21h8M7 9v5m3-5v5m-3-2.5h3M14 9h1q3 0 3 2.5T15 14h-1z",
    "clock": "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2",
    "chevron": "M6 9l6 6 6-6", "more": "M5 12h.5m6.2 0h.5m6.2 0h.5",
    "check": "M4 12l5 5L20 6", "stop": "M5 5h14v14H5z", "play": "M6 4v16l14-8z",
    "live": "M14 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0M8 7a6.4 6.4 0 0 0 0 10M16 7a6.4 6.4 0 0 1 0 10M5 4a10.5 10.5 0 0 0 0 16M19 4a10.5 10.5 0 0 1 0 16",
    "video": "M5 4h14q3 0 3 3v10q0 3-3 3H5q-3 0-3-3V7q0-3 3-3M10 9v6l5-3z",
    "star": "M12 2l3.1 6.4 7 1-5.1 5 1.2 7L12 18l-6.2 3.4 1.2-7-5.1-5 7-1z",
    "pencil": "M4 15 16 3q1-1 2 0l3 3q1 1 0 2L9 20l-6 1zM14 5l5 5",
    "disk": "M3 13l2-8h14l2 8M5 12h14q2 0 2 2v4q0 2-2 2H5q-2 0-2-2v-4q0-2 2-2M7 16h.5m3 0h.5",
    "search": "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0M16 16l5.5 5.5",
}


def svg_pixmap(svg, width, height):
    pix = QPixmap(width * 2, height * 2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return pix


def icon(name, color=DIM, size=20, solid=False):
    fill = color if solid else "none"
    stroke = 3.4 if name == "more" else 1.8
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" fill="{fill}" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    return QIcon(svg_pixmap(svg, size, size))


def brand():
    return svg_pixmap("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">
    <defs><linearGradient id="a" x2=".75" y2="1"><stop stop-color="#c591ff"/><stop offset="1" stop-color="#7136ee"/></linearGradient></defs>
    <rect x="1" y="1" width="38" height="38" rx="12" fill="url(#a)"/>
    <path d="M9 17v6m5-11v16m6-20v24m6-20v16m5-11v6" stroke="white" stroke-width="3.2" stroke-linecap="round"/></svg>""", 40, 40)


def inbox():
    return svg_pixmap("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 190 112">
    <defs><linearGradient id="a" x2="0.25" y2="1"><stop stop-color="#554381"/><stop offset="1" stop-color="#252039"/></linearGradient>
    <linearGradient id="b" x2="0" y2="1"><stop stop-color="#d3b7ff"/><stop offset="1" stop-color="#9966ff"/></linearGradient>
    <radialGradient id="c"><stop stop-color="#7e46da" stop-opacity=".23"/><stop offset="1" stop-color="#7e46da" stop-opacity="0"/></radialGradient></defs>
    <ellipse cx="95" cy="60" rx="95" ry="51" fill="url(#c)"/>
    <g stroke-linejoin="round" stroke-width="1.8">
    <path d="M55 65l11-27q1-4 6-4h46q5 0 6 4l11 27v18q0 8-8 8H63q-8 0-8-8z" stroke="#8465bf" fill="#241e38"/>
    <path d="M64 63l7-20h48l7 20" stroke="#554280" fill="none"/>
    <path d="M55 65h23q3 0 5 4 2 6 8 6h8q6 0 8-6 2-4 5-4h23v18q0 8-8 8H63q-8 0-8-8z" fill="url(#a)" stroke="#a078ec"/>
    <path d="M95 14v41m-11-11 11 11 11-11" stroke="#241e38" stroke-width="13" fill="none" stroke-linecap="round"/>
    <path d="M95 14v41m-11-11 11 11 11-11" stroke="url(#b)" stroke-width="6" fill="none" stroke-linecap="round"/></g>
    <path fill="#bb92ff" d="M43 25l2 7 7 2-7 2-2 7-2-7-7-2 7-2zM144 13l1.5 5 5 1.5-5 1.5-1.5 5-1.5-5-5-1.5 5-1.5zM153 64l1 4 4 1-4 1-1 4-1-4-4-1 4-1z"/>
    <g fill="#7651ae"><circle cx="27" cy="60" r="2"/><circle cx="165" cy="45" r="2.5"/><circle cx="58" cy="13" r="1.5"/></g></svg>""", 190, 112)


def row(parent=None, gap=8, pad=(0, 0, 0, 0)):
    layout = QHBoxLayout(parent)
    layout.setContentsMargins(*pad)
    layout.setSpacing(gap)
    return layout


def column(parent=None, gap=8, pad=(0, 0, 0, 0)):
    layout = QVBoxLayout(parent)
    layout.setContentsMargins(*pad)
    layout.setSpacing(gap)
    return layout


def frame(name):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def line():
    widget = frame("divider")
    widget.setFixedHeight(1)
    return widget


def label(text="", size=14, color=TEXT, weight=400):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setStyleSheet(f"font-size:{size}px; color:{color}; font-weight:{weight};")
    return widget


def picture(pixmap):
    w = QLabel()
    w.setPixmap(pixmap)
    w.setAlignment(CENTER)
    return w


def button(text, glyph=None, action=None, style="", height=40, tip="", color=None):
    b = QPushButton((" " if text and glyph else "") + text)
    b.setObjectName(style)
    b.setFixedHeight(height)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setAutoDefault(False)
    if glyph:
        size = 20 if style == "nav" else 18
        b.setIcon(icon(glyph, color or (TEXT if style == "primary" else DIM), size))
        b.setIconSize(QSize(size, size))
    if not text:
        b.setFixedWidth(height)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    if action:
        b.clicked.connect(action)
    return b


def tool(glyph, tip, action, size=32, color=DIM):
    return button("", glyph, action, "tool", size, tip, color)


def refresh(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class Choice(QPushButton):
    changed = Signal()

    def __init__(self, values, choice, glyph, width):
        super().__init__()
        self.setObjectName("option")
        self.setFixedSize(width, 42)
        self.setIcon(icon(glyph, "#c3bed7"))
        self.setIconSize(QSize(18, 18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.values = values
        self.select(choice if choice in values else values[0])
        self.arrow = picture(icon("chevron", DIM, 16).pixmap(16, 16))
        self.arrow.setParent(self)
        self.arrow.move(width - 28, 13)
        self.arrow.setFixedSize(16, 16)
        self.arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clicked.connect(self.show_list)

    def select(self, value):
        self.value = value
        self.setText(" " + value)
        self.changed.emit()

    def show_list(self):
        menu = QMenu(self)
        menu.setMinimumWidth(self.width())
        for value in self.values:
            action = menu.addAction(value)
            if value == self.value:
                action.setIcon(icon("check", ACCENT))
        selected = menu.exec(self.mapToGlobal(QPoint(0, self.height() + 4)))
        if selected:
            self.select(selected.text())
        menu.deleteLater()


class Banner(QWidget):
    def __init__(self):
        super().__init__()
        self.cover = QPixmap(str(Path(__file__).with_name("sunset.png")))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        width = self.width()
        if not self.cover.isNull():
            ratio = self.cover.width() / self.cover.height()
            w = max(660, min(890, width))
            h = w / ratio
            p.drawPixmap(QRectF(width - w, 0, w, h), self.cover, QRectF(self.cover.rect()))
            shade = QLinearGradient(width - w, 0, width, 0)
            for pos, alpha in [(0, 255), (.24, 192), (.59, 0)]:
                shade.setColorAt(pos, QColor(16, 16, 22, alpha))
            p.fillRect(self.rect(), shade)
            p.fillRect(0, 0, max(0, width - w), self.height(), QColor(BG))
            fade = QLinearGradient(0, 0, 0, h)
            fade.setColorAt(0, QColor(16, 16, 22, 0))
            fade.setColorAt(.48, QColor(16, 16, 22, 0))
            fade.setColorAt(1, QColor(BG))
            p.fillRect(self.rect(), fade)
        p.end()


class ListArea(QScrollArea):
    def __init__(self, gap=10):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        self.items = column(holder, gap)
        self.items.setAlignment(TOP)
        self.setWidget(holder)

    def clear(self):
        while self.items.count():
            w = self.items.takeAt(0).widget()
            w.hide()
            w.deleteLater()


class Elided(QLabel):
    def __init__(self, text="", size=14, color=TEXT, weight=400):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setStyleSheet(f"font-size:{size}px; color:{color}; font-weight:{weight};")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, FIXED)
        self.setMinimumWidth(20)
        self.full = ""
        self.show_text(text)

    def show_text(self, value):
        self.full = value
        self.setToolTip(value)
        self.setText(self.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.show_text(self.full)
