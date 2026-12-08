"""Единое окно приложения и координация пользовательских сценариев."""

import csv
import sqlite3
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve, QObject, QPoint, QPropertyAnimation, QRunnable, QSettings, QStandardPaths,
    Qt, QThreadPool, QTimer, pyqtSignal,
)
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFrame, QGraphicsOpacityEffect,
    QMainWindow, QMenu, QMessageBox, QStackedWidget, QVBoxLayout, QWidget,
)

from forms.add_product_dialog import AddProductDialog
from forms.basket_pages import BudgetPage, CartPage, ComparePage, ShoppingPage
from forms.branding import BrandHeader, NavTab, brand_icon
from forms.catalog_page import CatalogPage
from forms.home_page import HomePage
from forms.map_page import MapPage
from forms.photos import PhotoLoader
from forms.theme import ThemeManager
from forms.ui import button, icon, label, row
from repositories.cart_csv import read_cart, write_cart
from repositories.catalog_repository import CatalogRepository
from repositories.user_data import UserData
from services.pricing import compare_quotes

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "home": ("Главная", "Покупки и цены в Уфе", "home"),
    "catalog": ("Каталог", "Найдите товар и сравните доступные предложения.", "catalog"),
    "cart": ("Корзина", "Проверьте количество и оцените стоимость покупки.", "cart"),
    "shopping": ("Список покупок", "Отмечайте купленное и следите за остатком.", "list"),
    "compare": ("Сравнение цен", "Полные и частичные расчёты по торговым сетям.", "compare"),
    "budget": ("Подбор корзины", "Выберите вариант по бюджету и доступным предложениям.", "money"),
    "map": ("Магазины Уфы", "Выберите проверенный адрес и откройте маршрут.", "map"),
}


class CatalogImportSignals(QObject):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)


class CatalogImportTask(QRunnable):
    def __init__(self, source, target):
        super().__init__()
        self.source = source
        self.target = target
        self.signals = CatalogImportSignals()

    def run(self):
        try:
            repository = CatalogRepository(self.target)
            repository.import_file(self.source)
        except (OSError, ValueError, csv.Error) as error:
            self.signals.failed.emit(str(error))
        else:
            self.signals.done.emit(repository)


class MainWindow(QMainWindow):
    def __init__(self, theme=None, settings=None, repository=None, user_data=None):
        super().__init__()
        self.settings = settings if settings is not None else QSettings()
        self.theme = theme if theme is not None else ThemeManager(QApplication.instance(), self.settings)
        self.repository = repository if repository is not None else CatalogRepository()
        data_root = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        self.user_data = user_data if user_data is not None else UserData(data_root / "purchases.sqlite3")
        self.products_by_id = {product.product_id: product for product in self.repository.get_products()}
        self.basket = self.user_data.load_cart()
        self.shopping_items = self.user_data.shopping_items()
        self.photos = PhotoLoader(self)
        self.current = ""
        self.setWindowTitle("Выгодно — покупки в Уфе")
        self.setMinimumSize(770, 570)
        self.resize(1280, 800)
        self.create_shell()

        self.map_page = MapPage(self.theme, self.user_data.path.parent / "stores.csv")
        self.pages = {
            "home": HomePage(self),
            "catalog": CatalogPage(self),
            "cart": CartPage(self),
            "shopping": ShoppingPage(self),
            "compare": ComparePage(self),
            "budget": BudgetPage(self),
            "map": self.map_page,
        }
        self.map_page.stores_changed.connect(self.refresh_current)
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.theme.changed.connect(self.update_icons)
        self.show_page("home", animate=False)
        if self.repository.last_error:
            self.notify("Проверьте каталог: " + self.repository.last_error)

    def create_shell(self):
        shell = QWidget(objectName="shell")
        self.setCentralWidget(shell)
        outer = QVBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        inside = QWidget()
        self.inside = QVBoxLayout(inside)
        self.inside.setContentsMargins(20, 0, 20, 4)
        self.inside.setSpacing(12)
        outer.addWidget(inside, 1)
        self.brand_header = BrandHeader(self.theme)
        self.inside.addWidget(self.brand_header)
        self.section_heading = QWidget()
        self.title = label(role="heading")
        self.subtitle = label(role="muted", wrap=True)
        titles = QVBoxLayout(self.section_heading)
        titles.setContentsMargins(8, 0, 8, 0)
        titles.setSpacing(2)
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        self.global_search = button("", self.focus_catalog, "headerAction")
        self.global_search.setAccessibleName("Найти товар")
        self.global_search.setFixedSize(38, 36)
        self.global_search.setToolTip("Поиск товаров · Ctrl+F")
        self.brand_header.actions.insertWidget(0, self.global_search)
        self.inside.addWidget(self.section_heading)
        search_shortcut = QAction(self)
        search_shortcut.setShortcut(QKeySequence("Ctrl+F"))
        search_shortcut.triggered.connect(self.focus_catalog)
        self.addAction(search_shortcut)

        self.stack = QStackedWidget()
        self.inside.addWidget(self.stack, 1)
        self.notice = label(role="toast", wrap=True)
        self.notice.hide()
        self.inside.addWidget(self.notice)
        self.notice_timer = QTimer(self, singleShot=True, interval=3800)
        self.notice_timer.timeout.connect(self.notice.hide)

        self.bottom = QFrame()
        self.bottom.setProperty("role", "tabBar")
        small = row()
        small.setContentsMargins(3, 3, 3, 3)
        small.setSpacing(2)
        self.bottom.setLayout(small)
        self.tabs = {}
        for key in ("home", "catalog", "cart", "map"):
            title = "Карта" if key == "map" else PAGES[key][0]
            widget = NavTab(title, lambda page=key: self.show_page(page), self.theme)
            self.tabs[key] = widget
            small.addWidget(widget, 1)
        self.more = NavTab("Ещё", self.open_more, self.theme)
        small.addWidget(self.more, 1)
        self.bottom_layout = row()
        self.bottom_layout.setContentsMargins(20, 4, 20, 9)
        self.bottom_layout.addWidget(self.bottom)
        outer.addLayout(self.bottom_layout)

    def update_icons(self):
        colors = self.theme.colors
        self.setWindowIcon(brand_icon(self.theme))
        active_icon = "#F7E4FF" if self.theme.dark else "#FFFCF4"
        for key, widget in self.tabs.items():
            active = key == self.current
            widget.setChecked(active)
            widget.setIcon(icon("pin" if key == "map" else PAGES[key][2],
                                active_icon if active else colors.text))
        more_active = self.current in ("compare", "shopping", "budget")
        self.more.setChecked(more_active)
        self.more.setIcon(icon("more", active_icon if more_active else colors.text))
        self.tabs["cart"].set_badge(sum(self.basket.values()))
        self.global_search.setIcon(icon("search", colors.text))

    def open_more(self):
        self.more.setChecked(self.current in ("compare", "shopping", "budget"))
        menu = QMenu(self)
        for key in ("compare", "shopping", "budget"):
            menu.addAction(PAGES[key][0], lambda checked=False, page=key: self.show_page(page))
        menu.addSeparator()
        menu.addAction("Настройки", self.open_settings)
        menu.ensurePolished()
        pos = self.more.mapToGlobal(QPoint(self.more.width() - menu.sizeHint().width(),
                                            -menu.sizeHint().height() - 4))
        menu.exec(pos)

    def open_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Настройки")
        dialog.setMinimumWidth(380)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addWidget(label("Внешний вид", "title"))
        modes = QComboBox()
        modes.setAccessibleName("Цветовая тема")
        for key, title in self.theme.MODES.items():
            modes.addItem(title, key)
        modes.setCurrentIndex(modes.findData(self.theme.mode))
        modes.currentIndexChanged.connect(lambda: self.theme.set_mode(modes.currentData()))
        layout.addWidget(modes)
        layout.addWidget(button("Готово", dialog.accept, "primary"))
        dialog.exec()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "pages"):
            self.adapt()

    def adapt(self):
        width = self.width()
        margin = 18 if width < 950 else 24
        self.inside.setContentsMargins(margin, 0, margin, 4)
        self.bottom_layout.setContentsMargins(margin, 4, margin, 9)
        content_width = width - margin * 2
        for page in (self.pages["home"], self.pages["catalog"], self.pages["cart"]):
            page.set_width(content_width)
        self.map_page.set_compact(content_width < 715)

    def show_page(self, key, animate=True):
        previous = self.current
        self.current = key
        self.title.setText(PAGES[key][0])
        self.subtitle.setText(PAGES[key][1])
        self.section_heading.setVisible(key not in {"home", "map"})
        self.global_search.setVisible(key != "catalog")
        self.stack.setCurrentWidget(self.pages[key])
        self.refresh_current()
        self.update_icons()
        self.adapt()
        if key == "catalog":
            self.pages["catalog"].refresh_if_needed()
        if animate and previous != key and key != "map":
            self.fade(self.pages[key])

    def fade(self, page):
        if getattr(self, "animation", None) is not None:
            self.animation.stop()
            self.animated_page.setGraphicsEffect(None)
            self.animation.deleteLater()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        self.animated_page = page
        self.animation = QPropertyAnimation(effect, b"opacity", self)
        self.animation.setDuration(130)
        self.animation.setStartValue(0.82)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.finished.connect(self.finish_fade)
        self.animation.start()

    def finish_fade(self):
        self.animated_page.setGraphicsEffect(None)
        self.animation.deleteLater()
        self.animation = None

    def refresh_current(self):
        if self.current in {"home", "cart", "shopping", "compare", "budget"}:
            self.pages[self.current].refresh()

    def focus_catalog(self):
        self.show_page("catalog")
        self.pages["catalog"].search.setFocus()
        self.pages["catalog"].search.selectAll()

    def notify(self, text):
        self.notice.setText(text)
        self.notice.show()
        self.notice_timer.start()

    def quotes(self):
        return compare_quotes(self.products_by_id, self.basket, self.repository.get_stores())

    def file_dialog(self, title, save_to=None):
        dialog = QFileDialog(self, title, str(ROOT / "data"), "CSV-файлы (*.csv)")
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        if save_to:
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("csv")
            dialog.selectFile(save_to)
        else:
            dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        return dialog.selectedFiles()[0] if dialog.exec() else None

    def import_catalog(self):
        path = self.file_dialog("Загрузить каталог")
        if not path:
            return
        task = CatalogImportTask(path, self.repository.data_path)
        task.signals.done.connect(self.catalog_loaded)
        task.signals.failed.connect(self.catalog_failed)
        self.pages["catalog"].import_button.setEnabled(False)
        self.notify("Импорт каталога…")
        QThreadPool.globalInstance().start(task)

    def catalog_failed(self, error):
        self.pages["catalog"].import_button.setEnabled(True)
        self.notice.hide()
        QMessageBox.critical(self, "Импорт каталога", error)

    def catalog_loaded(self, repository):
        self.repository = repository
        products = repository.get_products()
        self.products_by_id = {product.product_id: product for product in products}
        self.pages["catalog"].import_button.setEnabled(True)
        self.pages["catalog"].reload_filters()
        self.refresh_current()
        self.notify(f"Каталог загружен · {len(products)} товаров")

    def update_cart(self, action, *args):
        try:
            action(*args)
            self.basket = self.user_data.load_cart()
        except sqlite3.Error:
            QMessageBox.critical(self, "Корзина", "Не удалось сохранить изменения корзины.")
            return False
        self.refresh_current()
        self.tabs["cart"].set_badge(sum(self.basket.values()))
        return True

    def set_cart_quantity(self, product_id, quantity):
        return self.update_cart(self.user_data.set_cart_quantity, product_id, max(0, min(999, quantity)))

    def add_to_cart(self, product_id, quantity=1):
        if self.update_cart(self.user_data.add_cart, {product_id: quantity}):
            self.notify(f"В корзине · {self.products_by_id[product_id].name}")

    def choose_product(self):
        dialog = AddProductDialog(list(self.products_by_id.values()), self)
        if dialog.exec():
            return dialog.selected_product, dialog.quantity
        return None

    def choose_for_cart(self):
        chosen = self.choose_product()
        if chosen:
            self.add_to_cart(chosen[0].product_id, chosen[1])

    def import_cart(self):
        path = self.file_dialog("Импортировать корзину")
        if not path:
            return
        try:
            imported = read_cart(path, self.products_by_id)
        except (OSError, ValueError, csv.Error) as error:
            QMessageBox.critical(self, "Импорт корзины", str(error))
            return
        if self.update_cart(self.user_data.add_cart, imported):
            self.notify(f"Корзина загружена · {len(imported)} позиций")

    def export_cart(self):
        path = self.file_dialog("Сохранить корзину", "my_cart.csv")
        if not path:
            return
        try:
            write_cart(path, self.products_by_id, self.basket)
        except OSError as error:
            QMessageBox.critical(self, "Экспорт корзины", str(error))
            return
        self.notify("Корзина сохранена в CSV.")

    def update_shopping(self, action, *args):
        try:
            action(*args)
            self.shopping_items = self.user_data.shopping_items()
        except sqlite3.Error:
            QMessageBox.critical(self, "Список покупок", "Не удалось сохранить изменения списка.")
            self.refresh_current()
            return False
        self.refresh_current()
        return True

    def add_to_shopping(self):
        chosen = self.choose_product()
        if chosen:
            product, quantity = chosen
            self.update_shopping(self.user_data.add_shopping, self.products_by_id,
                                 {product.product_id: quantity})

    def copy_cart_to_shopping(self):
        current = {pid: count for pid, count in self.basket.items() if pid in self.products_by_id}
        if current and self.update_shopping(self.user_data.add_shopping, self.products_by_id, current):
            self.show_page("shopping")
            missed = len(self.basket) - len(current)
            self.notify(f"Перенесено · {len(current)} позиций"
                        + (f" · вне каталога: {missed}" if missed else ""))
        elif not current:
            self.notify("Для переноса нужны позиции из текущего каталога.")

    def reset_shopping(self):
        response = QMessageBox.question(
            self, "Снять отметки?", "Вернуть все купленные позиции в раздел «Купить»?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response == QMessageBox.StandardButton.Yes:
            self.update_shopping(self.user_data.clear_bought)

