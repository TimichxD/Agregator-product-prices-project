"""Палитры, пользовательский режим и оформление приложения."""

from dataclasses import dataclass
from pathlib import Path
from string import Template

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPalette

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Palette:
    bg: str
    card: str
    sidebar: str
    text: str
    muted: str
    accent: str
    active: str
    gold: str
    soft: str
    border: str
    success: str
    danger: str
    hover: str
    on_accent: str


LIGHT = Palette(
    "#F8F5EA", "#FFFCF4", "#123D32", "#17382E", "#536858", "#1D6049",
    "#1D6049", "#C6A354", "#F3E8CA", "#E5DFCF", "#277D56", "#B84E52",
    "#F1ECDD", "#FFFFFF",
)
DARK = Palette(
    "#14101F", "#211A30", "#1B1429", "#F4EEFC", "#B3A6C7", "#A78BDA",
    "#7552AE", "#D6B9F4", "#38264B", "#382B4D", "#77C5A2", "#ED8B9A",
    "#2C2340", "#FFFFFF",
)

LIGHT_DETAILS = {
    "warm_card": "#F5EFE3", "offer_bg": "#B7443D", "offer_text": "#FFFFFF",
    "nav_card": "#F8F1E3", "nav_border": "#E8DDC7", "nav_active_top": "#173D28",
    "nav_active_bottom": "#0F502D", "nav_active_border": "#3C8056",
    "hero_cta_left": "#DCBA68", "hero_cta_right": "#FCE8B2", "hero_cta_text": "#211909",
    "map_chip": "#F1E2BD",
}
DARK_DETAILS = {
    "warm_card": "#261A34", "offer_bg": "#673D7D", "offer_text": "#F8EAFE",
    "nav_card": "#271B34", "nav_border": "#503461", "nav_active_top": "#42265B",
    "nav_active_bottom": "#763CB0", "nav_active_border": "#BC7CE9",
    "hero_cta_left": "#713F9E", "hero_cta_right": "#925CC7", "hero_cta_text": "#FFFFFF",
    "map_chip": "#D6A9F4",
}


class ThemeManager(QObject):
    changed = pyqtSignal()
    MODES = {"system": "Системная", "light": "Emerald & Gold", "dark": "Royal Amethyst"}

    def __init__(self, app, settings):
        super().__init__(app)
        self.app = app
        self.settings = settings
        self.mode = settings.value("appearance", "system", type=str)
        if self.mode not in self.MODES:
            self.mode = "system"
        self.template = Template("\n".join(
            (ROOT / "styles" / name).read_text(encoding="utf-8")
            for name in ("app.qss", "reference.qss")
        ))
        hints = app.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(self._system_changed)
        self.apply()

    def _system_changed(self, *_):
        if self.mode == "system":
            self.apply()

    def set_mode(self, mode):
        if mode in self.MODES and mode != self.mode:
            self.mode = mode
            self.settings.setValue("appearance", mode)
            self.settings.sync()
            self.apply()

    def toggle(self):
        self.set_mode("light" if self.dark else "dark")

    def apply(self):
        color_scheme = getattr(self.app.styleHints(), "colorScheme", None)
        system_dark = bool(color_scheme and color_scheme() == Qt.ColorScheme.Dark)
        self.dark = self.mode == "dark" or (self.mode == "system" and system_dark)
        self.colors = DARK if self.dark else LIGHT
        c = self.colors
        p = QPalette()
        for role, color in {
            "Window": c.bg, "Base": c.card, "AlternateBase": c.hover,
            "WindowText": c.text, "Text": c.text, "Button": c.card,
            "ButtonText": c.text, "Highlight": c.active, "HighlightedText": c.on_accent,
            "ToolTipBase": c.card, "ToolTipText": c.text, "Link": c.accent,
            "PlaceholderText": c.muted, "Light": c.border, "Mid": c.border,
        }.items():
            p.setColor(getattr(QPalette.ColorRole, role), QColor(color))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
            p.setColor(QPalette.ColorGroup.Disabled, role, QColor(c.muted))
        self.app.setPalette(p)
        self.app.setStyleSheet(self.template.substitute(
            check_icon=(ROOT / "icons" / "check.png").as_posix(), **vars(c),
            **(DARK_DETAILS if self.dark else LIGHT_DETAILS),
        ))
        self.changed.emit()

