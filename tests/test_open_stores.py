"""Проверки административной границы, очистки и объединения адресов."""

import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path

from repositories.district import inside_ufa
from repositories.open_stores import FALLBACK_ADDRESS, combine_stores, decode_stores, retain_building_addresses
from repositories.stores import CHAINS, read_stores


class OpenStoresTests(unittest.TestCase):
    def test_local_addresses_cover_configured_chains_and_fit_polygon(self):
        stores = read_stores(Path(__file__).resolve().parents[1] / "data" / "stores.csv")
        self.assertEqual({store.chain for store in stores}, set(CHAINS))
        self.assertTrue(all(inside_ufa(store.latitude, store.longitude) for store in stores))
        self.assertFalse(inside_ufa(54.91, 55.80))

    def test_removes_closed_outside_and_duplicate_points(self):
        data = {"elements": [
            {"type": "node", "id": 1, "lat": 54.74144, "lon": 55.9561,
             "tags": {"brand": "Красное & Белое"}},
            {"type": "way", "id": 8, "center": {"lat": 54.74145, "lon": 55.95613},
             "tags": {"brand": "Красное&Белое", "addr:street": "улица Ленина", "addr:housenumber": "120"}},
            {"type": "node", "id": 2, "lat": 54.74144, "lon": 55.9571,
             "tags": {"brand": "Пятёрочка", "opening_hours": "closed"}},
            {"type": "node", "id": 3, "lat": 54.91, "lon": 55.80,
             "tags": {"brand": "Чижик"}},
            {"type": "node", "id": 4, "lat": 54.720428, "lon": 56.008628,
             "tags": {"name": "Чижик"}},
        ]}
        records = decode_stores(data, date(2026, 11, 26))
        self.assertEqual({record.id for record in records}, {"osm-way-8", "osm-node-4"})
        self.assertEqual({record.address for record in records},
                         {"Уфа, улица Ленина, 120", FALLBACK_ADDRESS})
        self.assertEqual(combine_stores(records, records), records)

    def test_incomplete_service_response_is_rejected(self):
        with self.assertRaises(ValueError):
            decode_stores({"elements": [], "remark": "timeout"})

    def test_building_address_retained_for_an_unmoved_store(self):
        store = decode_stores({"elements": [{
            "type": "node", "id": 4, "lat": 54.720428, "lon": 56.008628,
            "tags": {"name": "Чижик"},
        }]})[0]
        previous = replace(store, address="Уфа, Менделеева, 177",
                           address_source_url="https://www.openstreetmap.org/way/32")
        moved = replace(store, latitude=store.latitude + .0001)
        self.assertEqual(retain_building_addresses([store], [previous]), [previous])
        self.assertEqual(retain_building_addresses([moved], [previous]), [moved])

