"""مرزهای واقعی کشورها از فایل GeoJSON (داده Natural Earth). هر کشور یک سرزمین است."""
import json
import math
import os
import urllib.request

URL = os.getenv("MAP_URL", "https://datahub.io/core/geo-boundaries-world-110m/_r/-/countries.geojson")

SHAPES = []   # برای هر سرزمین: لیست حلقه‌های مرزی [(طول، عرض)]
TILES = []    # نقطه مرکز هر سرزمین
NEAR = []     # همسایه‌ها
COAST = []    # ساحل دارد؟


def vec(lon, lat):
    a, b = math.radians(lon), math.radians(lat)
    return (math.cos(b) * math.sin(a), math.sin(b), math.cos(b) * math.cos(a))


def load(data):
    SHAPES.clear(), TILES.clear(), NEAR.clear(), COAST.clear()
    points = []  # نقاط مرزی هر سرزمین
    for f in data["features"]:
        geo = f.get("geometry") or {}
        if geo.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        polys = geo["coordinates"] if geo["type"] == "MultiPolygon" else [geo["coordinates"]]
        rings = [[(round(p[0], 2), round(p[1], 2)) for p in poly[0]] for poly in polys]
        if max(lat for r in rings for _, lat in r) < -60:  # جنوبگان
            continue
        main = max(rings, key=len)
        x, y, z = (sum(c) / len(main) for c in zip(*(vec(*p) for p in main)))
        TILES.append((round(math.degrees(math.atan2(x, z)), 2), round(math.degrees(math.atan2(y, math.hypot(x, z))), 2)))
        SHAPES.append(rings)
        points.append({p for r in rings for p in r})
    if len(SHAPES) < 2:
        raise ValueError("فایل نقشه معتبر نیست")
    ids = range(len(SHAPES))
    # همسایه = داشتن نقطه مرزی مشترک
    NEAR.extend({j for j in ids if j != i and points[i] & points[j]} for i in ids)
    # ساحلی = نقطه‌ای از مرز دارد که با هیچ کشوری مشترک نیست
    COAST.extend(bool(points[i] - set().union(*(points[j] for j in NEAR[i]))) for i in ids)
    # جزیره‌ها و قاره‌های جدا با نزدیک‌ترین مسیر دریایی وصل می‌شوند
    vs = [[vec(*p) for p in s] for s in points]
    cache = {}

    def gap(a, b):
        if (a, b) not in cache:
            cache[a, b] = min(math.dist(p, q) for p in vs[a] for q in vs[b])
        return cache[a, b]

    while True:
        seen, stack = {0}, [0]
        while stack:
            for j in NEAR[stack.pop()]:
                if j not in seen:
                    seen.add(j)
                    stack.append(j)
        if len(seen) == len(SHAPES):
            return
        a, b = min(((a, b) for a in seen for b in ids if b not in seen), key=lambda p: gap(*p))
        NEAR[a].add(b)
        NEAR[b].add(a)


def download():
    req = urllib.request.Request(URL, headers={"User-Agent": "khatoneshan-game"})
    with urllib.request.urlopen(req, timeout=60) as r:
        load(json.load(r))
    print(f"map loaded: {len(SHAPES)} territories")
