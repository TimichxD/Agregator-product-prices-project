"""Корзина, сравнение, список покупок и визуализация результата подбора."""

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QProgressBar, QSpinBox, QVBoxLayout,
    QWidget,
)

from forms.photos import ProductPhoto
from forms.ui import ScrollPage, button, clear, empty, label, panel, row
from services.basket_optimizer import BasketOptimizer, format_money
from services.pricing import best_offer, cents, money, quote, savings


def quantity_control(quantity, change):
    layout = row()
    minus = button("−", lambda: change(quantity - 1))
    plus = button("+", lambda: change(quantity + 1))
    minus.setAccessibleName("Уменьшить количество")
    plus.setAccessibleName("Увеличить количество")
    minus.setEnabled(quantity > 1)
    plus.setEnabled(quantity < 999)
    layout.addWidget(minus)
    count = label(str(quantity), "strong")
    count.setMinimumWidth(28)
    count.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(count)
    layout.addWidget(plus)
    return layout


def show_quote(layout, title, result, size):
    layout.addWidget(label(title, "title", True))
    layout.addWidget(label(result.display_total, "metric", True))
    if result.missing:
        layout.addWidget(label(f"Неполный расчёт · цены для {result.found} из {size} позиций",
                               "muted", True))


def product_line(app_window, product, name, unit, quantity, change, remove, bought=None):
    frame, layout = panel("line", 12)
    line = row()
    if product:
        line.addWidget(ProductPhoto(product, app_window.photos, app_window.theme, 52, 48))
    identity, info = panel("", 0)
    title = label(name, "muted" if bought else "strong", True)
    if bought:
        font = title.font()
        font.setStrikeOut(True)
        title.setFont(font)
    info.addWidget(title)
    offer = best_offer(product) if product else None
    pricing = (f"{money(cents(offer, 1))} · {offer.store}" if offer else "Цена не указана")
    info.addWidget(label(f"{unit}  ·  {pricing}", "muted", True))
    line.addWidget(identity, 1)
    line.addLayout(quantity_control(quantity, change))
    line.addWidget(label(money(cents(offer, quantity)) if offer else "—", "price"))
    delete = button("Удалить", remove)
    delete.setAccessibleName(f"Удалить: {name}")
    line.addWidget(delete)
    layout.addLayout(line)
    return frame, line


class CartPage(QWidget):
    def __init__(self, app_window):
        super().__init__()
        self.window = app_window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        tools = row()
        tools.addWidget(button("Импорт CSV", self.window.import_cart))
        self.export = button("Экспорт CSV", self.window.export_cart)
        tools.addWidget(self.export)
        tools.addStretch()
        outer.addLayout(tools)

        self.split = row()
        self.split.setSpacing(16)
        self.scroll = ScrollPage()
        lines, self.lines = panel("", 0)
        self.summary, self.summary_layout = panel(margins=24)
        self.scroll.body.addWidget(lines)
        self.scroll.body.addStretch()
        self.split.addWidget(self.scroll, 1)
        outer.addLayout(self.split, 1)
        self.narrow = None

    def set_width(self, width):
        narrow = width < 960
        if narrow == self.narrow:
            return
        self.narrow = narrow
        self.split.removeWidget(self.summary)
        self.scroll.body.removeWidget(self.summary)
        self.summary.setMinimumWidth(0 if narrow else 248)
        self.summary.setMaximumWidth(16777215 if narrow else 310)
        if narrow:
            self.scroll.body.insertWidget(1, self.summary)
        else:
            self.split.addWidget(self.summary, 0, Qt.AlignmentFlag.AlignTop)

    def refresh(self):
        clear(self.lines)
        clear(self.summary_layout)
        basket = self.window.basket
        products = self.window.products_by_id
        self.export.setEnabled(bool(basket))
        if not basket:
            self.lines.addWidget(empty("Корзина пуста", "Добавьте товары из каталога или импортируйте CSV."))
            self.lines.addWidget(button("Перейти в каталог", lambda: self.window.show_page("catalog"),
                                        "primary"))
        for pid, quantity in basket.items():
            product = products.get(pid)
            frame, _ = product_line(
                self.window, product, product.name if product else pid,
                product.unit if product else "Вне каталога", quantity,
                lambda value, key=pid: self.window.set_cart_quantity(key, value),
                lambda key=pid: self.window.set_cart_quantity(key, 0),
            )
            self.lines.addWidget(frame)
        summary = quote(products, basket)
        show_quote(self.summary_layout, "Стоимость корзины", summary, len(basket))
        self.summary_layout.addWidget(label(f"{len(basket)} позиций · {sum(basket.values())} ед.", "muted"))
        delta = savings(summary, self.window.quotes())
        if delta:
            self.summary_layout.addWidget(label(f"Разница до {money(delta)}", "tag", True))
        for text, action, role in (
            ("Сравнить магазины", lambda: self.window.show_page("compare"), "primary"),
            ("Подобрать корзину", lambda: self.window.show_page("budget"), ""),
            ("В список покупок", self.window.copy_cart_to_shopping, ""),
        ):
            widget = button(text, action, role)
            widget.setEnabled(bool(basket))
            self.summary_layout.addWidget(widget)


class ComparePage(ScrollPage):
    def __init__(self, app_window):
        super().__init__()
        self.window = app_window

    def refresh(self):
        clear(self.body)
        self.body.addWidget(button("К корзине", lambda: self.window.show_page("cart")),
                            alignment=Qt.AlignmentFlag.AlignLeft)
        basket = self.window.basket
        quotes = self.window.quotes()
        if not basket or not quotes:
            self.body.addWidget(empty("Пока нечего сравнивать",
                                      "Для сравнения нужны позиции в корзине и предложения с ценами."))
            self.body.addStretch()
            return
        complete = [result for result in quotes if result.complete]
        best = complete[0].total if complete else None
        caption = (f"Полный расчёт доступен для {len(complete)} из {len(quotes)} сетей."
                   if complete else "Полная стоимость пока неизвестна ни для одной сети.")
        self.body.addWidget(label(caption, "muted", True))
        for result in quotes:
            winner = result.complete and result.total == best
            frame, layout = panel("best" if winner else "panel")
            title = result.store + (" · Лучшая полная цена" if winner else "")
            show_quote(layout, title, result, len(basket))
            if result.missing:
                layout.addWidget(label("Без цены: " + ", ".join(result.missing), "muted", True))
            elif not winner:
                layout.addWidget(label(f"На {money(result.total - best)} дороже лучшего предложения",
                                       "muted", True))
            self.body.addWidget(frame)
        self.body.addStretch()


class ShoppingPage(ScrollPage):
    def __init__(self, app_window):
        super().__init__()
        self.window = app_window
        bar, layout = panel(margins=24)
        actions = row()
        self.add = button("Добавить товар", self.window.add_to_shopping, "primary")
        actions.addWidget(self.add)
        actions.addStretch()
        self.reset = button("Снять все отметки", self.window.reset_shopping)
        actions.addWidget(self.reset)
        layout.addLayout(actions)
        self.progress_title = label(role="title")
        layout.addWidget(self.progress_title)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Прогресс покупок")
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.animation = QPropertyAnimation(self.progress, b"value", self)
        self.animation.setDuration(230)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.body.addWidget(bar)
        values, summary = panel()
        metrics = row()
        self.price_labels = []
        for heading in ("По плану", "Куплено, оценка", "Осталось, оценка"):
            metric, metric_layout = panel("", 0)
            metric_layout.addWidget(label(heading, "muted", True))
            price = label(role="price", wrap=True)
            metric_layout.addWidget(price)
            metrics.addWidget(metric, 1)
            self.price_labels.append(price)
        summary.addLayout(metrics)
        self.estimate_hint = label(role="muted", wrap=True)
        summary.addWidget(self.estimate_hint)
        self.body.addWidget(values)
        filter_row = row()
        self.filters = QButtonGroup(self)
        legacy = "todo" if self.window.settings.value("hide_bought", False, type=bool) else "all"
        self.filter = self.window.settings.value("shopping_filter", legacy, type=str)
        if self.filter not in {"all", "todo", "bought"}:
            self.filter = "all"
        self.filter_buttons = {}
        for key, caption in (("all", "Все"), ("todo", "Осталось"), ("bought", "Куплено")):
            control = button(caption, lambda choice=key: self.set_filter(choice), "segment")
            control.setCheckable(True)
            self.filters.addButton(control)
            control.setChecked(key == self.filter)
            filter_row.addWidget(control)
            self.filter_buttons[key] = control
        filter_row.addStretch()
        self.body.addLayout(filter_row)
        container, self.lines = panel("", 0)
        self.body.addWidget(container)
        self.body.addStretch()

    def set_filter(self, selected):
        self.filter = selected
        self.window.settings.setValue("shopping_filter", selected)
        self.refresh()

    def refresh(self):
        items = self.window.shopping_items
        bought = [item for item in items if item.bought]
        self.add.setEnabled(bool(self.window.products_by_id))
        self.reset.setEnabled(bool(bought))
        self.progress_title.setText(f"{len(bought)} из {len(items)} куплено")
        target = 1000 * len(bought) // len(items) if items else 0
        self.animation.stop()
        self.animation.setStartValue(self.progress.value())
        self.animation.setEndValue(target)
        self.animation.start()
        products = self.window.products_by_id
        estimates = []
        for group in (items, bought, [item for item in items if not item.bought]):
            estimate = quote(products, {item.product_id: item.quantity for item in group})
            estimates.append(estimate)
        for widget, estimate, count in zip(self.price_labels, estimates,
                                           (len(items), len(bought), len(items) - len(bought))):
            widget.setText(estimate.display_total if count else "—")
        coverage = (f" С ценой {estimates[0].found} из {len(items)} позиций."
                    if estimates[0].missing else "")
        self.estimate_hint.setText("Суммы рассчитаны по доступным ценам каталога." + coverage)
        clear(self.lines)
        if not items:
            self.lines.addWidget(empty("Список покупок пуст", "Добавьте товар или перенесите корзину."))
        for is_bought, title in ((False, "Купить"), (True, "Куплено")):
            group = [item for item in items if item.bought == is_bought]
            if not group or (self.filter == "todo" and is_bought) or (
                self.filter == "bought" and not is_bought
            ):
                continue
            self.lines.addWidget(label(title, "title"))
            for item in group:
                frame, line = product_line(
                    self.window, products.get(item.product_id), item.name, item.unit, item.quantity,
                    lambda count, key=item.product_id: self.window.update_shopping(
                        self.window.user_data.set_shopping_quantity, key, count),
                    lambda key=item.product_id: self.window.update_shopping(
                        self.window.user_data.remove_shopping, key), bought=is_bought,
                )
                marked = QCheckBox()
                marked.setAccessibleName(f"Куплено: {item.name}")
                marked.setToolTip("Отметить покупку")
                marked.setChecked(is_bought)
                marked.toggled.connect(lambda value, key=item.product_id: self.window.update_shopping(
                    self.window.user_data.set_bought, key, value))
                line.insertWidget(0, marked)
                self.lines.addWidget(frame)
        if items and len(bought) == len(items) and self.filter == "todo":
            self.lines.addWidget(empty("Всё куплено", "Посмотрите отмеченные позиции на вкладке «Куплено»."))
        if items and not bought and self.filter == "bought":
            self.lines.addWidget(empty("Пока ничего не куплено", "Отметьте покупки на вкладке «Все»."))


class BudgetPage(ScrollPage):
    MODES = {
        "hybrid": "По лучшей цене каждого товара",
        "single_store": "В одной сети",
        "within_budget": "В пределах бюджета",
    }

    def __init__(self, app_window):
        super().__init__()
        self.window = app_window
        controls, layout = panel()
        form = QGridLayout()
        self.mode = QComboBox()
        for key, text in self.MODES.items():
            self.mode.addItem(text, key)
        self.budget = QDoubleSpinBox()
        self.budget.setRange(0, 1_000_000_000)
        self.budget.setSuffix(" ₽")
        self.budget.setValue(2500)
        self.allowance = QSpinBox()
        self.allowance.setRange(0, 100)
        self.allowance.setSuffix(" %")
        self.allowance.setValue(10)
        for column, (text, widget) in enumerate(
            (("Режим подбора", self.mode), ("Бюджет", self.budget), ("Допустимое превышение", self.allowance))
        ):
            caption = label(text, "muted", True)
            caption.setBuddy(widget)
            form.addWidget(caption, 0, column)
            form.addWidget(widget, 1, column)
        layout.addLayout(form)
        self.limit_hint = label(role="muted")
        layout.addWidget(self.limit_hint)
        actions = row()
        self.calculate = button("Рассчитать", self.run, "primary")
        actions.addWidget(self.calculate)
        self.add = button("Добавить товар", self.window.choose_for_cart)
        actions.addWidget(self.add)
        actions.addWidget(button("Редактировать корзину", lambda: self.window.show_page("cart")))
        actions.addStretch()
        layout.addLayout(actions)
        self.body.addWidget(controls)
        lines, self.lines = panel()
        self.body.addWidget(lines)
        results, self.results = panel()
        self.body.addWidget(results)
        self.body.addStretch()
        self.mode.currentIndexChanged.connect(self.settings_changed)
        self.budget.valueChanged.connect(self.settings_changed)
        self.allowance.valueChanged.connect(self.settings_changed)
        self.settings_changed()

    def settings_changed(self, *_):
        for widget in (self.budget, self.allowance):
            widget.setEnabled(self.mode.currentData() == "within_budget")
        self.limit_hint.setText(
            "Лимит с превышением · " + format_money(self.budget.value() * (1 + self.allowance.value() / 100))
            if self.mode.currentData() == "within_budget" else
            "Подбор использует доступные цены загруженного каталога."
        )
        self.reset_result()

    def reset_result(self):
        clear(self.results)
        self.results.addWidget(label("Результат подбора", "title"))
        self.results.addWidget(label("Выберите режим и нажмите «Рассчитать».", "muted", True))

    def refresh(self):
        clear(self.lines)
        self.lines.addWidget(label("Выбранные товары", "title"))
        products = self.window.products_by_id
        basket = self.window.basket
        self.calculate.setEnabled(bool(basket))
        self.add.setEnabled(bool(products))
        if not basket:
            self.lines.addWidget(label("Добавьте покупки для расчёта.", "muted", True))
        for pid, quantity in basket.items():
            product = products.get(pid)
            frame, _ = product_line(
                self.window, product, product.name if product else pid,
                product.unit if product else "Вне каталога", quantity,
                lambda value, key=pid: self.window.set_cart_quantity(key, value),
                lambda key=pid: self.window.set_cart_quantity(key, 0),
            )
            self.lines.addWidget(frame)
        networks = self.window.repository.get_stores()
        self.lines.addWidget(label("Доступные сети · " + (", ".join(networks) or "нет цен"), "muted", True))
        self.reset_result()

    def run(self):
        products = self.window.products_by_id
        basket = self.window.basket
        known = {pid: count for pid, count in basket.items() if pid in products}
        missing = [pid for pid in basket if pid not in products]
        result = BasketOptimizer(list(products.values())).optimize(
            known, self.mode.currentData(), self.budget.value(), self.allowance.value(),
        )
        clear(self.results)
        self.results.addWidget(label("Результат подбора", "title"))
        self.results.addWidget(label(format_money(result.total) if result.lines else "Нет цен", "metric"))
        if missing:
            self.results.addWidget(label("Неполный расчёт · часть товаров вне каталога.", "muted", True))
        else:
            self.results.addWidget(label(result.message, "muted", True))
        for store, amount in result.store_totals.items():
            self.results.addWidget(label(f"{store} · {format_money(amount)}", "tag", True))
            for line in result.lines:
                if line.offer.store == store:
                    self.results.addWidget(label(
                        f"{line.quantity} × {line.product.name} · {format_money(line.line_total)}", wrap=True))
        unavailable = result.missing_products + missing
        if unavailable:
            self.results.addWidget(label("Без цены: " + ", ".join(unavailable), "muted", True))
        if not unavailable and result.mode != "single_store":
            delta = savings(quote(products, basket), self.window.quotes())
            if delta:
                self.results.addWidget(label(f"Разница до {money(delta)} против полной покупки в одной сети.",
                                             "muted", True))
        if len(result.stores) > 1:
            self.results.addWidget(label("Сумма включает товары. Расходы на поездки не рассчитаны.",
                                         "muted", True))

