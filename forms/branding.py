"""Фирменная строка, переключатель режима и кнопки нижней панели."""

from pathlib import Path

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QSizePolicy, QToolButton, QVBoxLayout

from forms.ui import button, icon, label, row


BRANDING = Path(__file__).resolve().parents[1] / "assets" / "branding"


def brand_icon(theme):
    return QIcon(str(BRANDING / ("mark-dark.svg" if theme.dark else "mark-light.svg")))


class BrandHeader(QFrame):
    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.setFixedHeight(82)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 2, 12, 2)
        layout.setSpacing(10)
        self.mark = label()
        self.mark.setFixedSize(62, 62)
        layout.addWidget(self.mark)
        wordmark = QVBoxLayout()
        wordmark.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        wordmark.setSpacing(0)
        wordmark.addWidget(label("Выгодно", "brandWord"))
        wordmark.addWidget(label("Сравнение цен в Уфе", "brandCaption"))
        layout.addLayout(wordmark)
        layout.addStretch()
        self.actions = row()
        layout.addLayout(self.actions)
        switch = QFrame()
        switch.setProperty("role", "themeSwitch")
        switch.setFixedHeight(36)
        options = row()
        options.setSpacing(0)
        options.setContentsMargins(3, 3, 3, 3)
        switch.setLayout(options)
        self.day = button("", lambda: theme.set_mode("light"), "dayMode")
        self.night = button("", lambda: theme.set_mode("dark"), "nightMode")
        self.theme_buttons = QButtonGroup(self)
        for control, name in ((self.day, "Светлая тема"), (self.night, "Тёмная тема")):
            control.setCheckable(True)
            self.theme_buttons.addButton(control)
            control.setFixedSize(42, 28)
            control.setIconSize(QSize(18, 18))
            control.setAccessibleName(name)
            control.setToolTip(name)
            options.addWidget(control)
        self.actions.addWidget(switch)
        theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.mark.setPixmap(brand_icon(self.theme).pixmap(62, 62))
        self.day.setChecked(not self.theme.dark)
        self.night.setChecked(self.theme.dark)
        c = self.theme.colors
        self.day.setIcon(icon("theme", "#FFFFFF" if not self.theme.dark else c.muted))
        self.night.setIcon(icon("moon", "#FFFFFF" if self.theme.dark else c.text))
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.width() < 650:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() * .43, -7)
        p.setPen(Qt.PenStyle.NoPen)
        if self.theme.dark:
            for offset, alpha in ((0, 52), (22, 44), (47, 29)):
                wave = QPainterPath()
                wave.moveTo(-64, 77 + offset)
                wave.cubicTo(43, 85 + offset, 67, -11 + offset, 117, 7 + offset)
                wave.cubicTo(166, 26 + offset, 196, 18 + offset, 248, -21 + offset)
                gradient = QLinearGradient(-64, 0, 248, 0)
                gradient.setColorAt(0, QColor(153, 84, 218, 0))
                gradient.setColorAt(.64, QColor(172, 87, 238, alpha))
                gradient.setColorAt(1, QColor(172, 87, 238, 0))
                p.strokePath(wave, QPen(QBrush(gradient), 26, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        else:
            for x, y, angle, tint in (
                (37, 7, -34, "#618055"), (73, 12, -43, "#4B6740"), (109, 1, -48, "#354F35"),
                (145, -5, -33, "#728860"), (181, -12, -38, "#586D45"),
            ):
                p.save()
                p.translate(x, y)
                p.rotate(angle)
                leaf = QPainterPath()
                leaf.moveTo(-58, 0)
                leaf.cubicTo(-39, -15, -8, -11, 8, 0)
                leaf.cubicTo(-8, 8, -33, 14, -58, 0)
                leaf.closeSubpath()
                color = QColor(tint)
                color.setAlpha(146)
                p.fillPath(leaf, color)
                p.restore()
        p.end()


class NavTab(QToolButton):
    def __init__(self, title, action, theme):
        super().__init__()
        self.title = title
        self.theme = theme
        self.badge = 0
        self.setText(title)
        self.setAccessibleName(title)
        self.setProperty("role", "tab")
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIconSize(QSize(25, 25))
        self.setCheckable(True)
        self.setMinimumHeight(62)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: action())

    def set_badge(self, count):
        self.badge = count
        self.setAccessibleName(f"{self.title} · товаров: {count}" if count else self.title)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        c = self.theme.colors
        if self.isChecked():
            fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            fill.setColorAt(0, QColor("#3A2451" if self.theme.dark else "#173A26"))
            fill.setColorAt(1, QColor("#7944B1" if self.theme.dark else "#10522F"))
            p.setBrush(QBrush(fill))
            p.setPen(QPen(QColor("#C27FF1" if self.theme.dark else "#386A46"), 1))
            p.drawRoundedRect(rect, 28, 28)
        elif self.underMouse() or self.hasFocus():
            p.setBrush(QColor(c.hover))
            p.setPen(QPen(QColor(c.accent if self.hasFocus() else c.border), 1))
            p.drawRoundedRect(rect, 28, 28)
        self.icon().paint(p, round((self.width() - 25) / 2), 7, 25, 25)
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        p.setPen(QColor("#FFF9F3" if self.isChecked() else c.text))
        p.drawText(QRectF(0, 36, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.title)
        if not self.badge:
            p.end()
            return
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        text = str(self.badge) if self.badge <= 99 else "99+"
        width = 23 if len(text) < 3 else 31
        rect = QRectF(self.width() / 2 + 10, 3, width, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#9650D4" if self.theme.dark else "#AF7C2D"))
        p.drawRoundedRect(rect, 11, 11)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        p.end()

