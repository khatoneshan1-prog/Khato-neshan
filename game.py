"""قوانین بازی «مرز». بدون وابستگی خارجی."""
W, H = 8, 7                 # ۵۶ خانه
HOUR = 3600
SHIELD = 48 * HOUR
TRAVEL = HOUR               # زمان رسیدن ارتش
PEACE_COOLDOWN = HOUR       # بعد از لغو صلح
NEUTRAL_DEFENSE = 3


class GameError(Exception):
    pass


def new_state():
    return {"players": {}, "cells": {}, "marches": [], "offers": [], "peace": [], "cooldown": {}}


def neighbors(c):
    x, y = c % W, c // W
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if 0 <= x + dx < W and 0 <= y + dy < H:
            yield (y + dy) * W + x + dx


def resource(c):
    return "food" if (c % W + c // W) % 2 == 0 else "iron"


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
    free = [c for c in range(W * H) if str(c) not in s["cells"]]
    if not free:
        raise GameError("نقشه پر است")
    # دورترین خانه آزاد از بقیه
    taken = [int(c) for c in s["cells"]]
    cell = max(free, key=lambda c: min((abs(c % W - t % W) + abs(c // W - t // W) for t in taken), default=0))
    s["cells"][str(cell)] = uid
    s["players"][uid] = {"name": name[:24], "food": 40, "iron": 20, "soldiers": 10,
                         "shield": now + SHIELD, "updated": now, "inbox": []}


def produce(s, uid, now):
    p = player(s, uid)
    hours = int((now - p["updated"]) // HOUR)
    if hours <= 0:
        return
    for c in cells_of(s, uid):
        p[resource(c)] += 5 * hours
    p["updated"] += hours * HOUR


def recruit(s, uid, n, now):
    produce(s, uid, now)
    p = player(s, uid)
    if n <= 0 or not cells_of(s, uid):
        raise GameError("درخواست نامعتبر")
    if p["food"] < 2 * n or p["iron"] < n:
        raise GameError("منابع کافی نیست")
    p["food"] -= 2 * n
    p["iron"] -= n
    p["soldiers"] += n


def attack(s, uid, cell, n, now):
    p = player(s, uid)
    if not 0 <= cell < W * H:
        raise GameError("خانه نامعتبر")
    owner = s["cells"].get(str(cell))
    if owner == uid:
        raise GameError("این خانه مال خودت است")
    if not any(s["cells"].get(str(x)) == uid for x in neighbors(cell)):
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
        s["players"][owner]["inbox"].append(f"⚔️ {p['name']} به سمت کشورت لشکر فرستاد!")
    p["soldiers"] -= n
    s["marches"].append({"from": uid, "cell": cell, "n": n, "at": now + TRAVEL})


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
                d["inbox"].append(f"💥 {a['name']} یک خانه از تو گرفت.")
            a["inbox"].append("🏴 پیروز شدی و یک خانه گرفتی!")
        else:
            if d:
                d["soldiers"] = max(0, d["soldiers"] - int(m["n"] / 1.2))
                d["inbox"].append(f"🛡 حمله {a['name']} را دفع کردی.")
            a["inbox"].append("☠️ حمله‌ات شکست خورد.")


def offer_peace(s, uid, other, now):
    player(s, uid)
    if other == uid or other not in s["players"]:
        raise GameError("کشور نامعتبر")
    if pair(uid, other) in s["peace"]:
        raise GameError("الان هم در صلح هستید")
    if [other, uid] in s["offers"]:  # طرف مقابل قبلاً پیشنهاد داده: قبول
        s["offers"].remove([other, uid])
        s["peace"].append(pair(uid, other))
        s["players"][other]["inbox"].append(f"🤝 {s['players'][uid]['name']} صلح را پذیرفت.")
    elif [uid, other] not in s["offers"]:
        s["offers"].append([uid, other])
        s["players"][other]["inbox"].append(f"🕊 {s['players'][uid]['name']} پیشنهاد صلح داد.")


def break_peace(s, uid, other, now):
    key = pair(uid, other)
    if key not in s["peace"]:
        raise GameError("صلحی وجود ندارد")
    s["peace"].remove(key)
    s["cooldown"][key] = now + PEACE_COOLDOWN
    s["players"][other]["inbox"].append(f"💔 {player(s, uid)['name']} صلح را شکست!")


def view(s, uid, now):
    me = s["players"].get(uid)
    return {
        "w": W, "h": H, "me": uid,
        "my": {k: me[k] for k in ("food", "iron", "soldiers")} if me else None,
        "cells": [{"id": c, "res": resource(c), "owner": s["cells"].get(str(c))} for c in range(W * H)],
        "players": {i: {"name": p["name"], "shield": p["shield"] > now, "peace": pair(uid, i) in s["peace"],
                        "offered": [i, uid] in s["offers"]} for i, p in s["players"].items()},
    }
