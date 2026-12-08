"""Точка входа приложения «Выгодно»."""

import sqlite3
import sys

# Qt WebEngine должен быть импортирован до создания QApplication.
from forms.main_window import MainWindow
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QMessageBox

from forms.theme import ThemeManager


def main() -> int:
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName("Выгодно")
    app.setOrganizationName("Vygodno")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    settings = QSettings()
    theme = ThemeManager(app, settings)
    try:
        window = MainWindow(theme=theme, settings=settings)
    except (OSError, sqlite3.Error):
        QMessageBox.critical(None, "Выгодно", "Не удалось открыть локальное хранилище покупок.")
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

