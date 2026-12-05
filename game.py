"""قوانین بازی «خط‌ونشان». بدون وابستگی خارجی."""
import math

from world import COAST, NEAR, TILES, vec

VERSION = 6

# ---------- تنظیمات (زمان‌ها به ثانیه) ----------
TICK = 5                    # هر چند ثانیه سرباز و پول تولید شود
ROUND = 3                   # فاصله دورهای نبرد
SHIELD = 90                 # سپر تازه‌وارد
START_MONEY = 600
SOLDIERS_PER_LAND, SOLDIERS_PER_CITY = 8, 15
CAP_PER_LAND, CAP_PER_CITY = 500, 500
INCOME_PER_LAND = 5
FACTORY_GOODS = 10
LOCAL_DEMAND, CITY_DEMAND, ALLY_DEMAND = 3, 6, 5
HOME_PRICE, EXPORT_PRICE = 3, 5
SLOTS = 3                   # حداکثر زیرساخت در هر سرزمین
BUILDINGS = {"factory": 300, "city": 500, "port": 800, "defense": 1200, "airbase": 1500, "silo": 2500}
ATTACKS = {"land": (0, 20), "sea": (200, 45), "air": (300, 25)}   # هزینه، زمان رسیدن
STRIKES = {"missile": (800, 15), "nuke": (3000, 30)}
AIR_CAPACITY = 200
NEUTRAL_GARRISON = 60
MILITIA = 20                # مدافعان محلی هر سرزمین
DEFENSE_RELOAD = 60


class GameError(Exception):
    pass


def new_state():
    return {"v": VERSION, "players": {}, "cells": {}, "buildings": {}, "marches": [], "battles": [],
            "offers": [], "friends": [], "reload": {}}


def cells_of(s, uid):
    return [int(c) for c, o in s["cells"].items() if o == uid]


def pair(a, b):
    return "|".join(sorted((a, b)))


def player(s, uid):
    if uid not in s["players"]:
        raise GameError("اول وارد بازی شو")
    return s["players"][uid]


def has(s, cell, kind):
    return kind in s["buildings"].get(str(cell), [])


def count(s, uid, kind):
    return sum(has(s, c, kind) for c in cells_of(s, uid))


def tell(s, uid, text):
    if uid in s["players"]:
        s["players"][uid]["inbox"].append(text)


def announce(s, text):
    for uid in s["players"]:
        tell(s, uid, text)


def check_cell(cell):
    if not 0 <= cell < len(TILES):
        raise GameError("سرزمین نامعتبر")


def join(s, uid, name, cell, now):
    if uid in s["players"] and cells_of(s, uid):
        raise GameError("تو الان در بازی هستی")
    if any(m["from"] == uid for m in s["marches"] + s["battles"]):
        raise GameError("صبر کن عملیات قبلی تمام شود")
    name = " ".join(str(name).split())[:20]
    if len(name) < 2:
        raise GameError("برای کشورت یک نام بنویس")
    if any(p["name"] == name for i, p in s["players"].items() if i != uid):
        raise GameError("این نام گرفته شده")
    check_cell(cell)
    if str(cell) in s["cells"] or any(b["cell"] == cell for b in s["battles"]):
        raise GameError("این سرزمین دیگر آزاد نیست")
    log = s["players"].get(uid, {}).get("log", [])
    s["cells"][str(cell)] = uid
    s["players"][uid] = {"name": name, "money": START_MONEY, "soldiers": 0, "shield": now + SHIELD,
                         "updated": now, "inbox": [], "log": log}


def economy(s, uid):
    """درآمد و رشد در هر تیک."""
    lands = cells_of(s, uid)
    cities, factories = count(s, uid, "city"), count(s, uid, "factory")
    goods = factories * FACTORY_GOODS
    home = min(goods, (LOCAL_DEMAND + cities * CITY_DEMAND) if lands else 0)
    allies = sum(uid in k.split("|") for k in s["friends"])
    export = min(goods - home, allies * ALLY_DEMAND * (2 if count(s, uid, "port") else 1))
    return {"goods": goods, "home": home, "export": export,
            "income": len(lands) * INCOME_PER_LAND + home * HOME_PRICE + export * EXPORT_PRICE,
            "growth": len(lands) * SOLDIERS_PER_LAND + cities * SOLDIERS_PER_CITY,
            "cap": len(lands) * CAP_PER_LAND + cities * CAP_PER_CITY}


def produce(s, uid, now):
    p = player(s, uid)
    ticks = int((now - p["updated"]) // TICK)
    if ticks <= 0:
        return
    e = economy(s, uid)
    p["money"] += e["income"] * ticks
    p["soldiers"] = max(p["soldiers"], min(p["soldiers"] + e["growth"] * ticks, e["cap"]))
    p["updated"] += ticks * TICK


def produce_all(s, now):
    for uid in s["players"]:
        produce(s, uid, now)


def pay(p, cost):
    if p["money"] < cost:
        raise GameError(f"پول کافی نیست؛ لازم است {cost}")
    p["money"] -= cost


def build(s, uid, cell, kind, now):
    p = player(s, uid)
    if kind not in BUILDINGS or s["cells"].get(str(cell)) != uid:
        raise GameError("فقط در خاک خودت می‌توانی بسازی")
    items = s["buildings"].get(str(cell), [])
    if kind in items:
        raise GameError("این زیرساخت را اینجا داری")
    if len(items) >= SLOTS:
        raise GameError("ظرفیت این سرزمین پر است")
    if kind == "port" and not COAST[cell]:
        raise GameError("بندر فقط در سرزمین ساحلی")
    pay(p, BUILDINGS[kind])
    s["buildings"][str(cell)] = items + [kind]


def friendly_fire(s, uid, owner, now):
    """حمله به بازیکن دیگر: بررسی سپر، و اگر دوست باشد خیانت است."""
    if not owner:
        return
    if s["players"][owner]["shield"] > now:
        raise GameError("این کشور هنوز سپر دارد")


def betray(s, uid, owner):
    if not owner:
        return
    s["players"][uid]["shield"] = 0
    key = pair(uid, owner)
    if key in s["friends"]:
        s["friends"].remove(key)
        announce(s, f"خیانت! {s['players'][uid]['name']} پیمان دوستی با {s['players'][owner]['name']} را زیر پا گذاشت.")
    s["offers"] = [o for o in s["offers"] if set(o) != {uid, owner}]


def source(s, uid, cell, kind):
    """مبدأ عملیات را برمی‌گرداند."""
    mine = cells_of(s, uid)
    if kind == "land":
        src = next((c for c in NEAR[cell] if c in mine), None)
        if src is None:
            raise GameError("حمله زمینی فقط به همسایه")
        return src
    need, label = {"sea": ("port", "بندر"), "air": ("airbase", "پایگاه هوایی")}.get(kind, ("silo", "سکوی موشک"))
    if kind == "sea" and not COAST[cell]:
        raise GameError("این سرزمین ساحل ندارد")
    bases = [c for c in mine if has(s, c, need)]
    if not bases:
        raise GameError(f"اول {label} بساز")
    target = vec(*TILES[cell])
    return min(bases, key=lambda c: math.dist(vec(*TILES[c]), target))


def attack(s, uid, cell, n, kind, now):
    p = player(s, uid)
    check_cell(cell)
    if kind not in ATTACKS:
        raise GameError("نوع حمله نامعتبر")
    owner = s["cells"].get(str(cell))
    if owner == uid:
        raise GameError("این سرزمین مال خودت است")
    src = source(s, uid, cell, kind)
    if n <= 0 or n > p["soldiers"]:
        raise GameError("سرباز کافی نداری")
    if kind == "air" and n > AIR_CAPACITY:
        raise GameError(f"هر پرواز حداکثر {AIR_CAPACITY} سرباز")
    friendly_fire(s, uid, owner, now)
    cost, travel = ATTACKS[kind]
    pay(p, cost)
    betray(s, uid, owner)
    p["soldiers"] -= n
    s["marches"].append({"from": uid, "src": src, "cell": cell, "n": n, "kind": kind, "travel": travel, "at": now + travel})
    tell(s, owner, f"هشدار: نیروهای {p['name']} به سمت خاک تو حرکت کردند.")


def strike(s, uid, cell, kind, now):
    p = player(s, uid)
    check_cell(cell)
    owner = s["cells"].get(str(cell))
    if kind not in STRIKES or not owner or owner == uid:
        raise GameError("هدف باید خاک بازیکن دیگر باشد")
    src = source(s, uid, cell, kind)
    friendly_fire(s, uid, owner, now)
    cost, travel = STRIKES[kind]
    pay(p, cost)
    betray(s, uid, owner)
    s["marches"].append({"from": uid, "src": src, "cell": cell, "n": 0, "kind": kind, "travel": travel, "at": now + travel})
    if kind == "nuke":
        announce(s, f"آژیر خطر: {p['name']} بمب به سمت {s['players'][owner]['name']} پرتاب کرد.")
    else:
        tell(s, owner, f"هشدار: موشک {p['name']} در راه است.")


def battle_at(s, cell):
    return next((b for b in s["battles"] if b["cell"] == cell), None)


def reinforce(s, uid, cell, n, now):
    p, b = player(s, uid), battle_at(s, cell)
    if not b or uid not in (b["from"], b["owner"]):
        raise GameError("اینجا نبردی نداری")
    if n <= 0 or n > p["soldiers"]:
        raise GameError("سرباز کافی نداری")
    p["soldiers"] -= n
    b["a" if uid == b["from"] else "d"] += n


def retreat(s, uid, cell, now):
    p, b = player(s, uid), battle_at(s, cell)
    if not b or b["from"] != uid:
        raise GameError("حمله‌ای برای عقب‌نشینی نداری")
    p["soldiers"] += int(b["a"] * 0.8)
    end_defense(s, b)
    s["battles"].remove(b)


def end_defense(s, b):
    if b["owner"] in s["players"]:
        s["players"][b["owner"]]["soldiers"] += max(0, b["d"] - MILITIA)


def arrive(s, m, now):
    uid, cell = m["from"], m["cell"]
    owner = s["cells"].get(str(cell))
    p = s["players"][uid]
    if m["kind"] in STRIKES:
        if not owner or owner == uid:
            return
        victim = s["players"][owner]
        if m["kind"] == "missile" and has(s, cell, "defense") and s["reload"].get(str(cell), 0) <= now:
            s["reload"][str(cell)] = now + DEFENSE_RELOAD
            tell(s, owner, "پدافند تو موشک را رهگیری کرد.")
            tell(s, uid, "پدافند دشمن موشک تو را زد.")
            return
        share = victim["soldiers"] // max(1, len(cells_of(s, owner)))
        loss = min(victim["soldiers"], share * (2 if m["kind"] == "nuke" else 1))
        victim["soldiers"] -= loss
        gone = len(s["buildings"].pop(str(cell), []))
        battle = battle_at(s, cell)
        if battle and m["kind"] == "nuke":
            battle["d"] //= 2
        text = f"{'بمب' if m['kind'] == 'nuke' else 'موشک'} به هدف خورد: {gone} زیرساخت و {loss} سرباز نابود شد."
        tell(s, owner, text)
        tell(s, uid, text)
        return
    if owner == uid:
        p["soldiers"] += m["n"]
        return
    battle = battle_at(s, cell)
    if battle:
        if battle["from"] == uid:
            battle["a"] += m["n"]
        else:
            p["soldiers"] += m["n"]
            tell(s, uid, "آنجا نبرد دیگری در جریان بود؛ نیروها برگشتند.")
        return
    if owner:
        d = s["players"][owner]
        take = min(d["soldiers"], max(50, d["soldiers"] // max(1, len(cells_of(s, owner)))))
        d["soldiers"] -= take
        garrison = take + MILITIA
        tell(s, owner, "نبرد در خاک تو شروع شد. وارد بازی شو و نیروی کمکی بفرست.")
    else:
        garrison = NEUTRAL_GARRISON
    s["battles"].append({"from": uid, "owner": owner, "src": m["src"], "cell": cell, "a": m["n"], "d": garrison,
                         "next": now + ROUND})


def fight(s, b, now):
    """یک دور نبرد. مدافع کمی برتری دارد."""
    hit_d = max(8, math.ceil(b["a"] * 0.16))
    hit_a = max(8, math.ceil(b["d"] * 0.18))
    b["a"], b["d"] = max(0, b["a"] - hit_a), max(0, b["d"] - hit_d)
    b["next"] = now + ROUND
    if b["a"] and b["d"]:
        return
    s["battles"].remove(b)
    uid, owner, key = b["from"], b["owner"], str(b["cell"])
    if b["a"] > 0:
        s["cells"][key] = uid
        s["players"][uid]["soldiers"] += b["a"]
        tell(s, uid, "پیروزی! یک سرزمین تازه فتح کردی.")
        tell(s, owner, f"{s['players'][uid]['name']} یک سرزمین تو را فتح کرد.")
    else:
        end_defense(s, b)
        tell(s, uid, "حمله شکست خورد.")
        tell(s, owner, "دفاع موفق بود و دشمن عقب رانده شد.")


def resolve(s, now):
    """رویدادها را به ترتیب زمان اجرا می‌کند."""
    while True:
        events = [(m["at"], 0, i) for i, m in enumerate(s["marches"]) if m["at"] <= now]
        events += [(b["next"], 1, i) for i, b in enumerate(s["battles"]) if b["next"] <= now]
        if not events:
            return
        at, kind, i = min(events)
        produce_all(s, at)
        if kind == 0:
            arrive(s, s["marches"].pop(i), at)
        else:
            fight(s, s["battles"][i], at)


def befriend(s, uid, other, now):
    p = player(s, uid)
    if other == uid or other not in s["players"]:
        raise GameError("کشور نامعتبر")
    if pair(uid, other) in s["friends"]:
        raise GameError("همین حالا دوست هستید")
    if [other, uid] in s["offers"]:
        s["offers"].remove([other, uid])
        s["friends"].append(pair(uid, other))
        tell(s, other, f"{p['name']} پیمان دوستی را پذیرفت. صادرات بین شما فعال شد.")
    elif [uid, other] not in s["offers"]:
        s["offers"].append([uid, other])
        tell(s, other, f"{p['name']} پیشنهاد دوستی داد.")


def unfriend(s, uid, other, now):
    key = pair(uid, other)
    if key not in s["friends"]:
        raise GameError("پیمانی وجود ندارد")
    s["friends"].remove(key)
    tell(s, other, f"{player(s, uid)['name']} پیمان دوستی را لغو کرد.")


def view(s, uid, now):
    me = s["players"].get(uid)
    mine = cells_of(s, uid)
    alive = bool(mine) or any(m["from"] == uid for m in s["marches"] + s["battles"])
    sizes = {i: len(cells_of(s, i)) for i in s["players"]}
    near = {n for c in mine for n in NEAR[c]}
    return {
        "me": uid,
        "my": {"name": me["name"], "money": me["money"], "soldiers": me["soldiers"], **economy(s, uid),
               "lands": len(mine), "percent": round(100 * len(mine) / len(TILES), 1),
               "rank": 1 + sum(v > len(mine) for v in sizes.values()),
               "has": {k: count(s, uid, k) for k in BUILDINGS}} if me and alive else None,
        "rules": {"buildings": BUILDINGS, "attacks": {k: v[0] for k, v in ATTACKS.items()},
                  "strikes": {k: v[0] for k, v in STRIKES.items()}, "slots": SLOTS, "tick": TICK, "air": AIR_CAPACITY},
        "cells": [{"id": c, "lon": lon, "lat": lat, "owner": s["cells"].get(str(c)), "coast": COAST[c],
                   "near": c in near, "b": s["buildings"].get(str(c), [])} for c, (lon, lat) in enumerate(TILES)],
        "marches": [{**{k: m[k] for k in ("src", "cell", "n", "kind", "travel")}, "mine": m["from"] == uid,
                     "left": max(0, m["at"] - now)} for m in s["marches"]
                    if m["from"] == uid or s["cells"].get(str(m["cell"])) == uid or m["kind"] in STRIKES],
        "battles": [{"cell": b["cell"], "src": b["src"], "a": b["a"], "d": b["d"],
                     "side": "a" if b["from"] == uid else "d" if b["owner"] == uid else None} for b in s["battles"]],
        "players": {i: {"name": p["name"], "size": sizes[i], "percent": round(100 * sizes[i] / len(TILES), 1),
                        "shield": p["shield"] > now, "friend": pair(uid, i) in s["friends"],
                        "offered": [i, uid] in s["offers"]} for i, p in s["players"].items() if sizes[i]},
        "log": [[int(now - t), text] for t, text in reversed(me.get("log", []))] if me else [],
    }
