"""Адреса магазинов Уфы из локального CSV."""

import csv
import os
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from repositories.district import inside_ufa


CHAINS = {
    "Пятёрочка": ("5", "#DE2139", "#FFFFFF"),
    "Магнит": ("М", "#E4263D", "#FFFFFF"),
    "Лента": ("Л", "#0769BC", "#FFDE37"),
    "Чижик": ("Ч", "#FBD332", "#2B2115"),
    "Светофор": ("С", "#39413B", "#ABF473"),
    "Красное и Белое": ("КБ", "#CE2344", "#FFFFFF"),
    "Монетка": ("М", "#DE6621", "#FFFFFF"),
    "Перекрёсток": ("П", "#137347", "#FFFFFF"),
}
COLUMNS = ("id", "chain", "address", "latitude", "longitude", "yandex_url", "source_url", "checked_on")
ADDRESS_SOURCE = "address_source_url"
YANDEX_HOSTS = {"yandex.ru", "www.yandex.ru", "yandex.com", "www.yandex.com"}


@dataclass(frozen=True)
class Store:
    id: str
    chain: str
    address: str
    latitude: float
    longitude: float
    yandex_url: str
    source_url: str
    checked_on: date
    address_source_url: str = ""

    @property
    def route_url(self):
        return "https://yandex.ru/maps/?" + urlencode({
            "mode": "routes", "rtext": f"~{self.latitude},{self.longitude}",
        })


def https_url(value):
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username is not None:
        raise ValueError("нужна HTTPS-ссылка без учётных данных")
    return url


def read_stores(path):
    path = Path(path)
    if path.stat().st_size > 2_000_000:
        raise ValueError("Файл адресов превышает 2 МБ.")
    stores = []
    used = set()
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream, delimiter=";", strict=True)
        if not set(COLUMNS).issubset(reader.fieldnames or []):
            raise ValueError("Нужны заголовки из data/stores.csv.")
        for index, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Строка {index}: слишком много столбцов.")
            try:
                pid, chain, address, lat, lon, map_url, source, checked = (
                    (row[key] or "").strip() for key in COLUMNS
                )
                if not pid or pid in used or len(pid) > 80:
                    raise ValueError("пустой или повторяющийся ID")
                if chain not in CHAINS or not address or len(address) > 240:
                    raise ValueError("неизвестная сеть или некорректный адрес")
                lat, lon = float(lat), float(lon)
                if not inside_ufa(lat, lon):
                    raise ValueError("координаты вне Уфы")
                point = https_url(map_url)
                if point.hostname not in YANDEX_HOSTS or not point.path.startswith("/maps"):
                    raise ValueError("ожидается HTTPS-ссылка на Яндекс Карты")
                https_url(source)
                address_source = (row.get(ADDRESS_SOURCE) or "").strip()
                if address_source:
                    https_url(address_source)
                checked = date.fromisoformat(checked)
            except ValueError as error:
                raise ValueError(f"Строка {index}: {error}.") from error
            used.add(pid)
            stores.append(Store(pid, chain, address, lat, lon, map_url, source, checked, address_source))
    return stores


def import_stores(source, target):
    stores = read_stores(source)
    if not stores:
        raise ValueError("В CSV нет адресов.")
    write_stores(target, stores)
    return stores


def write_stores(target, stores):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", newline="", encoding="utf-8-sig",
                                         dir=target.parent, delete=False) as stream:
            temporary = Path(stream.name)
            writer = csv.writer(stream, delimiter=";")
            writer.writerow((*COLUMNS, ADDRESS_SOURCE))
            for s in stores:
                writer.writerow((s.id, s.chain, s.address, s.latitude, s.longitude, s.yandex_url,
                                 s.source_url, s.checked_on.isoformat(), s.address_source_url))
        os.replace(temporary, target)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)

