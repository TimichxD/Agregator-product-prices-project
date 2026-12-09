"""Главная с приветственным баннером, сводкой покупок и ценами каталога."""

from pathlib import Path

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QBoxLayout, QFrame, QGridLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from forms.photos import ProductPhoto
from forms.ui import AddCircle, ScrollPage, button, clear, icon, label, panel, row, set_vertical
from services.pricing import best_offer, cents, money, quote, savings


ART = Path(__file__).resolve().parents[1] / "assets" / "branding" / "grocery-hero.png"


def pictogram(name, color, size):
    item = label()
    item.setFixedSize(size, size)
    item.setPixmap(icon(name, color, size).pixmap(size, size))
    return item


class Hero(QFrame):
    def __init__(self, window):
        super().__init__()
        self.theme = window.theme
        self.art = QPixmap(str(ART))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 13, 32, 16)
        layout.setSpacing(5)
        title = label(role="heroTitle")
        title.setTextFormat(Qt.TextFormat.RichText)
        accent = "#F5CE7B" if not self.theme.dark else "#E1BAFF"
        title.setText(f'Покупай <span style="color:{accent}">выгодно</span><br/>в Уфе')
        layout.addWidget(title)
        layout.addWidget(label("Сравнивай цены, собирай корзину\nи экономь на покупках", "heroText"))
        layout.addStretch()
        layout.addWidget(button("Собрать корзину    →", lambda: window.show_page("catalog"), "heroAction"),
                         alignment=Qt.AlignmentFlag.AlignLeft)
        self.setFixedHeight(207)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(0, 0, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 26, 26)
        p.setClipPath(path)
        colors = ("#161020", "#352047") if self.theme.dark else ("#082519", "#315440")
        gradient = QLinearGradient(rect.topLeft(), rect.topRight())
        gradient.setColorAt(0, QColor(colors[0]))
        gradient.setColorAt(1, QColor(colors[1]))
        p.fillRect(rect, gradient)
        if not self.art.isNull():
            scale = max(rect.width() / self.art.width(), rect.height() / self.art.height())
            dw, dh = self.art.width() * scale, self.art.height() * scale
            p.drawPixmap(QRectF(rect.right() - dw, rect.top(), dw, dh),
                         self.art, QRectF(self.art.rect()))
        scrim = QLinearGradient(rect.topLeft(), rect.topRight())
        scrim.setColorAt(0, QColor(20, 10, 31, 225) if self.theme.dark else QColor(4, 25, 16, 132))
        scrim.setColorAt(.46, QColor(28, 14, 48, 104) if self.theme.dark else QColor(8, 29, 20, 47))
        scrim.setColorAt(1, QColor(37, 13, 56, 49) if self.theme.dark else QColor(8, 29, 20, 0))
        p.fillRect(rect, scrim)
        p.end()


class PurchaseRing(QWidget):
    def __init__(self, bought, total, colors):
        super().__init__()
        self.ratio = bought / total if total else 0
        self.colors = colors
        self.setFixedSize(56, 56)
        self.setAccessibleName(f"Куплено {bought} из {total}")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        circle = QRectF(5, 5, 46, 46)
        p.setPen(QPen(QColor(self.colors.border), 6))
        p.drawEllipse(circle)
        if self.ratio:
            p.setPen(QPen(QColor(self.colors.accent), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(circle, 90 * 16, -round(360 * 16 * self.ratio))
        p.setPen(QColor(self.colors.text))
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self.ratio:.0%}")
        p.end()


class PreviewText(QLabel):
    def __init__(self, text):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.full_text = text
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setProperty("role", "previewItem")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(19)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(
            self.full_text, Qt.TextElideMode.ElideRight, self.width(),
        ))


class HomePage(ScrollPage):
    def __init__(self, app_window):
        super().__init__()
        self.window = app_window
        self.width_hint = 800
        self.split = None
        self.body.setSpacing(13)
        self.body.setContentsMargins(0, 0, 2, 0)
        self.window.theme.changed.connect(self.refresh_if_visible)

    def refresh_if_visible(self):
        if self.window.current == "home":
            self.refresh()

    def set_width(self, width):
        self.width_hint = width
        if self.split is not None:
            set_vertical(self.split, width < 700)

    def refresh(self):
        clear(self.body)
        w = self.window
        c = w.theme.colors
        products = w.products_by_id
        basket = w.basket
        items = w.shopping_items
        total = quote(products, basket)
        comparisons = w.quotes()
        delta = savings(total, comparisons)
        maximum = max((q.total for q in comparisons if q.complete), default=0)
        percent = f"{delta / maximum:.0%}" if delta is not None and maximum else "—"
        self.body.addWidget(Hero(w))

        metrics = QWidget()
        metrics_layout = QGridLayout(metrics)
        metrics_layout.setContentsMargins(0, 0, 0, 0)
        metrics_layout.setSpacing(10)
        for index, (name, value, kind) in enumerate((
            ("товаров\nв каталоге", str(len(products)), "basket"),
            ("ценовых\nпредложений", str(sum(len(p.offers) for p in products.values())), "tag"),
            ("торговых\nсетей с ценами", str(len(w.repository.get_stores())), "store"),
            ("экономия\nпо корзине", percent, "money"),
        )):
            tile, layout = panel("goldMetric" if index == 3 else "homeMetric", 10)
            tile.setFixedHeight(83)
            line = row()
            line.addWidget(pictogram(kind, c.accent, 36))
            values = QVBoxLayout()
            values.setSpacing(0)
            values.addWidget(label(value, "metric"))
            values.addWidget(label(name, "metricCaption", True))
            line.addLayout(values, 1)
            layout.addLayout(line)
            if index == 3:
                tile.setToolTip("Разница между минимальной суммой по позициям и самой дорогой полной корзиной сети")
            metrics_layout.addWidget(tile, 0, index)
            metrics_layout.setColumnStretch(index, 1)
        self.body.addWidget(metrics)

        self.split = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.split.setSpacing(12)
        shopping, layout = panel("homePaper", 13)
        layout.setSpacing(5)
        heading = row()
        heading.addWidget(pictogram("list", c.accent, 30))
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label("Что купить", "title"))
        done = sum(item.bought for item in items)
        text.addWidget(label(f"{done} из {len(items)} куплено", "muted"))
        heading.addLayout(text, 1)
        heading.addWidget(PurchaseRing(done, len(items), c))
        layout.addLayout(heading)
        if items:
            preview = sorted(items, key=lambda item: not item.bought)[:5]
            entries = QVBoxLayout()
            entries.setSpacing(3)
            for item in preview:
                state = label("✓" if item.bought else "", "previewDone" if item.bought else "previewOpen")
                state.setFixedSize(18, 18)
                state.setAlignment(Qt.AlignmentFlag.AlignCenter)
                line = row()
                line.addWidget(state)
                line.addWidget(PreviewText(f"{item.name} · {item.unit}"), 1)
                entries.addLayout(line)
            layout.addLayout(entries)
        else:
            layout.addWidget(label("Добавьте товары, чтобы составить список.", "muted", True))
        layout.addStretch()
        layout.addWidget(button("Открыть список    →", lambda: w.show_page("shopping"), "softAction"))
        self.split.addWidget(shopping, 9)

        cart, layout = panel("homePaper", 13)
        heading = row()
        heading.addWidget(pictogram("basket", c.accent, 33))
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label("Ваша корзина", "title"))
        summary = (f"{sum(basket.values())} ед. · {total.display_total}" if basket else "Корзина пуста")
        if total.missing:
            summary += " · часть без цены"
        text.addWidget(label(summary, "muted", True))
        heading.addLayout(text, 1)
        if delta:
            heading.addWidget(label(f"Экономия\n{money(delta)}", "tag", True))
        layout.addLayout(heading)
        photos = row()
        current = [products[pid] for pid in basket if pid in products]
        tile_width = 63 if self.width_hint < 940 else 68
        if current:
            for product in current[:4]:
                photos.addWidget(ProductPhoto(product, w.photos, w.theme, tile_width, 62))
            if len(current) > 4:
                rest = label(f"+{len(current) - 4}", "photo")
                rest.setAlignment(Qt.AlignmentFlag.AlignCenter)
                rest.setFixedSize(tile_width, 62)
                photos.addWidget(rest)
            photos.addStretch()
            layout.addLayout(photos)
        else:
            layout.addWidget(label("Товары из каталога появятся здесь.", "muted", True))
        layout.addStretch()
        layout.addWidget(button("Сравнить цены по сетям    →", lambda: w.show_page("compare"), "bannerAction"))
        self.split.addWidget(cart, 10)
        set_vertical(self.split, self.width_hint < 700)
        self.body.addLayout(self.split)

        offers = row()
        offers.addWidget(pictogram("tag", c.gold if w.theme.dark else "#A57028", 24))
        offers.addWidget(label("Выгодные предложения", "title"), 1)
        offers.addWidget(button("Смотреть все", lambda: w.show_page("catalog"), "linkAction"))
        self.body.addLayout(offers)
        priced = [product for product in products.values() if product.offers]
        priced.sort(key=lambda product: (
            -(max(o.unit_price for o in product.offers) - product.minimum_price),
            product.name.casefold(),
        ))
        if priced:
            offer_row = row()
            offer_row.setSpacing(10)
            for product in priced[:4]:
                offer_row.addWidget(self.offer_card(product), 1)
            self.body.addLayout(offer_row)
        else:
            self.body.addWidget(label("Предложения появятся после загрузки каталога с ценами.", "muted", True))
        self.body.addStretch()

    def offer_card(self, product):
        w = self.window
        offer = best_offer(product)
        high = max(cents(candidate, 1) for candidate in product.offers)
        low = cents(offer, 1)
        card, layout = panel("homeOffer", 8)
        layout.setSpacing(4)
        line = row()
        photo = ProductPhoto(product, w.photos, w.theme, 57, 52)
        image = QVBoxLayout()
        image.setSpacing(1)
        if high > low:
            value = label(f"−{(high - low) / high:.0%}", "offerDifference")
            value.setToolTip(f"На {money(high - low)} ниже максимальной цены этого товара в каталоге")
            image.addWidget(value, alignment=Qt.AlignmentFlag.AlignLeft)
        image.addWidget(photo)
        line.addLayout(image)
        text = QVBoxLayout()
        text.setSpacing(1)
        title = label(product.name, "offerTitle", True)
        title.setToolTip(product.name)
        text.addWidget(title)
        text.addWidget(label(product.unit, "offerMeta"))
        text.addWidget(label(money(low), "offerPrice"))
        line.addLayout(text, 1)
        layout.addLayout(line)
        info = row()
        info.addWidget(label(offer.store, "offerMeta", True), 1)
        add = AddCircle(lambda: w.add_to_cart(product.product_id), w.theme)
        add.setAccessibleName(f"В корзину: {product.name}")
        info.addWidget(add)
        layout.addLayout(info)
        return card

