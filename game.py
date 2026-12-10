"""قوانین بازی «خط‌ونشان». بدون وابستگی خارجی. پول بر حسب میلیون دلار است."""
import functools
import math
import random

from world import COAST, NEAR, POINTS, RADIUS, SHORE, TILES, WEIGHT, angle, contains, sea_route

VERSION = 7

# ---------- تنظیمات (زمان‌ها به ثانیه) ----------
JOIN_WINDOW = 60            # مهلت ورود به مسابقه سریع
# حالت‌ها: (طول مسابقه، ضریب کندی). همه زمان‌های پایین در ضریب ضرب می‌شوند.
SPEED = {"solo": (15 * 60, 1.0),         # تمرین با ربات
         "quick": (15 * 60, 1.0),        # آنلاین سریع، بدون جایزه
         "friend": (15 * 60, 1.0),       # بازی خصوصی با دوست، بقیه ربات
         "online": (24 * 3600, 5)}      # آنلاین ۲۴ ساعته جایزه‌دار
TICK = 3                    # تولید سرباز و پول
ROUND = 1                   # دور نبرد
SHIELD = 45
START_MONEY = 5000
SOLDIERS_PER_LAND, SOLDIERS_PER_BARRACKS = 15, 40
CAP_PER_LAND, CAP_PER_BARRACKS = 800, 1000
INCOME_PER_LAND = 40
FACTORY_GOODS = 10
LOCAL_DEMAND, CITY_DEMAND, ALLY_DEMAND = 3, 6, 5
HOME_PRICE, EXPORT_PRICE = 12, 18
SLOTS = 6                   # حداکثر زیرساخت در هر سرزمین
SPACING = 1.4               # حداقل فاصله دو ساختمان (درجه)
BUILDINGS = {"barracks": 1500, "factory": 2000, "city": 3000, "treasury": 3500, "port": 4000, "defense": 5000,
             "airbase": 8000, "silo": 12000}
MONEY_CAP, TREASURY_CAP, TREASURY_BONUS = 10000, 15000, 0.10    # سقف پول؛ هر خزانه سقف و درآمد را بالا می‌برد
INCOME_MULT = {"solo": 1.0, "quick": 1.0, "friend": 1.0, "online": 0.25}      # در مسابقه ۲۴ ساعته پول‌درآوردن سخت‌تر است
DEFENSE_RANGE = 5.0                                              # شعاع پدافند (درجه)
SCAR_SOLDIERS, SCAR_MONEY = 100, 500
ATTACKS = {"land": (0, 6), "sea": (1000, 12), "air": (1200, 8)}    # هزینه، زمان
STRIKES = {"missile": (3000, 6, 2.5), "nuke": (10000, 10, 7)}        # هزینه، زمان، شعاع انفجار
AIR_CAPACITY = 800
NEUTRAL_GARRISON = 250      # همهٔ سرزمین‌های آزاد، بزرگ و کوچک، یک‌اندازه مدافع دارند
PRESENCE = False             # نمایش آنلاین/آفلاین (با کلید پنل ادمین)
CLEAN_TIME = 25              # ثانیهٔ پاکسازی منطقهٔ سوخته توسط بیگانه
MILITIA = 50
BARRACKS_GUARD = 150
# سپر قابل خرید: (ثانیه، تعداد دفعات در هر مسابقه، قیمت به جم)
SHIELD_ITEM = {"solo": (180, 1, 0), "friend": (180, 1, 0), "quick": (180, 1, 5), "online": (7200, 1, 10)}
DEFENSE_RELOAD = 30
PRISONERS = 30              # درصد نیروی بازنده که به برنده می‌پیوندد
BOTS = 10
BOT_STEP = 2
TREASURE_EVERY, TREASURE = 90, 3000
BOT_NAMES = ["آرمان", "سینا", "مهسا", "Kian", "نیلوفر", "Arash", "پویا", "Sara_k", "رضا", "Milad", "هانیه", "امیرعلی", "Nima", "ستایش",
             "Parsa", "کامران", "Mehrdad", "یاسمن", "بردیا", "Shayan", "آیدا", "Farhad", "مانی", "Ramtin", "نگار", "Soheil",
             "دانیال", "Elham", "کیارش", "Tara", "مهرداد", "Ario", "ژاله", "Omid", "ساناز", "Hamed"]


import re as _re

_LONG_BAD = ["کصکش", "کسکش", "کسکیش", "جنده", "گایید", "گایدم", "گایدی", "گایدن", "گائید", "حرامزاده", "حرومزاده", "پفیوز", "دیوث", "کسشر", "کسخل", "کصخل",
             "کسمغز", "کصمغز", "بیناموس", "مادرجنده", "کونی", "کیری", "کیرم", "کیرخر", "کیرتو", "کونت", 
             "کوسکش", "کوسنن", "ننهجنده", "ننتو", "مادرتو", "مادرقحبه", "قحبه", "فاحشه", "خارکس", "کسمادر", "لاشی", "گوزو",
             "کونده", "کوصکش", "کسننه", "کسنن", "کصنن", "کیرمن", "خایمال", "ننهقحبه", "کسکن",
             "koskesh", "kosnanat", "kosenanat", "jende", "kiram", "kirkhar", "madarjende", "kharkos", "gayid", "kiri", "kose",
             "fuck", "shit", "bitch", "dick", "pussy", "cunt", "asshole", "nigg", "whore", "slut", "bastard", "porn", "motherf"]
_SHORT_BAD = {"کس", "کون", "کیر", "کص", "کوس", "عن", "گه", "سکس", "خایه", "ریدم", "ریدی", "تخمی", "kir", "kos", "kon", "fck", "wtf", "sex", "ass"}
_FIX = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه", "ڪ": "ک", "ی": "ی", "ئ": "ی", "ؤ": "و", "أ": "ا", "إ": "ا", "0": "o", "1": "i",
                      "3": "e", "4": "a", "5": "s", "@": "a", "$": "s", "!": "i", "*": "", "۰": "o", "۱": "ا"})


def profane(text):
    """فحش را حتی با فاصله، نقطه، نویسه‌های تکراری یا نویسه‌های شبیه (ک.یر، ک ی ر، کیییر، k1r) تشخیص می‌دهد."""
    t = str(text).lower().translate(_FIX)
    t = _re.sub(r"[\u200c\u200d\u064b-\u065f\u0640]", "", t)
    parts = [w for w in _re.split(r"[^a-z\u0600-\u06ff]+", t) if w]
    squeezed = _re.sub(r"(.)\1+", r"\1", "".join(parts))        # کیییر -> کیر
    words, run = set(), ""
    for w in parts:                   # حروف جداشده (ک ی ر / ک.یر) به هم می‌چسبند
        w1 = _re.sub(r"(.)\1+", r"\1", w)
        words.add(w1)
        if len(w) <= 2:
            run += w1
            words.add(run)
        else:
            run = ""
    return any(w in squeezed for w in _LONG_BAD) or bool(words & _SHORT_BAD)


def tehran_midnight(now):
    """نیمه‌شب بعدی به وقت تهران (UTC+3:30)."""
    return (int((now + 12600) // 86400) + 1) * 86400 - 12600


def schedule_nightly(s, now):
    """مسابقه ۲۴ ساعته از ۰۰:۰۰ تا ۲۴:۰۰ تهران است؛ پایان آن همان نیمه‌شب است."""
    s["end"] = s["day"] = tehran_midnight(now)
    s["next_bot"], s["next_treasure"] = now + BOT_STEP * pace(s), now + 20 * pace(s)


def money_text(m):
    """مقدار پول (میلیون دلار) به شکل خوانا: ۵ میلیارد، ۱٫۵ میلیارد، ۷۵۰ میلیون."""
    digits = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")
    if m >= 1000:
        return f"{m / 1000:g}".translate(digits) + " میلیارد"
    return f"{m:g}".translate(digits) + " میلیون"


class GameError(Exception):
    pass


class LateJoin(GameError):
    pass


def pace(s):
    return SPEED[s["mode"]][1]


def length(s):
    return SPEED[s["mode"]][0]


def new_state(mode="online"):
    return {"v": VERSION, "rules": 2, "mode": mode, "end": None, "winner": None, "players": {}, "cells": {}, "buildings": [],
            "marches": [], "battles": [], "parts": {}, "scars": [], "claims": {}, "offers": [], "friends": [], "reload": {}, "events": [], "seq": 0,
            "treasure": None, "next_bot": 0, "next_treasure": 0, "turn": 0}


def seq(s):
    s["seq"] += 1
    return s["seq"]


def cells_of(s, uid):
    return [int(c) for c, o in s["cells"].items() if o == uid]


def order(cell, entry):
    """ترتیب تصرف ذره‌ها: از نقطه ورود به داخل."""
    return _sorted(tuple(POINTS[cell]), tuple(entry))


@functools.lru_cache(maxsize=4000)
def _sorted(points, entry):
    """ترتیب پیشروی: فاصله از نقطه ورود، با زبانه‌های تصادفی تا مرز دایره‌ای نشود."""
    rnd = random.Random(int(entry[0] * 131 + entry[1] * 977))
    ph = [rnd.uniform(0, 6.283) for _ in range(3)]
    amp = [rnd.uniform(.25, .5), rnd.uniform(.15, .35), rnd.uniform(.1, .2)]
    cos = math.cos(math.radians(entry[1]))

    def key(p):
        b = math.atan2(p[1] - entry[1], (p[0] - entry[0]) * cos)
        w = 1 + amp[0] * math.sin(2 * b + ph[0]) + amp[1] * math.sin(3 * b + ph[1]) + amp[2] * math.sin(5 * b + ph[2])
        return angle(p, entry) / max(.35, w)
    return sorted(points, key=key)


@functools.lru_cache(maxsize=20000)
def _nearest(points, entry, spot):
    pts = _sorted(points, entry)
    return min(range(len(pts)), key=lambda i: angle(pts[i], spot))


def part_of(s, cell):
    return s.setdefault("parts", {}).get(str(cell))


def holder(s, cell, lon, lat):
    """مالک یک نقطه مشخص از سرزمین."""
    part = part_of(s, cell)
    if part:
        nearest = _nearest(tuple(POINTS[cell]), tuple(part["entry"]), (lon, lat))
        if nearest < part["k"]:
            return part["uid"]
    return s["cells"].get(str(cell))


def holds(s, uid):
    """سرزمین‌هایی که بازیکن در آن‌ها خاک دارد (کامل یا بخشی)."""
    partial = {int(c) for c, p in s.setdefault("parts", {}).items() if p["uid"] == uid}
    return sorted(set(cells_of(s, uid)) | partial)


def land(s, uid):
    """مساحت خاک بازیکن."""
    total = 0
    for c in holds(s, uid):
        part = part_of(s, c)
        share = part["k"] / len(POINTS[c]) if part else 0
        if s["cells"].get(str(c)) == uid:
            total += WEIGHT[c] * (1 - share)
        if part and part["uid"] == uid:
            total += WEIGHT[c] * share
    for sc in s.get("scars", []):   # منطقه سوخته از مساحت صاحب فعلی کم می‌شود
        if s["cells"].get(str(sc["cell"])) == uid:
            total -= WEIGHT[sc["cell"]] * scar_share(sc)
    return max(0, total + s.get("claims", {}).get(uid, 0))


def scar_share(sc):
    return min(.8, (sc["r"] / max(.8, RADIUS[sc["cell"]])) ** 2 * .8)


def percent(s, uid):
    return round(100 * land(s, uid) / sum(WEIGHT), 1)


def pair(a, b):
    return "|".join(sorted((a, b)))


def player(s, uid):
    if uid not in s["players"]:
        raise GameError("اول وارد بازی شو")
    return s["players"][uid]


def running(s, now):
    if s["end"] is None or s["winner"] is not None or now >= s["end"]:
        raise GameError("این مسابقه تمام شده است")


def buildings_in(s, cell, kind=None):
    return [b for b in s["buildings"] if b["cell"] == cell and kind in (None, b["kind"])]


def owned(s, uid, kind):
    return [b for b in s["buildings"] if b["kind"] == kind and holder(s, b["cell"], b["lon"], b["lat"]) == uid]


def sx(n):
    """مقیاس نمایشی سرباز (ده برابر) با K برای اعداد بزرگ."""
    v = round(n * 10)
    if v < 1000:
        return str(v)
    if v < 100000:
        return f"{round(v / 100) / 10:g}K"
    return f"{round(v / 1000)}K" if v < 10 ** 6 else f"{round(v / 1e5) / 10:g}M"


def tell(s, uid, text):
    p = s["players"].get(uid)
    if p and not p["bot"]:
        p["inbox"].append(text)


def announce(s, text):
    for uid in s["players"]:
        tell(s, uid, text)


def event(s, kind, point, now):
    s["events"] = [e for e in s["events"] if now - e["t"] < 20] + [
        {"id": seq(s), "kind": kind, "lon": point[0], "lat": point[1], "t": now}]


def check_cell(cell):
    if not 0 <= cell < len(TILES):
        raise GameError("سرزمین نامعتبر")


def add_player(s, uid, name, cell, now, bot=False):
    log = s["players"].get(uid, {}).get("log", [])
    s["cells"][str(cell)] = uid
    s["players"][uid] = {"name": name, "money": START_MONEY, "soldiers": 0, "shield": now + (SHIELD if bot else 2 * SHIELD) * pace(s),
                         "updated": now, "inbox": [], "log": log, "bot": bot, "ci": -1}
    colors(s)


def colors(s):
    """هر بازیکن یک شماره رنگ یکتا دارد؛ ذخیره‌های قدیمی (بدون رنگ یا با رنگ تکراری) اصلاح می‌شوند."""
    used = set()
    for p in s["players"].values():
        if p.get("ci", -1) >= 0 and p["ci"] not in used:
            used.add(p["ci"])
        else:
            p["ci"] = -1
    nxt = 0
    for p in s["players"].values():
        if p["ci"] < 0:
            while nxt in used:
                nxt += 1
            p["ci"] = nxt
            used.add(nxt)


def add_bots(s, now, count=None):
    taken = {int(c) for c in s["cells"]}
    free = [c for c in range(len(TILES)) if c not in taken]
    random.shuffle(free)
    names = BOT_NAMES[:]
    random.shuffle(names)
    taken_names = {p["name"] for p in s["players"].values()}
    names = [n for n in names if n not in taken_names]
    for i, cell in enumerate(free[:min(count or BOTS, len(free) * 3 // 4)]):
        add_player(s, f"bot{i}", names[i % len(names)], cell, now, bot=True)


def add_one_bot(s, now):
    taken = {int(c) for c in s["cells"]}
    free = [c for c in range(len(TILES)) if c not in taken]
    if len(free) < 4:
        return
    used = {p["name"] for p in s["players"].values()}
    names = [n for n in BOT_NAMES if n not in used] or BOT_NAMES
    k = sum(p["bot"] for p in s["players"].values())
    while f"bot{k}" in s["players"]:
        k += 1
    add_player(s, f"bot{k}", random.choice(names), random.choice(free), now, bot=True)


def join(s, uid, name, cell, now):
    if s["end"] is not None and (s["winner"] is not None or now >= s["end"]):
        raise GameError("این مسابقه تمام شده؛ مسابقه تازه را شروع کن")
    if s["mode"] == "quick" and s["end"] is not None and now > s["end"] - length(s) + JOIN_WINDOW:
        raise LateJoin("جنگ شروع شده است. وقتی عضوگیری بعدی باز شود خبرت می‌کنیم.")
    if uid in s["players"] and (holds(s, uid) or any(m["from"] == uid for m in s["marches"] + s["battles"])):
        raise GameError("تو الان در بازی هستی")
    name = " ".join(str(name).split())[:20]
    if len(name) < 2:
        raise GameError("برای کشورت یک نام بنویس")
    if profane(name):
        raise GameError("این نام مناسب نیست")
    if any(p["name"] == name for i, p in s["players"].items() if i != uid):
        raise GameError("این نام گرفته شده")
    check_cell(cell)
    if str(cell) in s["cells"] or part_of(s, cell) or any(b["cell"] == cell for b in s["battles"]):
        raise GameError("این سرزمین دیگر آزاد نیست")
    if s["end"] is None and s["mode"] != "friend":
        s["end"] = now + length(s)
        s["next_bot"], s["next_treasure"] = now + BOT_STEP * pace(s), now + 20 * pace(s)
        if s["mode"] == "quick":
            s["fill_t0"], s["fill_at"], s["fill_left"] = now, now + 15, 10   # رقیب‌ها از ثانیه ۱۵ تا یک دقیقه یکی‌یکی وارد می‌شوند
    if s["treasure"] and s["treasure"]["cell"] == cell:   # گنج هرگز زیر پای تازه‌وارد نیست
        spawn_treasure(s, avoid=cell)
    add_player(s, uid, name, cell, now)
    if s["mode"] == "solo" and not any(p["bot"] for p in s["players"].values()):
        add_bots(s, now)
    if s["mode"] == "friend" and s["end"] is None and sum(not p["bot"] for p in s["players"].values()) >= 2:
        s["end"] = now + length(s)       # هر دو نفر آمدند: بازی شروع می‌شود و بقیه ربات‌اند
        s["next_bot"], s["next_treasure"] = now + BOT_STEP * pace(s), now + 20 * pace(s)
        add_bots(s, now)


def economy(s, uid):
    """درآمد و رشد در هر تیک."""
    lands = len(cells_of(s, uid))
    n = {k: len(owned(s, uid, k)) for k in BUILDINGS}
    goods = n["factory"] * FACTORY_GOODS
    home = min(goods, LOCAL_DEMAND + n["city"] * CITY_DEMAND) if lands else 0
    allies = sum(uid in k.split("|") for k in s["friends"])
    export = min(goods - home, allies * ALLY_DEMAND * (2 if n["port"] else 1)) if lands else 0
    base = lands * INCOME_PER_LAND + home * HOME_PRICE + export * EXPORT_PRICE
    return {"goods": goods, "home": home, "export": export,
            "income": int(base * (1 + TREASURY_BONUS * n["treasury"]) * INCOME_MULT[s["mode"]]),
            "money_cap": MONEY_CAP + TREASURY_CAP * n["treasury"],
            "growth": lands * SOLDIERS_PER_LAND + n["barracks"] * SOLDIERS_PER_BARRACKS,
            "cap": lands * CAP_PER_LAND + n["barracks"] * CAP_PER_BARRACKS}


def produce(s, uid, now):
    p = player(s, uid)
    if s["end"] is not None:
        now = min(now, s["end"])
    tick = TICK * pace(s)
    ticks = int((now - p["updated"]) // tick)
    e = economy(s, uid)
    if p["money"] > e["money_cap"]:           # خزانه نابود شد: پول مازاد از بین می‌رود
        p["money"] = e["money_cap"]
    if ticks <= 0:
        return
    p["money"] = min(p["money"] + e["income"] * ticks, e["money_cap"])
    p["soldiers"] = max(p["soldiers"], min(p["soldiers"] + e["growth"] * ticks, e["cap"]))
    p["updated"] += ticks * tick


def pay(p, cost):
    if p["money"] < cost:
        raise GameError("پول کافی نیست")
    p["money"] -= cost


def snap(cell, kind, lon, lat):
    """محل ساخت را بررسی می‌کند؛ بندر روی ساحل می‌نشیند."""
    if kind == "port":
        if not COAST[cell]:
            raise GameError("این سرزمین ساحل ندارد")
        best = min(SHORE[cell], key=lambda p: angle(p, (lon, lat)))
        if angle(best, (lon, lat)) > 4:
            raise GameError("بندر باید کنار دریا باشد")
        return best
    if not contains(cell, lon, lat) and angle(TILES[cell], (lon, lat)) > 0.8:
        raise GameError("داخل خاک خودت را لمس کن")
    return lon, lat


def build(s, uid, cell, kind, lon, lat, now):
    running(s, now)
    p = player(s, uid)
    check_cell(cell)
    if kind not in BUILDINGS or s["cells"].get(str(cell)) != uid:
        raise GameError("فقط در خاک خودت می‌توانی بسازی")
    here = buildings_in(s, cell)
    if len(here) >= SLOTS:
        raise GameError("ظرفیت این سرزمین پر است")
    lon, lat = snap(cell, kind, lon, lat)
    if holder(s, cell, lon, lat) != uid:
        raise GameError("این بخش در دست دشمن است")
    if any(angle((b["lon"], b["lat"]), (lon, lat)) < SPACING for b in s["buildings"]):
        raise GameError("خیلی نزدیک ساختمان دیگر است")
    pay(p, BUILDINGS[kind])
    s["buildings"].append({"id": seq(s), "cell": cell, "kind": kind, "lon": round(lon, 2), "lat": round(lat, 2)})


def guard(s, cell):
    """تعداد مدافعانی که در صورت حمله جلوی مهاجم می‌ایستند: (از ارتش، محلی)."""
    owner = s["cells"].get(str(cell))
    if not owner:  # کشورهای خیلی بزرگ (مثل روسیه) نگهبان سنگین دارند: هدفی برای حمله چندنفره
        return 0, NEUTRAL_GARRISON
    d = s["players"][owner]
    take = min(d["soldiers"], max(100, d["soldiers"] // (len(cells_of(s, owner)) + 1)))
    return take, MILITIA + BARRACKS_GUARD * len(buildings_in(s, cell, "barracks"))


def check_target(s, uid, owner, now):
    if owner and s["players"][owner]["shield"] > now:
        raise GameError("این کشور هنوز سپر دارد")


def betray(s, uid, owner):
    if not owner:
        return
    s["players"][uid]["shield"] = 0
    key = pair(uid, owner)
    if key in s["friends"]:
        s["friends"].remove(key)
        tell(s, owner, f"خیانت! {s['players'][uid]['name']} پیمان دوستی با تو را زیر پا گذاشت.")
    s["offers"] = [o for o in s["offers"] if set(o) != {uid, owner}]


def plan(s, uid, cell, kind):
    """مبدأ و مسیر عملیات را برمی‌گرداند."""
    mine = holds(s, uid)
    if kind == "land":
        src = cell if cell in mine else next((c for c in NEAR[cell] if c in mine), None)
        if src is None:
            raise GameError("حمله زمینی فقط از مرز مشترک")
        start = min(POINTS[src], key=lambda p: angle(p, TILES[cell]))   # لبه خاک خودمان، رو به دشمن
        end = min(POINTS[cell], key=lambda p: angle(p, start))          # لبه خاک دشمن، رو به ما
        return src, [list(start), list(end)]
    need, label = {"sea": ("port", "بندر"), "air": ("airbase", "پایگاه هوایی")}.get(kind, ("silo", "سکوی موشک"))
    if kind == "sea" and not COAST[cell]:
        raise GameError("این سرزمین ساحل ندارد")
    bases = owned(s, uid, need)
    if not bases:
        raise GameError(f"اول {label} بساز")
    bases.sort(key=lambda b: angle((b["lon"], b["lat"]), TILES[cell]))
    if kind != "sea":
        b = bases[0]
        return b["cell"], [[b["lon"], b["lat"]], list(TILES[cell])]
    for b in bases[:2]:
        here = (b["lon"], b["lat"])
        for landing in sorted(SHORE[cell], key=lambda p: angle(p, here))[:1] + [SHORE[cell][len(SHORE[cell]) // 2]]:
            route = sea_route(here, landing)
            if route:
                return b["cell"], route
    raise GameError("راه دریایی به آنجا وجود ندارد")


def target_of(s, uid, cell):
    """طرف مقابل در حمله به این سرزمین (برای ضدحمله: اشغالگر)."""
    owner = s["cells"].get(str(cell))
    if owner != uid:
        return owner
    part = part_of(s, cell)
    if not part or part["uid"] == uid:
        raise GameError("این سرزمین مال خودت است")
    return part["uid"]


def attack(s, uid, cell, n, kind, now, lon=None, lat=None):
    running(s, now)
    p = player(s, uid)
    check_cell(cell)
    if kind not in ATTACKS:
        raise GameError("نوع حمله نامعتبر")
    owner = target_of(s, uid, cell)
    if n <= 0 or n > p["soldiers"]:
        raise GameError("سرباز کافی نداری")
    if kind == "air" and n > AIR_CAPACITY:
        raise GameError(f"هر پرواز حداکثر {sx(AIR_CAPACITY)} سرباز")
    check_target(s, uid, owner, now)
    src, route = plan(s, uid, cell, kind)
    if kind == "air" and lon is not None and contains(cell, lon, lat):   # بازیکن محل فرود را انتخاب می‌کند
        route[-1] = [round(lon, 2), round(lat, 2)]
    cost, travel = ATTACKS[kind]
    travel *= pace(s)
    pay(p, cost)
    betray(s, uid, owner)
    p["soldiers"] -= n
    s["marches"].append({"id": seq(s), "from": uid, "src": src, "cell": cell, "n": n, "kind": kind, "route": route,
                         "travel": travel, "at": now + travel})
    if kind == "sea":
        tell(s, owner, f"هشدار: ناوگان دریایی {p['name']} به سمت خاک تو حرکت کرد.")
    elif kind == "air":
        tell(s, owner, f"هشدار: جنگنده‌های {p['name']} به سمت خاک تو حرکت کردند.")
    else:
        tell(s, owner, f"هشدار: نیروهای {p['name']} به سمت خاک تو حرکت کردند.")


def strike(s, uid, cell, kind, lon, lat, now):
    running(s, now)
    p = player(s, uid)
    check_cell(cell)
    owner = s["cells"].get(str(cell))
    if kind not in STRIKES or owner == uid:
        raise GameError("به خاک خودت نمی‌توانی حمله کنی")
    check_target(s, uid, owner, now)
    src, route = plan(s, uid, cell, kind)
    if not contains(cell, lon, lat):
        lon, lat = TILES[cell]
    route[-1] = [round(lon, 2), round(lat, 2)]
    cost, travel, _ = STRIKES[kind]
    travel *= pace(s)
    pay(p, cost)
    betray(s, uid, owner)
    s["marches"].append({"id": seq(s), "from": uid, "src": src, "cell": cell, "n": 0, "kind": kind, "route": route,
                         "travel": travel, "at": now + travel})
    if not owner:
        return
    if kind == "nuke":
        tell(s, owner, f"آژیر خطر: {p['name']} بمب اتمی به سمت خاک تو پرتاب کرد.")
    else:
        tell(s, owner, f"هشدار: موشک {p['name']} در راه است.")


def liberate(s, uid, scar_id, now):
    """منطقه سوخته را آزاد می‌کند: صاحب خاک بازسازی می‌کند و دیگران سهم آن را می‌گیرند."""
    running(s, now)
    p = player(s, uid)
    sc = next((x for x in s["scars"] if x["id"] == scar_id), None)
    if sc is None:
        raise GameError("این منطقه سوخته دیگر وجود ندارد")
    if not cells_of(s, uid):
        raise GameError("اول خاکی داشته باش")
    if p["soldiers"] < SCAR_SOLDIERS:
        raise GameError("سرباز کافی نیست")
    owner = s["cells"].get(str(sc["cell"]))
    if owner and owner != uid:
        check_target(s, uid, owner, now)
    if sc.get("by"):
        raise GameError("این منطقه در حال پاکسازی است")
    pay(p, SCAR_MONEY)
    p["soldiers"] -= SCAR_SOLDIERS
    if owner == uid:
        s["scars"].remove(sc)
        tell(s, uid, "منطقه سوخته بازسازی شد.")
        return
    sc["by"], sc["done"] = uid, now + CLEAN_TIME * pace(s)
    if owner:
        tell(s, owner, f"{p['name']} برای پاکسازی منطقهٔ سوخته‌ات نیرو فرستاد.")
    tell(s, uid, "نیروها برای پاکسازی اعزام شدند؛ پس از پاکسازی منطقه رنگ تو را می‌گیرد.")


def finish_clean(s, scar_id, now):
    """پاکسازی تمام شد: منطقه به رنگ و خاک پاکسازی‌کننده درمی‌آید."""
    sc = next((x for x in s["scars"] if x["id"] == scar_id), None)
    if sc is None:
        return
    s["scars"].remove(sc)
    uid = sc["by"]
    if uid not in s["players"]:
        return
    s.setdefault("patches", []).append({"id": sc["id"], "cell": sc["cell"], "lon": sc["lon"], "lat": sc["lat"], "r": sc["r"], "uid": uid})
    del s["patches"][:-80]
    s["claims"][uid] = s["claims"].get(uid, 0) + WEIGHT[sc["cell"]] * scar_share(sc)
    tell(s, uid, "منطقه پاکسازی شد و جزو خاک تو شد.")


def shield(s, uid, now):
    """سپر موقت قابل خرید؛ تعداد دفعات در هر مسابقه محدود است. هزینه جم را سرور می‌گیرد."""
    running(s, now)
    p = player(s, uid)
    dur, uses, _ = SHIELD_ITEM[s["mode"]]
    if p.get("shield_used", 0) >= uses:
        raise GameError("سهمیه سپر این مسابقه تمام شده است")
    if p["shield"] > now:
        raise GameError("سپر هنوز فعال است")
    p["shield_used"] = p.get("shield_used", 0) + 1
    p["shield"] = now + dur
    tell(s, uid, "سپر فعال شد؛ تا پایان آن کسی نمی‌تواند به تو حمله کند.")


def shield_info(s, p, now):
    dur, uses, cost = SHIELD_ITEM[s["mode"]]
    return {"left": max(0, p["shield"] - now), "uses": uses - p.get("shield_used", 0), "dur": dur, "cost": cost}


def say(s, uid, text, channel, now):
    p = player(s, uid)
    if s["mode"] == "solo":
        raise GameError("چت فقط در مسابقه‌های آنلاین است")
    text = " ".join(str(text).split())[:140]
    if not text:
        raise GameError("پیام خالی است")
    if profane(text):
        raise GameError("این پیام مناسب نیست")
    if now - p.get("said", 0) < 2:
        raise GameError("کمی صبر کن")
    p["said"] = now
    chat = s.setdefault("chat", [])
    chat.append({"id": seq(s), "uid": uid, "ch": "ally" if channel == "ally" else "all", "t": now, "text": text})
    del chat[:-150]


def record(s, now):
    """عکس‌های فشرده از مالکیت نقشه برای بازپخش پایان مسابقه."""
    if s["mode"] == "solo" or s["end"] is None:
        return
    rec = s.setdefault("replay", {"frames": [], "last": {}, "next": 0})
    if now < rec["next"]:
        return
    rec["next"] = now + length(s) / 120
    diff = {c: o for c, o in s["cells"].items() if rec["last"].get(c) != o}
    diff.update({c: None for c in rec["last"] if c not in s["cells"]})
    if diff:
        rec["frames"].append([int(now - (s["end"] - length(s))), diff])
        rec["last"] = dict(s["cells"])


def battle_at(s, cell):
    return next((b for b in s["battles"] if b["cell"] == cell), None)


def reinforce(s, uid, cell, n, now):
    running(s, now)
    p, b = player(s, uid), battle_at(s, cell)
    if not b or uid not in (b["from"], b["owner"]):
        raise GameError("اینجا نبردی نداری")
    if n <= 0 or n > p["soldiers"]:
        raise GameError("سرباز کافی نداری")
    p["soldiers"] -= n
    b["a" if uid == b["from"] else "d"] += n


def end_defense(s, b):
    if b["owner"] in s["players"]:
        s["players"][b["owner"]]["soldiers"] += max(0, b["d"] - b["local"])


def retreat(s, uid, cell, now):
    running(s, now)
    p, b = player(s, uid), battle_at(s, cell)
    if not b or b["from"] != uid:
        raise GameError("حمله‌ای برای عقب‌نشینی نداری")
    p["soldiers"] += int(b["a"] * 0.8)
    end_defense(s, b)
    s["battles"].remove(b)


def explode(s, m, now):
    uid, cell, kind = m["from"], m["cell"], m["kind"]
    owner = s["cells"].get(str(cell))
    point = m["route"][-1]
    if owner == uid:
        return
    if not owner:   # سرزمین آزاد: مدافعان محلی کم می‌شوند و منطقه می‌سوزد
        event(s, kind, point, now)
        s["scars"].append({"id": seq(s), "cell": cell, "lon": point[0], "lat": point[1], "r": STRIKES[kind][2]})
        del s["scars"][:-60]
        tell(s, uid, f"{'بمب' if kind == 'nuke' else 'موشک'} به سرزمین آزاد خورد.")
        return
    guards = [b for b in s["buildings"] if kind == "missile" and b["kind"] == "defense"
              and s["reload"].get(str(b["id"]), 0) <= now and angle((b["lon"], b["lat"]), point) <= DEFENSE_RANGE
              and holder(s, b["cell"], b["lon"], b["lat"]) == owner]
    if guards:
        s["reload"][str(guards[0]["id"])] = now + DEFENSE_RELOAD * pace(s)
        event(s, "intercept", point, now)
        tell(s, owner, "پدافند تو موشک را رهگیری کرد.")
        tell(s, uid, "پدافند دشمن موشک تو را زد.")
        return
    victim = s["players"][owner]
    share = victim["soldiers"] // max(1, len(cells_of(s, owner)))
    loss = min(victim["soldiers"], int(share * (4 if kind == "nuke" else 2) + victim["soldiers"] * (.06 if kind == "nuke" else .03)))
    victim["soldiers"] -= loss
    hit = [b for b in buildings_in(s, cell) if angle((b["lon"], b["lat"]), point) <= STRIKES[kind][2]]
    s["buildings"] = [b for b in s["buildings"] if b not in hit]
    battle = battle_at(s, cell)
    if battle:
        battle["d"] = int(battle["d"] * (.5 if kind == "nuke" else .75))
    event(s, kind, point, now)
    s["scars"].append({"id": seq(s), "cell": cell, "lon": point[0], "lat": point[1], "r": STRIKES[kind][2]})
    del s["scars"][:-60]
    text = f"{'بمب' if kind == 'nuke' else 'موشک'} به هدف خورد: {len(hit)} زیرساخت و {sx(loss)} سرباز نابود شد."
    tell(s, owner, text)
    tell(s, uid, text)


def arrive(s, m, now):
    if m["kind"] in STRIKES:
        return explode(s, m, now)
    uid, cell = m["from"], m["cell"]
    owner = s["cells"].get(str(cell))
    p = s["players"][uid]
    part = part_of(s, cell)
    reclaim = owner == uid
    if reclaim and (not part or part["uid"] == uid):
        p["soldiers"] += m["n"]
        return
    battle = battle_at(s, cell)
    if battle:
        if battle["from"] == uid:
            battle["a"] += m["n"]
        elif battle["owner"] == uid:
            battle["d"] += m["n"]
        else:   # دو مهاجم همزمان: اول با هم می‌جنگند، برنده با مدافع ادامه می‌دهد
            other, a_old = battle["from"], battle["a"]
            na, nb = max(0, a_old - int(m["n"] * .9)), max(0, m["n"] - int(a_old * .9))
            tell(s, uid, f"در همان سرزمین با نیروی {s['players'][other]['name']} درگیر شدی.")
            tell(s, other, f"{p['name']} هم به همین سرزمین رسید و با تو درگیر شد.")
            if nb > 0 and na == 0:   # مهاجم تازه پیروز شد و نبرد را ادامه می‌دهد
                battle.update({"from": uid, "src": m["src"], "a": nb, "a0": m["n"], "entry": list(m["route"][-1])})
            else:
                battle["a"] = na
        return
    total = len(POINTS[cell])
    if reclaim:  # پس گرفتن بخش اشغال‌شده
        enemy, entry, k0 = part["uid"], part["entry"], part["k"]
        d = s["players"][enemy]
        take, local = min(d["soldiers"], max(100, d["soldiers"] // (len(holds(s, enemy)) + 1))), MILITIA
    else:
        enemy, entry = owner, m["route"][-2] if m["kind"] == "sea" else m["route"][-1]
        take, local = guard(s, cell)
        if part and part["uid"] == uid:
            entry, k0 = part["entry"], part["k"]
            left = 1 - k0 / total
            take, local = int(take * left), max(20, int(local * left))
        else:
            s["parts"].pop(str(cell), None)
            k0 = 0
    if m["kind"] == "air":   # فرود هوایی مدافعان را غافلگیر می‌کند
        take, local = take * 55 // 100, max(20, local * 60 // 100)
    if enemy:
        s["players"][enemy]["soldiers"] -= take
        tell(s, enemy, "نبرد در خاک تو شروع شد. نیروی کمکی بفرست.")
    s["battles"].append({"from": uid, "owner": enemy, "src": m["src"], "cell": cell, "a": m["n"], "d": take + local,
                         "local": local, "a0": m["n"], "d0": take, "start": take + local, "k0": k0, "entry": list(entry),
                         "reclaim": reclaim, "air": m["kind"] == "air", "next": now})   # نبرد از همان لحظه ورود شروع می‌شود


def advance(s, b):
    """خاک به نسبت تلفات مدافع، ذره‌ذره دست‌به‌دست می‌شود."""
    cell, total = b["cell"], len(POINTS[b["cell"]])
    b["start"] = max(b["start"], b["d"])
    done = 1 - b["d"] / b["start"]
    if b["reclaim"]:
        k, uid = round(b["k0"] * (1 - done)), b["owner"]
    else:
        k, uid = min(total - 1, b["k0"] + round((total - b["k0"]) * done)), b["from"]
        old = part_of(s, cell)
        if old and old["uid"] == uid:
            k = max(k, old["k"])  # نیروی کمکی مدافع، خاک گرفته‌شده را برنمی‌گرداند
    if k > 0:
        s["parts"][str(cell)] = {"uid": uid, "k": k, "entry": b["entry"]}
    else:
        s["parts"].pop(str(cell), None)


def fight(s, b, now):
    """یک دور نبرد. کشته‌ها از بین می‌روند؛ مدافع کمی برتری دارد."""
    hit_d = min(max(6, math.ceil(b["a"] * (0.1 if b.get("air") else 0.07))), max(6, math.ceil(b["start"] / 10)))  # حداقل حدود ۱۰ دور؛ پیشروی دیده شود
    hit_a = max(6, math.ceil(b["d"] * 0.08))
    b["a"], b["d"] = max(0, b["a"] - hit_a), max(0, b["d"] - hit_d)
    ratio = b["a"] / max(1, b["d"])   # رقابت نزدیک: کند و دقیق؛ برتری زیاد: سریع‌تر
    b["next"] = now + ROUND * pace(s) / (.7 if ratio < 1.2 else min(2.6, .7 + (ratio - 1.2) * .45))
    advance(s, b)
    if b["a"] and b["d"]:
        return
    s["battles"].remove(b)
    uid, owner, cell = b["from"], b["owner"], b["cell"]
    if b["a"] > 0:
        s["parts"].pop(str(cell), None)
        s["cells"][str(cell)] = uid
        fin = s.setdefault("fin", [])   # برای نمایش تدریجی پایان فتح در گوشی‌ها
        fin.append({"cell": cell, "uid": uid, "prev": owner, "entry": list(b["entry"]), "at": now})
        del fin[:-12]
        joined = max(40, b["d0"] * PRISONERS // 100, b["start"] * 15 // 100)
        s["patches"] = [x for x in s.get("patches", []) if x["cell"] != cell]
        s["players"][uid]["soldiers"] += b["a"] + joined
        event(s, "capture", TILES[cell], now)
        tell(s, uid, f"پیروزی! یک سرزمین فتح شد و {sx(joined)} اسیر به ارتشت پیوستند.")
        tell(s, owner, f"{s['players'][uid]['name']} یک سرزمین تو را فتح کرد.")
        if s["treasure"] and s["treasure"]["cell"] == cell:
            prize = s["treasure"].get("amount", TREASURE)
            s["players"][uid]["money"] += prize
            s["treasure"] = None
            tell(s, uid, f"گنج را به دست آوردی: {money_text(prize)} دلار.")
            if s["mode"] in ("online", "quick") and random.random() < 0.03:   # گاهی در گنج جم هم هست (کم‌یاب)
                bonus = random.randint(1, 3)
                s.setdefault("gem_drops", []).append([uid, bonus])
                tell(s, uid, f"در گنج {bonus} جم هم پیدا کردی.")
    else:
        end_defense(s, b)
        joined = b["a0"] * PRISONERS // 100
        if owner:
            s["players"][owner]["soldiers"] += joined
        tell(s, uid, "حمله متوقف شد؛ بخشی که گرفته‌ای مرز تازه است." if part_of(s, cell) and not b["reclaim"]
             else "حمله شکست خورد و نیروهایت از بین رفتند.")
        tell(s, owner, f"دفاع موفق بود؛ {sx(joined)} اسیر گرفتی.")


def befriend(s, uid, other, now):
    running(s, now)
    p = player(s, uid)
    if other == uid or other not in s["players"]:
        raise GameError("کشور نامعتبر")
    if pair(uid, other) in s["friends"]:
        raise GameError("همین حالا دوست هستید")
    if [other, uid] in s["offers"]:
        s["offers"].remove([other, uid])
        s["friends"].append(pair(uid, other))
        tell(s, other, f"{p['name']} پیمان دوستی را پذیرفت. صادرات بین شما فعال شد.")
        tell(s, uid, f"با {s['players'][other]['name']} دوست شدی.")
    elif [uid, other] not in s["offers"]:
        s["offers"].append([uid, other])
        tell(s, other, f"{p['name']} پیشنهاد دوستی داد.")


def decline(s, uid, other, now):
    if [other, uid] not in s["offers"]:
        raise GameError("پیشنهادی وجود ندارد")
    s["offers"].remove([other, uid])
    tell(s, other, f"{player(s, uid)['name']} پیشنهاد دوستی تو را رد کرد.")


def unfriend(s, uid, other, now):
    key = pair(uid, other)
    if key not in s["friends"]:
        raise GameError("پیمانی وجود ندارد")
    s["friends"].remove(key)
    tell(s, other, f"{player(s, uid)['name']} پیمان دوستی را لغو کرد.")


# ---------- ربات‌ها ----------
def bot_build(s, uid, mine, now):
    p = s["players"][uid]
    have = {k: len(owned(s, uid, k)) for k in BUILDINGS}
    order = ["barracks", "factory", "city", "barracks", "defense", "port", "airbase", "factory", "silo", "defense", "treasury"]
    want = dict.fromkeys(BUILDINGS, 0)
    for kind in order:
        want[kind] += 1
        if have[kind] >= want[kind]:
            continue
        if p["money"] < BUILDINGS[kind]:
            return
        cell = random.choice(mine)
        lon, lat = TILES[cell]
        if kind == "port":
            coast = [c for c in mine if COAST[c]]
            if not coast:
                continue
            cell = random.choice(coast)
            lon, lat = random.choice(SHORE[cell])
        else:
            lon, lat = lon + random.uniform(-3, 3), lat + random.uniform(-3, 3)
        try:
            build(s, uid, cell, kind, lon, lat, now)
        except GameError:
            pass
        return


def bot_act(s, uid, now):
    p = s["players"][uid]
    produce(s, uid, now)
    mine = cells_of(s, uid)
    if not mine:
        return
    for c, part in list(s["parts"].items()):  # ضدحمله برای پس گرفتن خاک
        if s["cells"].get(c) == uid and part["uid"] != uid and not battle_at(s, int(c)) and p["soldiers"] > 300 \
                and random.random() < 0.3:
            try:
                attack(s, uid, int(c), p["soldiers"] // 2, "land", now)
            except GameError:
                pass
    for a, b in [o for o in s["offers"] if o[1] == uid]:
        # دوستی با کشور خیلی بزرگ‌تر را معمولاً رد می‌کند
        chance = 0.7 if len(cells_of(s, a)) <= 2 * len(mine) else 0.25
        (befriend if random.random() < chance else decline)(s, uid, a, now)
    for battle in [b for b in s["battles"] if b["owner"] == uid and b["d"] < b["a"]]:
        n = min(p["soldiers"], battle["a"])
        if n:
            reinforce(s, uid, battle["cell"], n, now)
    bot_build(s, uid, mine, now)
    mood = p.setdefault("mood", random.uniform(.15, .9))   # هر ربات خلق‌وخوی خودش را دارد
    if now < p.get("rest", 0):
        return
    if random.random() < .05:   # گاهی مدتی استراحت می‌کند
        p["rest"] = now + random.uniform(20, 120) * pace(s)
        return
    if random.random() > mood:  # این بار حمله نمی‌کند
        return
    busy = sum(m["from"] == uid for m in s["marches"] + s["battles"])
    if busy >= 2 or p["soldiers"] < 150:
        return
    targets = {c for m in mine for c in NEAR[m] if s["cells"].get(str(c)) != uid}
    kind = "land"
    roll = random.random()
    if owned(s, uid, "airbase") and p["money"] >= ATTACKS["air"][0] and roll < .25:
        kind, targets = "air", {c for c in random.sample(range(len(TILES)), min(10, len(TILES))) if s["cells"].get(str(c)) != uid}
    elif (not targets or roll < .4) and owned(s, uid, "port"):
        kind, targets = "sea", {c for c in random.sample(range(len(TILES)), min(10, len(TILES)))
                                if COAST[c] and s["cells"].get(str(c)) != uid}
    options = []
    for c in targets:
        owner = s["cells"].get(str(c))
        if owner and (s["players"][owner]["shield"] > now or (pair(uid, owner) in s["friends"] and random.random() > 0.02)):
            continue
        if not battle_at(s, c):
            options.append((sum(guard(s, c)), c))
    if options:
        need, cell = min(options) if random.random() < .5 else random.choice(options)   # هدف گاهی تصادفی است
        n = int(p["soldiers"] * random.uniform(.4, .9))
        if kind == "air":
            n = min(n, AIR_CAPACITY)
            need = need * .6
        if n > need * 1.15:
            try:
                attack(s, uid, cell, n, kind, now)
            except GameError:
                pass
    # حمله موشکی و اتمی به رقیب‌های قوی (نه دوستان و نه کشورهای دارای سپر)
    foes = [c for c in range(len(TILES)) if s["cells"].get(str(c)) not in (None, uid) and buildings_in(s, c)
            and s["players"][s["cells"][str(c)]]["shield"] <= now and pair(uid, s["cells"][str(c)]) not in s["friends"]]
    if foes and owned(s, uid, "silo") and random.random() < .25:
        cell = random.choice(foes)
        b = random.choice(buildings_in(s, cell))
        kind2 = "nuke" if p["money"] >= STRIKES["nuke"][0] * 1.5 and random.random() < .3 else "missile"
        if p["money"] >= STRIKES[kind2][0]:
            try:
                strike(s, uid, cell, kind2, b["lon"], b["lat"], now)
            except GameError:
                pass
    others = [i for i in s["players"] if i != uid and cells_of(s, i)]
    if others and random.random() < 0.02:
        other = random.choice(others)
        if pair(uid, other) not in s["friends"]:
            befriend(s, uid, other, now)


def bots_step(s, now):
    bots = [i for i, p in s["players"].items() if p["bot"]]
    for _ in range(min(6, len(bots))):
        s["turn"] = (s["turn"] + 1) % len(bots)
        bot_act(s, bots[s["turn"]], now)


def spawn_treasure(s, avoid=None):
    free = [c for c in range(len(TILES)) if str(c) not in s["cells"] and c != avoid] or [c for c in range(len(TILES)) if c != avoid]
    s["treasure"] = {"cell": random.choice(free), "amount": random.randrange(1000, 5001, 500)}


def ranking(s):
    rows = [(land(s, i), p["soldiers"], i) for i, p in s["players"].items()]
    return [i for size, _, i in sorted(rows, reverse=True) if size]


def finish(s):
    if s["mode"] != "solo" and "replay" in s:
        s["replay"]["next"] = 0
        record(s, s["end"])
    top = ranking(s)
    s["winner"] = top[0] if top else ""
    s["marches"], s["battles"] = [], []
    if top:
        announce(s, f"مسابقه تمام شد. برنده: {s['players'][top[0]]['name']}")


def resolve(s, now):
    """رویدادها را به ترتیب زمان تا اکنون (یا پایان مسابقه) اجرا می‌کند."""
    s.setdefault("parts", {})
    colors(s)
    for b in s["battles"]:  # ذخیره‌های نسخه قبل هم باز می‌شوند
        b.setdefault("start", max(1, b["d"]))
        b.setdefault("k0", 0)
        b.setdefault("reclaim", False)
        b.setdefault("entry", list(TILES[b["src"]]))
    if s["end"] is None or s["winner"] is not None:
        return
    limit = min(now, s["end"])
    record(s, limit)
    while True:
        events = [(m["at"], 0, m["id"]) for m in s["marches"]] + [(b["next"], 1, b["cell"]) for b in s["battles"]]
        events += [(s["next_treasure"], 3, 0)]
        if s.get("fill_at"):
            events.append((s["fill_at"], 4, 0))
        events += [(sc["done"], 5, sc["id"]) for sc in s["scars"] if sc.get("done")]
        if any(p["bot"] for p in s["players"].values()):
            events.append((s["next_bot"], 2, 0))
        at, kind, key = min(events)
        if at > limit or (kind == 2 and at >= s["end"]):
            if at > limit:
                break
            s["next_bot"] = float(10 ** 12)  # مسابقه تمام شده؛ ربات‌ها دست می‌کشند
            continue
        record(s, at)
        if kind in (0, 1):
            for uid in list(s["players"]):
                produce(s, uid, at)
        if kind == 0:
            m = next(m for m in s["marches"] if m["id"] == key)
            s["marches"].remove(m)
            arrive(s, m, at)
        elif kind == 1:
            fight(s, battle_at(s, key), at)
        elif kind == 2:
            s["next_bot"] = at + BOT_STEP * pace(s)
            bots_step(s, at)
        elif kind == 4:
            add_one_bot(s, at)
            s["fill_left"] -= 1
            deadline = s["fill_t0"] + JOIN_WINDOW
            if s["fill_left"] > 0 and at < deadline - 1:
                gap = (deadline - at) / s["fill_left"]
                s["fill_at"] = min(deadline, at + gap * random.uniform(.4, 1.6))
            else:
                s["fill_at"] = None
        elif kind == 5:
            finish_clean(s, key, at)
        else:
            s["next_treasure"] = at + TREASURE_EVERY * pace(s) * random.uniform(.5, 1.7)
            spawn_treasure(s)
    if now >= s["end"]:
        for uid in list(s["players"]):
            produce(s, uid, s["end"])
        finish(s)


def view(s, uid, now):
    me = s["players"].get(uid)
    mine = cells_of(s, uid)
    over = s["winner"] is not None
    alive = bool(holds(s, uid)) or any(m["from"] == uid for m in s["marches"] + s["battles"])
    sizes = {i: land(s, i) for i in s["players"]}
    near = {n for c in holds(s, uid) for n in NEAR[c]} | set(holds(s, uid))
    public = {i: {"name": p["name"], "size": sizes[i], "percent": percent(s, i),
                  "soldiers": p["soldiers"], "bot": p["bot"], "ci": p.get("ci", 0), "shield": p["shield"] > now,
                  "friend": pair(uid, i) in s["friends"], "offered": [i, uid] in s["offers"],
                  "asked": [uid, i] in s["offers"],
                  "on": (now - p.get("seen", 0) < 90) if PRESENCE and s["mode"] == "online" and not p["bot"] else None}
              for i, p in s["players"].items() if sizes[i] or i == s["winner"]}
    return {
        "me": uid, "mode": s["mode"], "over": over,
        "left": None if s["end"] is None else max(0, s["end"] - now),
        "winner": s["players"][s["winner"]]["name"] if over and s["winner"] else None,
        "ranking": ranking(s)[:10],
        "my": {"name": me["name"], "money": me["money"], "soldiers": me["soldiers"], **economy(s, uid),
               "lands": len(mine), "percent": percent(s, uid),
               "rank": (ranking(s).index(uid) + 1) if uid in ranking(s) else len(s["players"]),
               "away": sum(m["n"] for m in s["marches"] if m["from"] == uid) + sum(b["a"] for b in s["battles"] if b["from"] == uid),
               "has": {k: len(owned(s, uid, k)) for k in BUILDINGS}, "shield": shield_info(s, me, now)} if me and alive else None,
        "rules": {"buildings": BUILDINGS, "attacks": {k: v[0] for k, v in ATTACKS.items()},
                  "strikes": {k: v[0] for k, v in STRIKES.items()}, "blast": {k: v[2] for k, v in STRIKES.items()},
                  "spacing": SPACING, "slots": SLOTS, "range": DEFENSE_RANGE, "scar": [SCAR_SOLDIERS, SCAR_MONEY], "cap": [MONEY_CAP, TREASURY_CAP], "tick": TICK * pace(s), "air": AIR_CAPACITY},
        "cells": [{"id": c, "lon": lon, "lat": lat, "owner": s["cells"].get(str(c)), "coast": COAST[c],
                   "near": c in near, "guard": sum(guard(s, c))} for c, (lon, lat) in enumerate(TILES)],
        "buildings": [{**b, "owner": holder(s, b["cell"], b["lon"], b["lat"])} for b in s["buildings"]],
        "parts": [{"cell": int(c), "uid": p["uid"], "k": p["k"], "r": RADIUS[int(c)], "pts": order(int(c), p["entry"])}
                  for c, p in s.setdefault("parts", {}).items()] +
                 [{"cell": f["cell"], "uid": f["uid"], "k": len(POINTS[f["cell"]]), "r": RADIUS[f["cell"]], "pts": order(f["cell"], f["entry"]),
                   "prev": f["prev"], "done": True} for f in s.get("fin", []) if now - f["at"] < 7 and str(f["cell"]) not in s["parts"]],
        "marches": [{**{k: m[k] for k in ("id", "cell", "n", "kind", "route", "travel")}, "mine": m["from"] == uid, "uid": m["from"],
                     "enemy": s["cells"].get(str(m["cell"])) == uid and m["from"] != uid,
                     "who": s["players"][m["from"]]["name"], "left": max(0, m["at"] - now)} for m in s["marches"]],
        "battles": [{"cell": b["cell"], "a": b["a"], "d": b["d"],
                     "side": "a" if b["from"] == uid else "d" if b["owner"] == uid else None} for b in s["battles"]],
        "events": [{**e, "age": now - e["t"]} for e in s["events"] if now - e["t"] < 8],
        "treasure": s["treasure"]["cell"] if s["treasure"] and uid in s["players"] and holds(s, uid) else None,
        "trade": [k.split("|") for k in s["friends"]],
        "players": public,
        "scars": [{k: v for k, v in sc.items()} for sc in s.get("scars", [])],
        "patches": s.get("patches", []),
        "roster": {i: [p["name"], p.get("ci", 0)] for i, p in s["players"].items()},
        "replay": s.get("replay", {}).get("frames") if over else None,
        "chat": [{"id": c["id"], "name": s["players"][c["uid"]]["name"] if c["uid"] in s["players"] else "", "me": c["uid"] == uid,
                  "ch": c["ch"], "age": int(now - c["t"]), "text": c["text"]}
                 for c in s.get("chat", []) if c["ch"] == "all" or c["uid"] == uid or pair(uid, c["uid"]) in s["friends"]][-60:],
        "log": [[i, int(now - t), text] for i, t, text in reversed(me.get("log", []))] if me else [],
    }


def collect(s, now):
    """پیام‌های تازه را به گزارش‌ها منتقل می‌کند و برمی‌گرداند."""
    notes = []
    for uid, p in s["players"].items():
        for text in p["inbox"]:
            p["log"] = (p["log"] + [[seq(s), now, text]])[-30:]
            notes.append((uid, text))
        p["inbox"] = []
    return notes
