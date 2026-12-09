"""Каталог с карточками, компактным списком и фильтрами предложений."""

from PyQt6.QtCore import QSignalBlocker, QTimer
from PyQt6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QLineEdit, QVBoxLayout, QWidget

from forms.photos import ProductPhoto
from forms.ui import ScrollPage, button, clear, empty, label, panel, row
from services.pricing import best_offer, cents, money


class CatalogPage(ScrollPage):
    PAGE_SIZE = 24

    def __init__(self, app_window):
        super().__init__()
        self.window = app_window
        self.page = 0
        self.columns = 3
        self.dirty = True
        self.timer = QTimer(self, singleShot=True, interval=120)
        self.timer.timeout.connect(self.refresh)
        filters, filters_layout = panel()
        self.search = QLineEdit()
        self.search.setAccessibleName("Поиск товаров")
        self.search.setPlaceholderText("Название, бренд или фасовка")
        self.search.setClearButtonEnabled(True)
        actions = row()
        actions.addWidget(self.search, 1)
        self.import_button = button("Импорт CSV", self.window.import_catalog)
        actions.addWidget(self.import_button)
        filters_layout.addLayout(actions)

        self.category = QComboBox()
        self.store = QComboBox()
        self.sort = QComboBox()
        self.sort.addItems(["По названию", "Сначала дешевле", "Сначала дороже"])
        for combo, accessible in ((self.category, "Категория"), (self.store, "Магазин"),
                                  (self.sort, "Сортировка")):
            combo.setAccessibleName(accessible)
            combo.setMinimumContentsLength(10)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.currentIndexChanged.connect(self.reset_page)
        criteria = row()
        for combo in (self.category, self.store, self.sort):
            criteria.addWidget(combo, 1)
        filters_layout.addLayout(criteria)
        self.known = QCheckBox("Только с ценой")
        self.known.toggled.connect(self.reset_page)
        filters_layout.addWidget(self.known)
        self.body.addWidget(filters)

        view = row()
        self.count = label(role="muted")
        view.addWidget(self.count, 1)
        self.grid_button = button("Сетка", lambda: self.set_view(True))
        self.list_button = button("Список", lambda: self.set_view(False))
        for widget in (self.grid_button, self.list_button):
            widget.setCheckable(True)
            view.addWidget(widget)
        self.body.addLayout(view)

        grid_host = QWidget()
        self.grid = QGridLayout(grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        self.body.addWidget(grid_host)
        self.empty_host = QWidget()
        self.empty_layout = QVBoxLayout(self.empty_host)
        self.empty_layout.setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(self.empty_host)
        self.paging = QWidget()
        pager = row()
        self.paging.setLayout(pager)
        self.previous = button("Назад", lambda: self.turn_page(-1))
        self.next = button("Далее", lambda: self.turn_page(1))
        self.page_label = label(role="muted")
        pager.addStretch()
        pager.addWidget(self.previous)
        pager.addWidget(self.page_label)
        pager.addWidget(self.next)
        pager.addStretch()
        self.body.addWidget(self.paging)
        self.body.addStretch()
        self.search.textChanged.connect(self.reset_page)
        self.as_grid = self.window.settings.value("catalog_grid", True, type=bool)
        self.set_view(self.as_grid, persist=False)
        self.reload_filters()

    def reload_filters(self):
        for combo, first, values in (
            (self.category, "Все категории", self.window.repository.get_categories()),
            (self.store, "Все магазины", self.window.repository.get_stores()),
        ):
            with QSignalBlocker(combo):
                previous = combo.currentData()
                combo.clear()
                combo.addItem(first)
                for value in values:
                    combo.addItem(value, value)
                combo.setCurrentIndex(max(0, combo.findData(previous)))
        self.page = 0
        self.dirty = True
        self.refresh_if_needed()

    def set_view(self, as_grid, persist=True):
        self.as_grid = as_grid
        self.grid_button.setChecked(as_grid)
        self.list_button.setChecked(not as_grid)
        if persist:
            self.window.settings.setValue("catalog_grid", as_grid)
            self.refresh()

    def set_width(self, width):
        columns = max(1, min(4, (width - 12) // 242))
        if columns != self.columns:
            self.columns = columns
            if self.as_grid:
                self.dirty = True
                if self.window.current == "catalog":
                    self.timer.start()

    def refresh_if_needed(self):
        if self.dirty and self.window.current == "catalog":
            self.refresh()

    def reset_page(self, *_):
        self.page = 0
        self.timer.start()

    def turn_page(self, step):
        self.page += step
        self.refresh()
        self.verticalScrollBar().setValue(0)

    def refresh(self):
        self.timer.stop()
        self.dirty = False
        term = self.search.text().strip().casefold()
        category, store = self.category.currentData(), self.store.currentData()
        products = []
        for product in self.window.products_by_id.values():
            if category and product.category != category:
                continue
            if term not in f"{product.name} {product.brand} {product.unit}".casefold():
                continue
            offer = best_offer(product, store)
            if (store or self.known.isChecked()) and offer is None:
                continue
            products.append((product, offer))
        sort = self.sort.currentIndex()
        if sort:
            products.sort(key=lambda item: (
                item[1] is None, (item[1].unit_price if sort == 1 else -item[1].unit_price)
                if item[1] else 0, item[0].name.casefold(),
            ))
        else:
            products.sort(key=lambda item: item[0].name.casefold())
        clear(self.grid)
        clear(self.empty_layout)
        columns = self.columns if self.as_grid else 1
        for column in range(4):
            self.grid.setColumnStretch(column, int(column < columns))
        count = len(products)
        self.count.setText(f"Найдено товаров · {count}")
        page_count = max(1, (count + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = min(self.page, page_count - 1)
        self.paging.setVisible(page_count > 1)
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < page_count)
        self.page_label.setText(f"{self.page + 1} / {page_count}")
        self.empty_host.setVisible(count == 0)
        if not count:
            if self.window.products_by_id:
                self.empty_layout.addWidget(empty("Ничего не найдено", "Измените запрос или фильтры."))
            else:
                self.empty_layout.addWidget(empty("Каталог пуст", "Импортируйте товары и цены из CSV."))
        start = self.page * self.PAGE_SIZE
        for index, (product, offer) in enumerate(products[start:start + self.PAGE_SIZE]):
            self.grid.addWidget(self.card(product, offer), index // columns, index % columns)

    def card(self, product, offer):
        frame, layout = panel("product", 12)
        photo = ProductPhoto(product, self.window.photos, self.window.theme,
                              None if self.as_grid else 68, 104 if self.as_grid else 56)
        name = label(product.name, "strong", True)
        name.setToolTip(product.name)
        detail = label(" · ".join(filter(None, (product.brand, product.unit))), "muted", True)
        price = label(money(cents(offer, 1)) if offer else "Цена не указана",
                      "price" if offer else "muted")
        meta = label(f"{offer.store} · предложений: {len(product.offers)}" if offer
                     else f"{product.category} · предложений: 0", "muted", True)
        action = button("В корзину", lambda: self.window.add_to_cart(product.product_id), "primary")
        action.setAccessibleName(f"В корзину: {product.name}")
        if self.as_grid:
            layout.addWidget(photo)
            name.setMinimumHeight(44)
            layout.addWidget(name)
            layout.addWidget(detail)
            layout.addStretch()
            layout.addWidget(price)
            layout.addWidget(meta)
            layout.addWidget(action)
        else:
            line = row()
            line.addWidget(photo)
            identity, identity_layout = panel("", 0)
            for widget in (name, detail):
                identity_layout.addWidget(widget)
            line.addWidget(identity, 3)
            pricing, pricing_layout = panel("", 0)
            for widget in (price, meta):
                pricing_layout.addWidget(widget)
            line.addWidget(pricing, 2)
            line.addWidget(action)
            layout.addLayout(line)
        return frame

