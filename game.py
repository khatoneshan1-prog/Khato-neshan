"""قوانین بازی «مرز». بدون وابستگی خارجی."""
from world import NEAR, TILES, vec

VERSION = 5
FACTORY_COST = (200, 200)     # غذا، آهن
BOMB_COST = (800, 800)
BOMB_FACTORIES = 3
HOUR = 3600
# سرعت بازی (ثانیه)
TICK = 10                   # هر چند ثانیه سرباز و منابع تولید شود
SHIELD = 3 * 60
TRAVEL = 30                 # زمان رسیدن ارتش
PEACE_COOLDOWN = 30        # بعد از لغو صلح
NEUTRAL_DEFENSE = 30
SOLDIERS_PER_LAND = 10       # سرباز خودکار در ساعت، برای هر سرزمین
ARMY_CAP_PER_LAND = 500      # سقف ارتش


class GameError(Exception):
    pass


def new_state():
    return {"v": VERSION, "factories": [], "players": {}, "cells": {}, "marches": [], "offers": [], "peace": [], "cooldown": {}}


def neighbors(c):
    return NEAR[c]


def resource(c):
    return "food" if c % 2 == 0 else "iron"


def cells_of(s, uid):
    return [int(c) for c, o in s["cells"].items() if o == uid]


def pair(a, b):
    return "|".join(sorted((a, b)))


def player(s, uid):
    if uid not in s["players"]:
        raise GameError("اول وارد بازی شو")
    return s["players"][uid]


def join(s, uid, name, now):
    if uid in s["players"] and cells_of(s, uid):
        return
    if any(m["from"] == uid for m in s["marches"]):
        raise GameError("صبر کن ارتشت برسد")
    free = [c for c in range(len(TILES)) if str(c) not in s["cells"]]
    if not free:
        raise GameError("نقشه پر است")
    # دورترین سرزمین آزاد از بقیه
    taken = [vec(*TILES[int(c)]) for c in s["cells"]]
    cell = max(free, key=lambda c: min((sum((a - b) ** 2 for a, b in zip(vec(*TILES[c]), t)) for t in taken), default=len(NEAR[c])))
    s["cells"][str(cell)] = uid
    s["players"][uid] = {"name": name[:24], "food": 200, "iron": 200, "soldiers": 100,
                         "shield": now + SHIELD, "updated": now, "inbox": []}


def produce(s, uid, now):
    p = player(s, uid)
    hours = int((now - p["updated"]) // TICK)
    if hours <= 0:
        return
    for c in cells_of(s, uid):
        p[resource(c)] += (30 if c in s["factories"] else 10) * hours
    lands = len(cells_of(s, uid))
    grown = min(p["soldiers"] + SOLDIERS_PER_LAND * lands * hours, ARMY_CAP_PER_LAND * lands)
    p["soldiers"] = max(p["soldiers"], grown)
    p["updated"] += hours * TICK


def attack(s, uid, cell, n, now):
    p = player(s, uid)
    if not 0 <= cell < len(TILES):
        raise GameError("خانه نامعتبر")
    owner = s["cells"].get(str(cell))
    if owner == uid:
        raise GameError("این خانه مال خودت است")
    src = next((x for x in neighbors(cell) if s["cells"].get(str(x)) == uid), None)
    if src is None:
        raise GameError("فقط به همسایه می‌توانی حمله کنی")
    if n <= 0 or n > p["soldiers"]:
        raise GameError("سرباز کافی نداری")
    if owner:
        if s["players"][owner]["shield"] > now:
            raise GameError("این کشور سپر دارد")
        if pair(uid, owner) in s["peace"]:
            raise GameError("با این کشور در صلح هستی")
        if s["cooldown"].get(pair(uid, owner), 0) > now:
            raise GameError("تازه صلح لغو شده؛ کمی صبر کن")
        p["shield"] = 0  # حمله‌کننده سپرش را از دست می‌دهد
        s["players"][owner]["inbox"].append(f"{p['name']} به سمت کشورت لشکر فرستاد!")
    p["soldiers"] -= n
    s["marches"].append({"from": uid, "src": src, "cell": cell, "n": n, "at": now + TRAVEL})


def resolve(s, now):
    for m in sorted([m for m in s["marches"] if m["at"] <= now], key=lambda m: m["at"]):
        s["marches"].remove(m)
        uid, key = m["from"], str(m["cell"])
        a, owner = s["players"][uid], s["cells"].get(key)
        # اگر در راه صلح شده یا خانه مال خودی شده، ارتش برمی‌گردد
        if owner == uid or (owner and pair(uid, owner) in s["peace"]):
            a["soldiers"] += m["n"]
            continue
        if owner:
            produce(s, owner, m["at"])
        produce(s, uid, m["at"])
        d = s["players"][owner] if owner else None
        power = int(d["soldiers"] * 1.2) if d else NEUTRAL_DEFENSE
        if m["n"] > power:
            s["cells"][key] = uid
            a["soldiers"] += m["n"] - power
            if d:
                d["soldiers"] //= 2
                d["inbox"].append(f"{a['name']} یک خانه از تو گرفت.")
            a["inbox"].append("پیروز شدی و یک خانه گرفتی!")
        else:
            if d:
                d["soldiers"] = max(0, d["soldiers"] - int(m["n"] / 1.2))
                d["inbox"].append(f"حمله {a['name']} را دفع کردی.")
            a["inbox"].append("حمله‌ات شکست خورد.")


def offer_peace(s, uid, other, now):
    player(s, uid)
    if other == uid or other not in s["players"]:
        raise GameError("کشور نامعتبر")
    if pair(uid, other) in s["peace"]:
        raise GameError("الان هم در صلح هستید")
    if [other, uid] in s["offers"]:  # طرف مقابل قبلاً پیشنهاد داده: قبول
        s["offers"].remove([other, uid])
        s["peace"].append(pair(uid, other))
        s["players"][other]["inbox"].append(f"{s['players'][uid]['name']} صلح را پذیرفت.")
    elif [uid, other] not in s["offers"]:
        s["offers"].append([uid, other])
        s["players"][other]["inbox"].append(f"{s['players'][uid]['name']} پیشنهاد صلح داد.")


def break_peace(s, uid, other, now):
    key = pair(uid, other)
    if key not in s["peace"]:
        raise GameError("صلحی وجود ندارد")
    s["peace"].remove(key)
    s["cooldown"][key] = now + PEACE_COOLDOWN
    s["players"][other]["inbox"].append(f"{player(s, uid)['name']} صلح را شکست!")


def pay(p, cost):
    if p["food"] < cost[0] or p["iron"] < cost[1]:
        raise GameError(f"لازم است: {cost[0]} غذا و {cost[1]} آهن")
    p["food"] -= cost[0]
    p["iron"] -= cost[1]


def build_factory(s, uid, cell, now):
    produce(s, uid, now)
    if s["cells"].get(str(cell)) != uid:
        raise GameError("کارخانه فقط در خاک خودت")
    if cell in s["factories"]:
        raise GameError("اینجا کارخانه داری")
    pay(player(s, uid), FACTORY_COST)
    s["factories"].append(cell)


def bomb(s, uid, cell, now):
    produce(s, uid, now)
    p, owner = player(s, uid), s["cells"].get(str(cell))
    if not owner or owner == uid:
        raise GameError("هدف باید خاک دشمن باشد")
    if sum(c in s["factories"] for c in cells_of(s, uid)) < BOMB_FACTORIES:
        raise GameError(f"برای بمب {BOMB_FACTORIES} کارخانه لازم است")
    if s["players"][owner]["shield"] > now:
        raise GameError("این کشور سپر دارد")
    if pair(uid, owner) in s["peace"] or s["cooldown"].get(pair(uid, owner), 0) > now:
        raise GameError("فعلاً نمی‌توانی به این کشور حمله کنی")
    pay(p, BOMB_COST)
    p["shield"] = 0
    d = s["players"][owner]
    d["soldiers"] //= 2
    if cell in s["factories"]:
        s["factories"].remove(cell)
    for q in s["players"].values():
        q["inbox"].append(f"{p['name']} کشور {d['name']} را بمباران کرد!")


def view(s, uid, now):
    me = s["players"].get(uid)
    return {
        "me": uid,
        "my": {k: me[k] for k in ("food", "iron", "soldiers")} if me else None,
        "stats": {"lands": len(cells_of(s, uid)), "factories": sum(c in s["factories"] for c in cells_of(s, uid)),
                  "soldier_rate": SOLDIERS_PER_LAND * len(cells_of(s, uid)),
                  "army_cap": ARMY_CAP_PER_LAND * len(cells_of(s, uid)),
                  **{r + "_rate": sum(30 if c in s["factories"] else 10 for c in cells_of(s, uid) if resource(c) == r)
                     for r in ("food", "iron")},
                  "shield": max(0, int(me["shield"] - now))} if me else None,
        "rules": {"travel": TRAVEL, "factory": FACTORY_COST, "bomb": BOMB_COST, "bomb_factories": BOMB_FACTORIES},
        "log": [[int(now - t), text] for t, text in reversed(me.get("log", []))] if me else [],
        "cells": [{"id": c, "lon": lon, "lat": lat, "res": resource(c), "owner": s["cells"].get(str(c)),
                   "factory": c in s["factories"], "near": c in {n for m in cells_of(s, uid) for n in NEAR[m]}}
                  for c, (lon, lat) in enumerate(TILES)],
        "marches": [{"cell": m["cell"], "src": m.get("src", m["cell"]), "n": m["n"], "mine": m["from"] == uid, "left": max(0, int(m["at"] - now))}
                    for m in s["marches"] if m["from"] == uid or s["cells"].get(str(m["cell"])) == uid],
        "players": {i: {"name": p["name"], "shield": p["shield"] > now, "peace": pair(uid, i) in s["peace"],
                        "offered": [i, uid] in s["offers"], "size": len(cells_of(s, i))} for i, p in s["players"].items()},
    }
