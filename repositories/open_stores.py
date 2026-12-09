"""Загрузка и обновление справочника по открытым данным OpenStreetMap."""

import json
import math
import re
from collections import defaultdict
from dataclasses import replace
from datetime import date
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from repositories.district import inside_ufa
from repositories.stores import CHAINS, Store

DISTRICT = "https://www.openstreetmap.org/relation/398551"
ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
QUERY = """[out:json][timeout:28];
rel(398551)->.district;
.district map_to_area ->.searchArea;
nwr["shop"~"^(supermarket|convenience|alcohol|wholesale|department_store|grocery|wine|beverages|discount)$"](area.searchArea);
out center;
"""
FALLBACK_ADDRESS = "Адрес не указан в OpenStreetMap"


def normalized(value):
    return re.sub(r"[^а-яa-z0-9]", "", str(value).casefold().replace("ё", "е"))


ALIASES = {normalized(name): name for name in CHAINS}
ALIASES.update({
    "5ка": "Пятёрочка", "pyaterochka": "Пятёрочка", "pyatyorochka": "Пятёрочка",
    "магнитудома": "Магнит", "магнитэкстра": "Магнит",
    "магнитсемейный": "Магнит", "семейныймагнит": "Магнит", "magnit": "Магнит",
    "гиперлента": "Лента", "суперлента": "Лента", "минилента": "Лента", "лентагипермаркет": "Лента",
    "красноебелое": "Красное и Белое", "кб": "Красное и Белое",
    "monetka": "Монетка", "chizhik": "Чижик", "svetofor": "Светофор", "lenta": "Лента",
})


def combine_stores(*groups):
    merged = []
    visited = set()
    cells = defaultdict(list)
    cell_size = 35

    def cell_key(store):
        return (store.chain, math.floor(store.latitude * 111_000 / cell_size),
                math.floor(store.longitude * 64_000 / cell_size))

    for group in groups:
        for store in group:
            if store.id in visited:
                continue
            visited.add(store.id)
            chain, x, y = key = cell_key(store)
            candidates = (idx for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                          for idx in cells.get((chain, x + dx, y + dy), ()))
            nearby = next((idx for idx in candidates if
                           math.hypot((store.latitude - merged[idx].latitude) * 111_000,
                                      (store.longitude - merged[idx].longitude) * 64_000) <= cell_size), None)
            if nearby is not None:
                if merged[nearby].address == FALLBACK_ADDRESS and store.address != FALLBACK_ADDRESS:
                    cells[cell_key(merged[nearby])].remove(nearby)
                    merged[nearby] = store
                    cells[key].append(nearby)
            else:
                cells[key].append(len(merged))
                merged.append(store)
    return sorted(merged, key=lambda store: (store.chain.casefold(), store.address.casefold(), store.id))


def decode_stores(payload, checked_on=None):
    if not isinstance(payload, dict) or payload.get("remark") or not isinstance(payload.get("elements"), list):
        raise ValueError("OpenStreetMap вернул неполный ответ.")
    checked_on = checked_on or date.today()
    entries = []
    for item in payload["elements"]:
        if not isinstance(item, dict):
            continue
        tags = item.get("tags", {})
        if not isinstance(tags, dict):
            continue
        if any(tags.get(key) == "yes" for key in ("disused", "abandoned", "construction", "closed")):
            continue
        if tags.get("opening_hours") == "closed":
            continue
        chain = next((ALIASES[value] for key in ("brand", "brand:ru", "name", "name:ru", "operator")
                      if (value := normalized(tags.get(key, ""))) in ALIASES), None)
        if not chain or item.get("type") not in {"node", "way", "relation"}:
            continue
        point = item.get("center", item)
        if not isinstance(point, dict):
            continue
        lat, lon = point.get("lat"), point.get("lon")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            continue
        if not inside_ufa(lat, lon):
            continue
        object_id = str(item.get("id", ""))
        if not object_id.isdigit():
            continue
        address = address_from_tags(tags) or FALLBACK_ADDRESS
        pid = f"osm-{item['type']}-{object_id}"
        yandex_url = "https://yandex.ru/maps/?" + urlencode(
            {"ll": f"{lon},{lat}", "pt": f"{lon},{lat}", "z": 17},
        )
        source_url = f"https://www.openstreetmap.org/{item['type']}/{object_id}"
        entries.append(Store(pid, chain, address, lat, lon, yandex_url, source_url, checked_on,
                             item.get("address_source_url", "")))
    entries.sort(key=lambda store: (store.address == FALLBACK_ADDRESS, store.id))
    return combine_stores(entries)


def address_from_tags(tags):
    street = tags.get("addr:street") or tags.get("addr:place")
    number = tags.get("addr:housenumber")
    if street and number:
        return f"{tags.get('addr:city') or 'Уфа'}, {street}, {number}"
    return tags.get("addr:full", "")


def retain_building_addresses(stores, previous):
    indexed = {store.id: store for store in previous if store.address_source_url}
    result = []
    for store in stores:
        old = indexed.get(store.id)
        if (old and store.address == FALLBACK_ADDRESS and store.chain == old.chain
                and abs(store.latitude - old.latitude) < .00004
                and abs(store.longitude - old.longitude) < .00006):
            store = replace(store, address=old.address, address_source_url=old.address_source_url)
        result.append(store)
    return result


def fetch_stores():
    for endpoint in ENDPOINTS:
        try:
            url = endpoint + "?" + urlencode({"data": QUERY})
            request = Request(url, headers={"User-Agent": "Vygodno-Ufa-Desktop/2.0"})
            with urlopen(request, timeout=22) as response:
                payload = response.read(8_000_001)
            if len(payload) > 8_000_000:
                continue
            stores = decode_stores(json.loads(payload))
            if stores:
                return stores
        except (OSError, ValueError):
            continue
    raise ValueError("Справочник OpenStreetMap пока недоступен. Можно импортировать CSV.")



