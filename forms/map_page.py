"""Карта Уфы с фильтрами, адресами, кластерами и маршрутом в Яндекс Картах."""

import csv
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import (
    QObject, QRunnable, QRectF, QSignalBlocker, QSize, Qt, QThreadPool, QTimer, QUrl, pyqtSignal, pyqtSlot,
)
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPainterPath, QPixmap, QRegion
from PyQt6.QtWidgets import (
    QCheckBox, QFileDialog, QGridLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from config import YANDEX_MAPS_API_KEY
from forms.ui import ScrollPage, button, clear, icon, label, panel, row
from repositories.open_stores import combine_stores, fetch_stores, retain_building_addresses
from repositories.stores import CHAINS, import_stores, read_stores, write_stores

try:
    from PyQt6.QtWebChannel import QWebChannel
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STORES = ROOT / "data" / "stores.csv"
OSM_STORES = ROOT / "data" / "stores-osm.csv"


class MapBridge(QObject):
    ready = pyqtSignal()
    failed = pyqtSignal()
    selected = pyqtSignal(str)

    @pyqtSlot()
    def loaded(self):
        self.ready.emit()

    @pyqtSlot()
    def error(self):
        self.failed.emit()

    @pyqtSlot(str)
    def choose(self, store_id):
        self.selected.emit(store_id)


class MapBrowserPage(QWebEnginePage if QWebEngineView else QObject):
    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        if is_main_frame and navigation_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            if url.scheme() == "https":
                QDesktopServices.openUrl(url)
            return False
        return super().acceptNavigationRequest(url, navigation_type, is_main_frame)

    def createWindow(self, _):
        # Все внешние ссылки остаются в обычном браузере.
        return self


class RoundedMapView(QWebEngineView if QWebEngineView else QWidget):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 16, 16)
        self.setMask(QRegion(clip.toFillPolygon().toPolygon()))


class StoreUpdateSignals(QObject):
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)


class StoreUpdate(QRunnable):
    def __init__(self, target, previous):
        super().__init__()
        self.target = target
        self.previous = previous
        self.signals = StoreUpdateSignals()

    def run(self):
        try:
            stores = retain_building_addresses(fetch_stores(), self.previous)
            write_stores(self.target, stores)
        except (OSError, ValueError) as error:
            self.signals.failed.emit(str(error))
        else:
            self.signals.completed.emit(stores)


@lru_cache(maxsize=32)
def chain_icon(chain, size):
    letters, background, foreground = CHAINS[chain]
    pmap = QPixmap(size * 2, size * 2)
    pmap.setDevicePixelRatio(2)
    pmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(background))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.setPen(QColor(foreground))
    p.setFont(QFont("Segoe UI", round(size * .38), QFont.Weight.Bold))
    p.drawText(1, 1, size - 2, size - 2, Qt.AlignmentFlag.AlignCenter, letters)
    p.end()
    return QIcon(pmap)


def store_count(number):
    ending = "магазинов"
    if number % 100 not in range(11, 15):
        if number % 10 == 1:
            ending = "магазин"
        elif number % 10 in (2, 3, 4):
            ending = "магазина"
    return f"{number} {ending}"


class MapPage(QWidget):
    stores_changed = pyqtSignal()
    CITY_URL = "https://yandex.ru/maps/172/ufa/"

    def __init__(self, theme, user_path):
        super().__init__()
        self.theme = theme
        self.user_path = user_path
        self.osm_path = user_path.with_name(OSM_STORES.name)
        key = YANDEX_MAPS_API_KEY.strip()
        self.key = key if re.fullmatch(r"[A-Za-z0-9_-]{16,100}", key) else ""
        self.use_yandex = bool(self.key)
        self.loaded = False
        self.web = None
        self.store = None
        self.filtered = []
        self.compact = False
        self.updating = False
        self.selected_chains = set(CHAINS)
        self.curated, curated_error = self.read_first(user_path, DEFAULT_STORES)
        self.open_data, open_error = self.read_first(self.osm_path, OSM_STORES)
        self.stores = combine_stores(self.curated, self.open_data)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)
        frame, body = panel("mapFrame", 12)
        body.setSpacing(11)
        outer.addWidget(frame, 1)
        header = row()
        self.map_icon = label()
        self.map_icon.setFixedSize(39, 44)
        header.addWidget(self.map_icon)
        headings = QVBoxLayout()
        headings.setSpacing(0)
        headings.addWidget(label("Карта магазинов", "mapHeading"))
        headings.addWidget(label("Магазины Уфы на одной карте", "mapCaption"))
        header.addLayout(headings, 1)
        self.search = QLineEdit()
        self.search.setProperty("role", "mapSearch")
        self.search.setPlaceholderText("Поиск по адресу…")
        self.search.setAccessibleName("Поиск по адресу")
        self.search.setClearButtonEnabled(True)
        self.search_icon = self.search.addAction(QIcon(), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMinimumWidth(245)
        self.search.setMaximumWidth(480)
        header.addWidget(self.search, 1)
        body.addLayout(header)

        filters = QGridLayout()
        filters.setHorizontalSpacing(7)
        filters.setVerticalSpacing(7)
        self.all_chains = button("Все", self.reset_chains, "filterAll")
        self.all_chains.setCheckable(True)
        filters.addWidget(self.all_chains, 0, 0)
        self.chain_buttons = {}
        for i, chain in enumerate(CHAINS):
            control = QCheckBox(chain)
            control.setProperty("role", "chainFilter")
            control.setCursor(Qt.CursorShape.PointingHandCursor)
            control.clicked.connect(lambda checked=False, name=chain: self.toggle_chain(name))
            control.setIcon(chain_icon(chain, 23))
            control.setIconSize(QSize(23, 23))
            filters.addWidget(control, 0 if i < 4 else 1, i + 1 if i < 4 else i - 4)
            self.chain_buttons[chain] = control
        body.addLayout(filters)

        split = row()
        self.map_stack = QStackedWidget()
        placeholder, placeholder_layout = panel("mapSidebar", 24)
        placeholder_layout.addStretch()
        self.placeholder_title = label("Карта Уфы", "title", True)
        placeholder_layout.addWidget(self.placeholder_title)
        self.placeholder_text = label("Загрузка карты…", "muted", True)
        placeholder_layout.addWidget(self.placeholder_text)
        self.load_button = button("Загрузить карту", self.ensure_loaded, "primary")
        placeholder_layout.addWidget(self.load_button)
        placeholder_layout.addWidget(button("Открыть в Яндекс Картах", lambda: self.open_url(self.CITY_URL)))
        placeholder_layout.addStretch()
        self.map_stack.addWidget(placeholder)

        self.results = QListWidget()
        self.results.setAccessibleName("Адреса магазинов")
        self.map_stack.addWidget(self.results)
        split.addWidget(self.map_stack, 7)
        self.networks, results_layout = panel("mapSidebar", 9)
        self.networks.setMinimumWidth(184)
        self.networks.setMaximumWidth(270)
        self.count = label(role="strong", wrap=True)
        results_layout.addWidget(self.count)
        self.network_scroll = ScrollPage()
        self.network_scroll.body.setSpacing(3)
        self.network_scroll.body.setContentsMargins(0, 0, 0, 0)
        results_layout.addWidget(self.network_scroll, 1)
        split.addWidget(self.networks, 3)
        body.addLayout(split, 1)

        footer, footer_layout = panel("mapDrawer", 8)
        actions = row()
        self.drawer_icon = label()
        self.drawer_icon.setFixedSize(28, 28)
        actions.addWidget(self.drawer_icon)
        self.detail = label("Магазины Уфы", "strong", True)
        actions.addWidget(self.detail, 1)
        self.route = button("Маршрут", lambda: self.open_url(self.store.route_url), "primary")
        self.open_point = button("Открыть точку", lambda: self.open_url(self.store.yandex_url))
        self.source = button("Источник", lambda: self.open_url(self.store.source_url), "linkAction")
        self.toggle = button("Показать списком  →", self.toggle_list, "linkAction")
        self.toggle.setCheckable(True)
        self.menu_button = button("⋯", self.open_menu, "linkAction")
        self.menu_button.setAccessibleName("Данные карты и импорт")
        for widget in (self.route, self.open_point, self.source, self.toggle, self.menu_button):
            actions.addWidget(widget)
        footer_layout.addLayout(actions)
        self.status = label(curated_error or open_error, "muted", True)
        self.status.setVisible(bool(self.status.text()))
        footer_layout.addWidget(self.status)
        outer.addWidget(footer)

        self.refresh_timer = QTimer(self, singleShot=True, interval=125)
        self.refresh_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.refresh_timer.start())
        self.results.currentItemChanged.connect(self.select_item)
        self.theme.changed.connect(self.apply_theme)
        self.timeout = QTimer(self, singleShot=True, interval=12000)
        self.timeout.timeout.connect(lambda: self.map_failed("Карта не ответила вовремя."))
        if QWebEngineView is None:
            self.map_failed("Для встроенной карты требуется PyQt6-WebEngine.")
            self.load_button.hide()
        self.apply_theme()
        self.refresh()

    @staticmethod
    def read_first(*paths):
        error_text = ""
        for path in paths:
            if path.is_file():
                try:
                    return read_stores(path), error_text
                except (OSError, csv.Error, ValueError):
                    error_text = "Некорректный файл адресов. Проверьте структуру CSV."
        return [], error_text

    def set_compact(self, compact):
        self.compact = compact
        self.networks.setVisible(not compact)

    def showEvent(self, event):
        super().showEvent(event)
        if self.web is None and QWebEngineView is not None:
            QTimer.singleShot(35, self.ensure_loaded)

    def reset_chains(self):
        self.selected_chains = set(CHAINS)
        self.refresh()

    def toggle_chain(self, chain):
        if chain in self.selected_chains:
            self.selected_chains.remove(chain)
        else:
            self.selected_chains.add(chain)
        self.refresh()

    def show_chain(self, chain):
        self.selected_chains = {chain}
        self.refresh()

    def refresh(self):
        self.refresh_timer.stop()
        query = self.search.text().strip().casefold().replace("ё", "е")
        matches = [store for store in self.stores
                   if query in store.address.casefold().replace("ё", "е")]
        self.filtered = [store for store in matches if store.chain in self.selected_chains]
        if self.store and self.store.id not in {store.id for store in self.filtered}:
            self.store = None
        self.all_chains.setChecked(self.selected_chains == set(CHAINS))
        for chain, control in self.chain_buttons.items():
            control.setChecked(chain in self.selected_chains)
        self.count.setText(f"Найдено: {store_count(len(self.filtered))}")
        by_chain = Counter(s.chain for s in matches)
        clear(self.network_scroll.body)
        for chain in CHAINS:
            control = button(f"{chain}\n{store_count(by_chain[chain])}  ›",
                             lambda name=chain: self.show_chain(name), "networkRow")
            control.setCheckable(True)
            control.setChecked(self.selected_chains == {chain})
            control.setIcon(chain_icon(chain, 33))
            control.setIconSize(QSize(33, 33))
            self.network_scroll.body.addWidget(control)
        self.network_scroll.body.addStretch()

        with QSignalBlocker(self.results):
            self.results.clear()
            current_row = -1
            for row_index, store in enumerate(self.filtered):
                item = QListWidgetItem(chain_icon(store.chain, 25), f"{store.chain}\n{store.address}")
                item.setData(Qt.ItemDataRole.UserRole, store.id)
                self.results.addItem(item)
                if self.store and store.id == self.store.id:
                    current_row = row_index
            self.results.setCurrentRow(current_row)
        self.select_item(self.results.currentItem(), recenter=False)
        self.update_markers()

    def reset(self):
        self.search.clear()
        self.store = None
        self.reset_chains()

    def select_item(self, item, _previous=None, recenter=True):
        pid = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.store = next((store for store in self.filtered if store.id == pid), None)
        for widget in (self.route, self.open_point, self.source):
            widget.setVisible(self.store is not None)
        self.detail.setText(f"{self.store.chain} · {self.store.address}" if self.store else "Магазины Уфы")
        if self.store:
            self.source.setToolTip(f"Источник · дата справочника {self.store.checked_on:%d.%m.%Y}")
        if self.loaded and recenter and self.store:
            self.web.page().runJavaScript("selectStore(" + json.dumps(pid) + ")")

    def marker_selected(self, pid):
        for index, store in enumerate(self.filtered):
            if store.id == pid:
                self.results.setCurrentRow(index)
                self.results.scrollToItem(self.results.item(index))
                return

    def toggle_list(self):
        showing = self.toggle.isChecked()
        self.toggle.setText("Показать карту  →" if showing else "Показать списком  →")
        self.show_current_view()
        if not showing and self.loaded:
            self.web.page().runJavaScript("resizeMap()")

    def show_current_view(self):
        current = self.results if self.toggle.isChecked() else self.web if self.loaded else None
        if current is not None:
            self.map_stack.setCurrentWidget(current)
        else:
            self.map_stack.setCurrentIndex(0)

    def open_url(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.warning(self, "Карта магазинов", "Не удалось открыть ссылку в браузере.")

    def open_menu(self):
        menu = QMenu(self)
        action = menu.addAction("Обновить справочник OpenStreetMap", self.start_update)
        action.setEnabled(not self.updating)
        menu.addAction("Импорт адресов CSV", self.choose_import)
        menu.addAction("Сбросить фильтры", self.reset)
        menu.addSeparator()
        menu.addAction("Обзор Уфы в Яндекс Картах", lambda: self.open_url(self.CITY_URL))
        if self.store and self.store.address_source_url:
            source_url = self.store.address_source_url
            menu.addAction("Источник адреса здания", lambda: self.open_url(source_url))
        menu.addAction("Об источнике OpenStreetMap", lambda: self.open_url(
            "https://www.openstreetmap.org/copyright"))
        menu.exec(self.menu_button.mapToGlobal(self.menu_button.rect().topLeft()))

    def choose_import(self):
        dialog = QFileDialog(self, "Импорт адресов Уфы", str(DEFAULT_STORES.parent), "CSV (*.csv)")
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        if dialog.exec():
            try:
                self.curated = import_stores(dialog.selectedFiles()[0], self.user_path)
            except (OSError, ValueError, csv.Error) as error:
                QMessageBox.warning(self, "Импорт адресов", str(error))
                return
            self.reload_stores()

    def start_update(self):
        if self.updating:
            return
        self.updating = True
        self.set_status("Обновляем адреса из OpenStreetMap…")
        task = StoreUpdate(self.osm_path, self.open_data)
        task.signals.completed.connect(self.update_completed)
        task.signals.failed.connect(self.update_failed)
        QThreadPool.globalInstance().start(task)

    def update_completed(self, stores):
        self.updating = False
        self.open_data = stores
        self.set_status(f"Справочник обновлён · {len(stores)} точек OpenStreetMap")
        self.reload_stores()

    def update_failed(self, reason):
        self.updating = False
        self.set_status(reason)

    def set_status(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def reload_stores(self):
        self.stores = combine_stores(self.curated, self.open_data)
        self.reset()
        self.stores_changed.emit()

    def ensure_loaded(self):
        if QWebEngineView is None or self.loaded or self.timeout.isActive():
            return
        if self.web is None:
            self.web = RoundedMapView(self)
            profile = QWebEngineProfile("VygodnoMap", self)
            profile.setCachePath(str(self.user_path.parent / "map_cache"))
            profile.setPersistentStoragePath(str(self.user_path.parent / "map_cache"))
            profile.setHttpUserAgent("Vygodno-Ufa-Desktop/2.0 " + profile.httpUserAgent())
            self.web.setPage(MapBrowserPage(profile, self.web))
            self.web.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            self.web.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
            self.web.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
            self.bridge = MapBridge(self)
            self.channel = QWebChannel(self.web.page())
            self.channel.registerObject("bridge", self.bridge)
            self.web.page().setWebChannel(self.channel)
            self.bridge.ready.connect(self.map_ready)
            self.bridge.failed.connect(lambda: self.map_failed("Картографический сервис недоступен."))
            self.bridge.selected.connect(self.marker_selected)
            self.web.loadFinished.connect(self.page_loaded)
            self.map_stack.addWidget(self.web)
        self.load_button.setEnabled(False)
        self.placeholder_text.setText("Загрузка карты Уфы…")
        self.apply_theme()
        self.timeout.start()
        try:
            content = self.map_html()
        except OSError:
            self.map_failed("Файлы встроенной карты недоступны.")
            return
        self.web.setHtml(content, QUrl("qrc:/"))

    def page_loaded(self, success):
        if not success:
            self.map_failed("Не удалось открыть встроенную карту.")

    def map_ready(self):
        if not self.timeout.isActive():
            return
        self.timeout.stop()
        self.loaded = True
        self.show_current_view()
        self.apply_theme()
        self.update_markers()

    def map_failed(self, text):
        self.timeout.stop()
        self.loaded = False
        if self.use_yandex and self.web is not None:
            self.use_yandex = False
            self.set_status("Яндекс Карты недоступны. Загружается подложка OpenStreetMap.")
            QTimer.singleShot(0, self.ensure_loaded)
            return
        self.show_current_view()
        self.load_button.setEnabled(True)
        self.placeholder_text.setText(text + " Адреса доступны в списке, маршруты открываются в браузере.")

    def update_markers(self):
        if self.loaded:
            points = [[s.id, [s.latitude, s.longitude], f"{s.chain} · {s.address}", *CHAINS[s.chain]]
                      for s in self.filtered]
            self.web.page().runJavaScript("replaceStores(" + json.dumps(points) + ")")

    def apply_theme(self):
        colors = self.theme.colors
        self.map_icon.setPixmap(icon("pin", colors.accent, 39).pixmap(39, 39))
        self.drawer_icon.setPixmap(icon("pin", colors.accent, 28).pixmap(28, 28))
        self.search_icon.setIcon(icon("search", colors.muted, 20))
        if self.web:
            self.web.page().setBackgroundColor(QColor(colors.card))

    def map_html(self):
        templates = ROOT / "assets" / "map"
        common = (templates / "webmap.css").read_text(encoding="utf-8")
        script = (templates / ("yandex.js" if self.use_yandex else "osm.js")).read_text(encoding="utf-8")
        if self.use_yandex:
            provider = json.dumps(f"https://api-maps.yandex.ru/2.1/?apikey={self.key}&lang=ru_RU")
            common_js = "const API_URL = " + provider + ";"
        else:
            common += (ROOT / "assets" / "leaflet" / "leaflet.css").read_text(encoding="utf-8")
            common_js = (ROOT / "assets" / "leaflet" / "leaflet.js").read_text(encoding="utf-8")
        return (
            '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<style>' + common + '</style><body><div id="map"></div>'
            '<script src="qrc:///qtwebchannel/qwebchannel.js"></script><script>'
            + common_js + '\n' + script + '\nnew QWebChannel(qt.webChannelTransport,start);</script></body></html>'
        )

