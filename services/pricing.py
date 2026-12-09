"""Сравнимые итоги корзины и отдельно учтённые неизвестные цены."""

from dataclasses import dataclass
from typing import Mapping

from models.product import Offer, Product
from services.basket_optimizer import format_money


def best_offer(product: Product, store: str | None = None) -> Offer | None:
    if store:
        return product.offer_for(store)
    return min(product.offers, key=lambda offer: (offer.unit_price, offer.store.casefold()),
               default=None)


def cents(offer: Offer, quantity: int) -> int:
    return round(offer.unit_price * 100) * quantity


def money(value: int) -> str:
    return format_money(value / 100)


@dataclass(frozen=True)
class Quote:
    store: str
    total: int
    missing: tuple[str, ...]
    found: int

    @property
    def complete(self) -> bool:
        return self.found > 0 and not self.missing

    @property
    def display_total(self) -> str:
        return money(self.total) if self.found else "Нет цен"


def quote(products: Mapping[str, Product], basket: Mapping[str, int],
          store: str | None = None) -> Quote:
    total, found = 0, 0
    missing = []
    for product_id, quantity in basket.items():
        product = products.get(product_id)
        offer = best_offer(product, store) if product else None
        if offer is None:
            missing.append(product.name if product else product_id)
        else:
            total += cents(offer, quantity)
            found += 1
    return Quote(store or "", total, tuple(missing), found)


def compare_quotes(products, basket, stores):
    quotes = [quote(products, basket, store) for store in stores]
    return sorted(quotes, key=lambda item: (
        not item.complete, -item.found, item.total, item.store.casefold(),
    ))


def savings(best, quotes):
    # Сравнение охватывает один и тот же набор позиций в обоих вариантах.
    complete = [item.total for item in quotes if item.complete]
    if best.complete and complete:
        return max(complete) - best.total
    return None

