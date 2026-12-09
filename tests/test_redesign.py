"""Регрессии сохранения покупок, сравнения и CSV."""

import tempfile
import unittest
from pathlib import Path

from models.product import Offer, Product
from repositories.cart_csv import read_cart, write_cart
from repositories.catalog_repository import CatalogImportError, CatalogRepository
from repositories.stores import import_stores, read_stores
from repositories.user_data import UserData
from services.pricing import compare_quotes, quote, savings


ROOT = Path(__file__).resolve().parents[1]


class ShoppingAndPricingTests(unittest.TestCase):
    def setUp(self):
        self.products = {
            "a": Product("a", "Товар А", "1 шт", "Категория", (Offer("А", 10), Offer("Б", 30))),
            "b": Product("b", "Товар Б", "1 шт", "Категория", (Offer("А", 40), Offer("В", 25))),
        }

    def test_partial_price_does_not_outrank_complete_quote(self):
        basket = {"a": 2, "b": 1}
        result = compare_quotes(self.products, basket, ["А", "Б", "В"])
        self.assertEqual(result[0].store, "А")
        self.assertTrue(result[0].complete)
        self.assertTrue(all(not item.complete for item in result[1:]))
        self.assertEqual(savings(quote(self.products, basket), result), 1500)
        self.assertIsNone(savings(quote(self.products, basket), result[1:]))

    def test_shopping_survives_reopen_and_clear_marks(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "user.sqlite3"
            user = UserData(path)
            user.add_shopping(self.products, {"a": 2, "b": 4})
            user.set_cart_quantity("a", 3)
            user.set_bought("a", True)
            second = UserData(path)
            self.assertEqual(second.load_cart(), {"a": 3})
            second.add_cart({"b": 2})
            user.add_cart({"a": 2})
            self.assertEqual(second.load_cart(), {"a": 5, "b": 2})
            self.assertEqual([item.product_id for item in second.shopping_items()], ["b", "a"])
            self.assertTrue(second.shopping_items()[1].bought)
            second.clear_bought()
            second.set_shopping_quantity("a", 5)
            reopened = UserData(path)
            self.assertEqual([(item.quantity, item.bought) for item in reopened.shopping_items()],
                             [(5, False), (4, False)])
            reopened.remove_shopping("b")
            self.assertEqual(len(reopened.shopping_items()), 1)

    def test_cart_csv_roundtrip_with_spreadsheet_sensitive_id(self):
        product = Product("=1+1", "=Товар", "1 шт", "Категория", ())
        products = {product.product_id: product}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cart.csv"
            write_cart(path, products, {product.product_id: 2})
            self.assertIn("'=1+1", path.read_text(encoding="utf-8-sig"))
            self.assertEqual(read_cart(path, products), {"=1+1": 2})

    def test_invalid_store_import_keeps_saved_addresses(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "stores.csv"
            source = ROOT / "data" / "stores.csv"
            imported = import_stores(source, target)
            self.assertGreaterEqual(len(imported), 8)
            self.assertIn("%2C", imported[0].route_url)
            previous = target.read_bytes()
            invalid = Path(directory) / "invalid.csv"
            invalid.write_text(source.read_text(encoding="utf-8").replace("54.749119;", "nan;"),
                               encoding="utf-8")
            with self.assertRaises(ValueError):
                import_stores(invalid, target)
            self.assertEqual(target.read_bytes(), previous)
            self.assertEqual(read_stores(target), imported)

    def test_catalog_brand_roundtrip_and_nonfinite_price_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source, saved = base / "source.csv", base / "saved.csv"
            header = "product_id;name;unit;category;store;price;brand\n"
            source.write_text(header + "a;Яйцо;1 шт;Яйца;Магазин;nan;Авдон\n", encoding="utf-8")
            repo = CatalogRepository(saved)
            with self.assertRaises(CatalogImportError):
                repo.import_file(source)
            self.assertFalse(saved.exists())
            source.write_text(header + "a;Яйцо;1 шт;Яйца;Магазин;12,50;Авдон\n", encoding="utf-8")
            repo.import_file(source)
            self.assertEqual(CatalogRepository(saved).get_products()[0].brand, "Авдон")

