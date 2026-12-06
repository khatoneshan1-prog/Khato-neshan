"""مرزهای واقعی کشورها از GeoJSON (داده Natural Earth)، ساحل‌ها و مسیرهای دریایی."""
import functools
import heapq
import json
import math
import os
import urllib.request

URL = os.getenv("MAP_URL", "https://datahub.io/core/geo-boundaries-world-110m/_r/-/countries.geojson")

SHAPES = []    # برای هر سرزمین: حلقه‌های مرزی [(طول، عرض)]
TILES = []     # نقطه مرکز
NEAR = []      # همسایه زمینی
COAST = []     # ساحل دارد؟
SHORE = []     # نقاط ساحلی (برای بندر)
WATER = []     # شبکه آب‌ها: هر خانه یک درجه
POINTS = []    # ذره‌های خاک هر سرزمین (برای تصرف تدریجی)
RADIUS = []    # اندازه هر ذره (درجه)
WEIGHT = []    # مساحت تقریبی سرزمین
GW, GH = 360, 180


def vec(lon, lat):
    a, b = math.radians(lon), math.radians(lat)
    return (math.cos(b) * math.sin(a), math.sin(b), math.cos(b) * math.cos(a))


def angle(a, b):
    """فاصله دو نقطه روی کره، بر حسب درجه."""
    return math.degrees(2 * math.asin(min(1, math.dist(vec(*a), vec(*b)) / 2)))


def in_ring(lon, lat, ring):
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def contains(cell, lon, lat):
    return any(in_ring(lon, lat, r) for r in SHAPES[cell])


def _rasterize():
    land = bytearray(GW * GH)
    for rings in SHAPES:
        for ring in rings:
            edges = list(zip(ring, ring[1:] + ring[:1]))
            lats = [p[1] for p in ring]
            for row in range(max(0, int(min(lats) + 90)), min(GH, int(max(lats) + 90) + 1)):
                lat = row - 89.5
                xs = sorted(x1 + (x2 - x1) * (lat - y1) / (y2 - y1)
                            for (x1, y1), (x2, y2) in edges if (y1 > lat) != (y2 > lat))
                for a, b in zip(xs[::2], xs[1::2]):
                    for col in range(max(0, math.ceil(a + 179.5)), min(GW, math.floor(b + 179.5) + 1)):
                        land[row * GW + col] = 1
    # خط ساحل هم خشکی حساب می‌شود تا نوارهای باریک خاک (تنگه‌ها و شبه‌جزیره‌ها) از دست نروند
    for rings in SHAPES:
        for ring in rings:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                steps = max(1, int(max(abs(x2 - x1), abs(y2 - y1)) / 0.25))
                for k in range(steps + 1):
                    x, y = x1 + (x2 - x1) * k / steps, y1 + (y2 - y1) * k / steps
                    land[min(GH - 1, max(0, int(y + 90))) * GW + int(x + 180) % GW] = 1
    WATER.clear()
    WATER.extend(not v for v in land)


def _point(i):
    return (i % GW - 179.5, i // GW - 89.5)


def _around(i):
    x, y = i % GW, i // GW
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if (dx or dy) and 0 <= y + dy < GH:
                yield (y + dy) * GW + (x + dx) % GW   # دور زدن از خط ۱۸۰ درجه


def _is_water(lon, lat):
    return WATER[min(GH - 1, max(0, int(lat + 90))) * GW + int(lon + 180) % GW]


def clear_line(a, b, skip=1.2):
    """آیا پاره‌خط a تا b (جز نزدیکی دو سرش) فقط از آب می‌گذرد؟"""
    total = angle(a, b)
    for k in range(1, int(total / 0.25)):
        f = k * 0.25 / total
        if k * 0.25 < skip or total - k * 0.25 < skip:
            continue
        lon = a[0] + ((b[0] - a[0] + 180) % 360 - 180) * f
        if not _is_water(lon, a[1] + (b[1] - a[1]) * f):
            return False
    return True


def _water_near(lon, lat, reach=6):
    """نزدیک‌ترین خانه آبی که از نقطه ساحلی، مستقیم و بدون عبور از خشکی دیده شود."""
    x, y = int((lon + 180) % 360), min(GH - 1, max(0, int(lat + 90)))
    cands = [((y + dy) * GW + (x + dx) % GW) for dy in range(-reach, reach + 1) for dx in range(-reach, reach + 1)
             if 0 <= y + dy < GH]
    cands = sorted((i for i in cands if WATER[i]), key=lambda i: angle((lon, lat), _point(i)))
    return next((i for i in cands[:40] if clear_line((lon, lat), _point(i))), None)


@functools.lru_cache(maxsize=2000)
def _water_path(start, goal):
    end = _point(goal)
    best, prev, queue = {start: 0}, {}, [(0, start)]
    while queue:
        _, i = heapq.heappop(queue)
        if i == goal:
            break
        for j in _around(i):
            if not WATER[j]:
                continue
            # حرکت مورب نباید از گوشه خشکی رد شود
            if not (WATER[i // GW * GW + j % GW] and WATER[j // GW * GW + i % GW]):
                continue
            p, q = _point(i), _point(j)
            cost = best[i] + math.hypot(((q[0] - p[0] + 180) % 360 - 180) * math.cos(math.radians(p[1])), q[1] - p[1])
            if cost < best.get(j, 1e9):
                best[j], prev[j] = cost, i
                heapq.heappush(queue, (cost + angle(q, end), j))
    if goal not in best:
        return None
    route = [goal]
    while route[-1] != start:
        route.append(prev[route[-1]])
    cells = route[::-1]
    # فقط نقاطی که مسیر در آن‌ها می‌پیچد نگه داشته می‌شوند
    keep = [c for k, c in enumerate(cells) if k in (0, len(cells) - 1) or c - cells[k - 1] != cells[k + 1] - c]
    return tuple(_point(c) for c in keep)


def sea_route(a, b):
    """مسیری از a تا b که فقط از آب می‌گذرد (دو سر آن ساحل است). اگر نباشد None."""
    start, goal = _water_near(*a), _water_near(*b)
    path = None if start is None or goal is None else _water_path(start, goal)
    if not path:
        return None
    route = [list(a)] + [list(p) for p in path] + [list(b)]
    if not all(clear_line(p, q, 0.01) or k in (0, len(route) - 2) for k, (p, q) in enumerate(zip(route, route[1:]))):
        return None
    return route


def _grains(cell):
    """سرزمین را به حدود ۴۰ ذره هم‌اندازه تقسیم می‌کند."""
    main = max(SHAPES[cell], key=len)
    xs, ys = [p[0] for p in main], [p[1] for p in main]
    step = max(0.3, math.sqrt((max(xs) - min(xs)) * (max(ys) - min(ys)) / 60))
    while True:
        pts = []
        for ring in SHAPES[cell]:
            rx, ry = [p[0] for p in ring], [p[1] for p in ring]
            y = min(ry) + step / 2
            while y < max(ry):
                x = min(rx) + step / 2
                while x < max(rx):
                    if in_ring(x, y, ring):
                        pts.append((round(x, 2), round(y, 2)))
                    x += step
                y += step
        if len(pts) >= 8 or step < 0.05:
            break
        step /= 2
    return pts or [TILES[cell]], step


def load(data):
    _water_path.cache_clear()
    for group in (SHAPES, TILES, NEAR, COAST, SHORE):
        group.clear()
    points = []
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
        SHAPES.append(rings)
        TILES.append((round(math.degrees(math.atan2(x, z)), 2), round(math.degrees(math.atan2(y, math.hypot(x, z))), 2)))
        points.append({p for r in rings for p in r})
    if len(SHAPES) < 2:
        raise ValueError("فایل نقشه معتبر نیست")
    ids = range(len(SHAPES))
    for group in (POINTS, RADIUS, WEIGHT):
        group.clear()
    for i in ids:
        pts, step = _grains(i)
        POINTS.append(pts)
        RADIUS.append(round(step * 0.8, 3))
        WEIGHT.append(len(pts) * step * step * math.cos(math.radians(TILES[i][1])))
    NEAR.extend({j for j in ids if j != i and points[i] & points[j]} for i in ids)
    _rasterize()
    for i in ids:
        shore = []
        for ring in SHAPES[i]:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                steps = max(1, int(math.hypot(x2 - x1, y2 - y1)))
                for k in range(steps):
                    p = (round(x1 + (x2 - x1) * k / steps, 2), round(y1 + (y2 - y1) * k / steps, 2))
                    if _water_near(*p, reach=1) is not None:
                        shore.append(p)
        SHORE.append(shore)
        COAST.append(bool(shore))


def download():
    req = urllib.request.Request(URL, headers={"User-Agent": "khatoneshan-game"})
    with urllib.request.urlopen(req, timeout=60) as r:
        load(json.load(r))
    print(f"map loaded: {len(SHAPES)} territories")
