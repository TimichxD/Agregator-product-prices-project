"""Совместимый импорт и экспорт CSV корзины."""

import csv
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def read_cart(path, products):
    names = {product.name.casefold(): product for product in reversed(list(products.values()))}
    imported = {}
    with open(path, newline="", encoding="utf-8-sig") as file:
        header = file.readline()
        file.seek(0)
        delimiter = ";" if ";" in header else ","
        reader = csv.DictReader(file, delimiter=delimiter, strict=True)
        columns = {column.strip().lower() for column in (reader.fieldnames or [])}
        if "quantity" not in columns or not columns & {"product_id", "id", "name", "product_name"}:
            raise ValueError("Нужны столбцы product_id (или name) и quantity.")
        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Строка {line_number}: слишком много столбцов.")
            normalized = {key.strip().lower(): (value or "").strip() for key, value in row.items()}
            if not any(normalized.values()):
                continue
            pid = normalized.get("product_id") or normalized.get("id") or ""
            name = normalized.get("name") or normalized.get("product_name") or ""
            product = (products.get(pid) or products.get(unescape_cell(pid))
                       or names.get(name.casefold()) or names.get(unescape_cell(name).casefold()))
            if product is None:
                raise ValueError(f"Строка {line_number}: товар «{pid or name}» отсутствует в каталоге.")
            try:
                quantity = int(normalized.get("quantity", ""))
            except ValueError as error:
                raise ValueError(f"Строка {line_number}: количество должно быть целым.") from error
            if not 1 <= quantity <= 999:
                raise ValueError(f"Строка {line_number}: количество должно быть от 1 до 999.")
            key = product.product_id
            imported[key] = min(999, imported.get(key, 0) + quantity)
    if not imported:
        raise ValueError("В CSV нет товарных строк.")
    return imported


def write_cart(path, products, basket):
    path = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", newline="", encoding="utf-8-sig", suffix=".tmp",
                                dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            writer = csv.writer(file, delimiter=";")
            writer.writerow(("product_id", "name", "unit", "quantity", "unit_price"))
            for pid, quantity in basket.items():
                product = products.get(pid)
                writer.writerow((
                    spreadsheet_text(pid), spreadsheet_text(product.name) if product else "",
                    spreadsheet_text(product.unit) if product else "", quantity,
                    product.minimum_price if product and product.minimum_price is not None else "",
                ))
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def spreadsheet_text(value):
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n", "'")):
        return "'" + value
    return value


def unescape_cell(value):
    if value.startswith("'") and spreadsheet_text(value[1:]) == value:
        return value[1:]
    return value

