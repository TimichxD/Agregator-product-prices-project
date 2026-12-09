"""Проверка попадания координат в полигон городского округа Уфа."""

import json
from functools import lru_cache
from pathlib import Path


BOUNDARY = Path(__file__).resolve().parents[1] / "data" / "ufa-district.geojson"


@lru_cache(maxsize=1)
def polygons():
    geometry = json.loads(BOUNDARY.read_text(encoding="utf-8"))["geometry"]
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError("Неподдерживаемая геометрия границы Уфы.")


def inside_ring(lon, lat, ring):
    inside = False
    (x1, y1) = ring[-1]
    for x2, y2 in ring:
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
        x1, y1 = x2, y2
    return inside


def inside_ufa(lat, lon):
    if not (54.5007 <= lat <= 54.9601 and 55.7786 <= lon <= 56.2986):
        return False
    return any(inside_ring(lon, lat, outer) and
               not any(inside_ring(lon, lat, hole) for hole in holes)
               for outer, *holes in polygons())
