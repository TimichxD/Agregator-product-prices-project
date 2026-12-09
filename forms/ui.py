"""Компоненты, общие для разделов приложения."""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)


ICON_PATHS = {
    "home": [[(3, 10), (10, 4), (17, 10), (17, 17), (12, 17), (12, 12),
              (8, 12), (8, 17), (3, 17), (3, 10)]],
    "catalog": [[(x, y), (x+5, y), (x+5, y+5), (x, y+5), (x, y)]
                for x in (3, 12) for y in (3, 12)],
    "cart": [[(2, 4), (5, 4), (7, 13), (16, 13), (18, 6), (6, 6)]],
    "list": [[(2, 6), (4, 8), (7, 4)], [(9, 6), (18, 6)],
             [(2, 13), (4, 15), (7, 11)], [(9, 13), (18, 13)]],
    "map": [[(3, 5), (7, 3), (13, 6), (17, 4), (17, 15), (13, 17), (7, 14),
             (3, 16), (3, 5)], [(7, 3), (7, 14)], [(13, 6), (13, 17)]],
    "compare": [[(3, 16), (17, 16)], [(5, 13), (5, 8)], [(10, 13), (10, 4)],
                [(15, 13), (15, 6)]],
    "money": [[(4, 5), (16, 5), (16, 16), (4, 16), (4, 5)],
              [(4, 8), (16, 8)], [(11, 12), (14, 12)]],
    "theme": [[(10, 2), (10, 4)], [(10, 16), (10, 18)], [(2, 10), (4, 10)],
              [(16, 10), (18, 10)], [(4, 4), (6, 6)], [(14, 14), (16, 16)],
              [(16, 4), (14, 6)], [(4, 16), (6, 14)]],
    "settings": [[(3, 5), (17, 5)], [(3, 10), (17, 10)], [(3, 15), (17, 15)],
                 [(7, 3), (7, 7)], [(13, 8), (13, 12)], [(8, 13), (8, 17)]],
    "search": [[(12, 12), (17, 17)]],
    "more": [],
    "photo": [[(3, 4), (17, 4), (17, 16), (3, 16), (3, 4)],
              [(4, 14), (8, 10), (11, 13), (14, 9), (17, 12)]],
    "pin": [[(10, 18), (5, 12), (4, 9), (5, 5), (8, 3), (12, 3), (15, 5),
             (16, 9), (15, 12), (10, 18)]],
    "moon": [[(10, 3), (8, 6), (8, 9), (10, 12), (13, 13), (17, 12), (15, 15),
              (12, 17), (8, 17), (5, 15), (3, 12), (3, 9), (5, 5), (10, 3)]],
    "basket": [[(2, 8), (18, 8), (16, 17), (4, 17), (2, 8)], [(6, 8), (8, 3)],
               [(14, 8), (12, 3)], [(8, 11), (8, 14)], [(12, 11), (12, 14)]],
    "tag": [[(2, 11), (10, 3), (17, 3), (17, 10), (9, 18), (2, 11)]],
    "store": [[(3, 8), (5, 3), (15, 3), (17, 8), (17, 16), (3, 16), (3, 8), (17, 8)],
              [(8, 8), (8, 16)], [(12, 10), (15, 10)]],
}


def icon(name, color, size=25):
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.scale(size / 20, size / 20)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin))
    for points in ICON_PATHS[name]:
        painter.drawPolyline(*(QPointF(x, y) for x, y in points))
    for rect in {
        "theme": [(6, 6, 8, 8)], "cart": [(7, 16, 1, 1), (14, 16, 1, 1)],
        "search": [(3, 3, 10, 10)], "more": [(4, 10, 1, 1), (9, 10, 1, 1), (14, 10, 1, 1)],
        "pin": [(8, 7, 4, 4)], "tag": [(13, 6, 1, 1)],
    }.get(name, ()):
        painter.drawEllipse(QRectF(*rect))
    painter.end()
    return QIcon(pixmap)


def label(text="", role="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if role:
        widget.setProperty("role", role)
    return widget


def button(text, handler, role=""):
    widget = QPushButton(text)
    if role:
        widget.setProperty("role", role)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(lambda: handler())
    return widget


class AddCircle(QPushButton):
    def __init__(self, handler, theme):
        super().__init__("+")
        self.theme = theme
        self.setFixedSize(27, 27)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: handler())
        theme.changed.connect(self.update)

    def paintEvent(self, event):
        colors = self.theme.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(colors.accent if self.hasFocus() or self.underMouse() else colors.border), 1))
        p.setBrush(QColor(colors.soft if self.isDown() else colors.card))
        p.drawEllipse(QRectF(1, 1, 25, 25))
        p.setPen(QPen(QColor(colors.accent), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(8.5, 13.5), QPointF(18.5, 13.5))
        p.drawLine(QPointF(13.5, 8.5), QPointF(13.5, 18.5))
        p.end()


def panel(role="panel", margins=16):
    frame = QFrame()
    frame.setProperty("role", role)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(margins, margins, margins, margins)
    layout.setSpacing(8)
    return frame, layout


def row():
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    return layout


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout() is not None:
            clear(item.layout())


def empty(title, description):
    frame, layout = panel("empty", 24)
    layout.addWidget(label(title, "title", True))
    layout.addWidget(label(description, "muted", True))
    return frame


class ScrollPage(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 0, 2, 12)
        self.body.setSpacing(16)
        self.setWidget(self.content)


def set_vertical(layout, narrow):
    layout.setDirection(QBoxLayout.Direction.TopToBottom if narrow
                        else QBoxLayout.Direction.LeftToRight)

