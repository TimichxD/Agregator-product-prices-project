"""Локальная корзина и список покупок с транзакционным сохранением."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ShoppingItem:
    product_id: str
    name: str
    unit: str
    quantity: int
    bought: bool = False


class UserData:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cart (
                    product_id TEXT PRIMARY KEY,
                    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 999)
                );
                CREATE TABLE IF NOT EXISTS shopping (
                    product_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 999),
                    bought INTEGER NOT NULL DEFAULT 0 CHECK (bought IN (0, 1))
                );
            """)

    def connect(self):
        return sqlite3.connect(self.path)

    def load_cart(self):
        with closing(self.connect()) as db:
            return dict(db.execute("SELECT product_id, quantity FROM cart ORDER BY rowid"))

    def set_cart_quantity(self, product_id, quantity):
        with closing(self.connect()) as db, db:
            if quantity == 0:
                db.execute("DELETE FROM cart WHERE product_id = ?", (product_id,))
            else:
                db.execute("""
                    INSERT INTO cart (product_id, quantity) VALUES (?, ?)
                    ON CONFLICT (product_id) DO UPDATE SET quantity = excluded.quantity
                """, (product_id, quantity))

    def add_cart(self, quantities):
        with closing(self.connect()) as db, db:
            db.executemany("""
                INSERT INTO cart (product_id, quantity) VALUES (?, ?)
                ON CONFLICT (product_id) DO UPDATE SET
                    quantity = min(cart.quantity + excluded.quantity, 999)
            """, quantities.items())

    def shopping_items(self):
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT product_id, name, unit, quantity, bought FROM shopping ORDER BY bought, rowid"
            )
            return [ShoppingItem(pid, name, unit, quantity, bool(bought))
                    for pid, name, unit, quantity, bought in rows]

    def add_shopping(self, products, quantities):
        values = [(pid, products[pid].name, products[pid].unit, count)
                  for pid, count in quantities.items()]
        with closing(self.connect()) as db, db:
            db.executemany("""
                INSERT INTO shopping (product_id, name, unit, quantity) VALUES (?, ?, ?, ?)
                ON CONFLICT (product_id) DO UPDATE SET
                    name = excluded.name, unit = excluded.unit,
                    quantity = min(shopping.quantity + excluded.quantity, 999), bought = 0
            """, values)

    def set_shopping_quantity(self, product_id, quantity):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE shopping SET quantity = ? WHERE product_id = ?", (quantity, product_id))

    def set_bought(self, product_id, bought):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE shopping SET bought = ? WHERE product_id = ?", (bought, product_id))

    def clear_bought(self):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE shopping SET bought = 0 WHERE bought = 1")

    def remove_shopping(self, product_id):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM shopping WHERE product_id = ?", (product_id,))

