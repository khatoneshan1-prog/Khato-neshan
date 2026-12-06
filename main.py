import asyncio
import json
import math
import os
import re
import time
import urllib.request
from pathlib import Path

import asyncpg
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BotCommand, BotCommandScopeChat, BufferedInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, MenuButtonCommands, MenuButtonWebApp, Message, WebAppInfo)
from aiohttp import web

import game
import i18n
import world
from auth import verify

TOKEN = os.environ["BOT_TOKEN"]
URL = os.environ["WEBAPP_URL"]
DB = os.environ["DATABASE_URL"]
ADMIN = int(os.getenv("ADMIN_ID") or 0)
bot = Bot(TOKEN)
dp = Dispatcher()
lock = asyncio.Lock()  # فقط یک نسخه (replica) اجرا شود
pool = None
online = None          # مسابقه ۲۴ ساعته جایزه‌دار
quick = None           # مسابقه سریع ۱۰ دقیقه‌ای
solo = {}              # تمرین با ربات: uid -> (state, آخرین استفاده)
meta = {"users": {}, "banned": [], "waiting": [], "backup_day": "", "winners": [], "rate": None, "force": []}
PRIZE_USD = 1
RATE_URL = os.getenv("RATE_URL", "https://alanchand.com/")
saved = {}             # آخرین نسخه ذخیره‌شده هر کلید
KB = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="ورود به میدان نبرد", web_app=WebAppInfo(url=URL))]])

WELCOME = (
    "<b>خط‌ونشان</b>\n"
    "<i>نبرد قلمرو روی کره زمین</i>\n\n"
    "کشورت را انتخاب کن، زیرساخت بساز، متحد پیدا کن و بیشترین خاک را بگیر."
)
HELP = (
    "<b>راهنمای بازی</b>\n\n"
    "<b>حالت‌ها</b>  تمرین با ربات (۱۵ دقیقه)، مسابقه سریع آنلاین (۱۰ دقیقه) و مسابقه ۲۴ ساعته با جایزه ۱ دلار برای نفر اول.\n"
    "<b>زیرساخت</b>  نوع را انتخاب کن و محلش را روی خاک خودت لمس کن. پخششان کن.\n"
    "<b>سربازخانه</b>  رشد ارتش و دفاع آن سرزمین را بیشتر می‌کند.\n"
    "<b>حمله</b>  زمینی از مرز، دریایی با بندر، هوایی با پایگاه.\n"
    "<b>دوستی</b>  صادرات را باز می‌کند، ولی خیانت همیشه ممکن است.\n"
    "<b>برنده</b>  کسی که در پایان بیشترین درصد خاک را دارد."
)


WELCOME_EN = ("<b>Khat-o-Neshan</b>\n<i>Territory war on planet Earth</i>\n\n"
              "Pick your country, build, find allies and hold the most land.")
HELP_EN = ("<b>How to play</b>\n\n"
           "<b>Modes</b>  Practice vs bots (15 min), quick online (10 min), and a 24h online match with a $1 prize for first place.\n"
           "<b>Building</b>  Choose a type, place the circle on your land and confirm.\n"
           "<b>Attack</b>  By land across a border, by sea with a port, by air with an airbase.\n"
           "<b>Conquest</b>  Land changes hands gradually; a stalled attack leaves a new border.\n"
           "<b>Alliance</b>  Opens exports, but betrayal is always possible.")


def lang_of(uid):
    return meta["users"].get(str(uid), {}).get("lang")


def keyboard(lang):
    if lang != "en":
        return KB
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Enter the battlefield", web_app=WebAppInfo(url=URL))]])


@dp.message(CommandStart())
async def start(m: Message):
    if str(m.from_user.id) in meta["banned"]:
        return
    now = int(time.time())
    meta["users"].setdefault(str(m.from_user.id), {"first": now, "last": now, "name": m.from_user.first_name})
    lang = lang_of(m.from_user.id)  # قبل از انتخاب زبان، هر دو متن
    body = WELCOME_EN if lang == "en" else WELCOME if lang == "fa" else f"{WELCOME}\n\n{WELCOME_EN}"
    await m.answer(body, reply_markup=keyboard(lang), parse_mode="HTML")


@dp.message(Command("help"))
async def help_(m: Message):
    lang = lang_of(m.from_user.id)
    await m.answer(HELP_EN if lang == "en" else HELP, reply_markup=keyboard(lang), parse_mode="HTML")


@dp.message(Command("myid"))
async def myid(m: Message):
    await m.answer(f"شناسه تو: {m.from_user.id}")


# ---------- مدیریت (فقط ADMIN_ID) ----------
def is_admin(m: Message):
    return bool(ADMIN) and m.from_user.id == ADMIN and m.chat.type == "private"


# ---------- عضویت اجباری ----------
member_cache = {}   # uid -> (زمان، عضو است؟)


async def missing_channels(uid):
    """کانال‌ها/گروه‌هایی که کاربر هنوز عضوشان نیست (ادمین و حالت بدون قفل: خالی)."""
    if not meta["force"] or uid == str(ADMIN):
        return []
    hit = member_cache.get(uid)
    if hit and time.time() - hit[0] < (60 if not hit[1] else 20):
        return hit[1]
    gaps = []
    for ch in meta["force"]:
        try:
            m = await bot.get_chat_member(ch["id"], int(uid))
            if m.status in ("left", "kicked"):
                gaps.append({"title": ch["title"], "link": ch["link"]})
        except Exception as e:  # بات ادمین آنجا نیست؛ کاربر قفل نشود
            print("force check failed:", ch["id"], repr(e))
    member_cache[uid] = (time.time(), gaps)
    return gaps


@dp.message(Command("forcejoin"), is_admin)
async def forcejoin(m: Message, command: CommandObject):
    parts = (command.args or "").split()
    usage = ("عضویت اجباری (بات باید در آن کانال/گروه ادمین باشد):\n"
             "/forcejoin add @channel\n/forcejoin add -1001234567890 https://t.me/+invitelink\n"
             "/forcejoin remove @channel\n/forcejoin clear\n/forcejoin list")
    if not parts or parts[0] == "list":
        rows = [f"{c['title']} | {c['link']}" for c in meta["force"]]
        return await m.answer("\n".join(rows) or "عضویت اجباری خاموش است.\n\n" + usage)
    if parts[0] == "clear":
        meta["force"] = []
        member_cache.clear()
        await save()
        return await m.answer("عضویت اجباری خاموش شد.")
    if len(parts) < 2 or parts[0] not in ("add", "remove"):
        return await m.answer(usage)
    target = int(parts[1]) if parts[1].lstrip("-").isdigit() else parts[1]
    try:
        chat = await bot.get_chat(target)
    except Exception as e:
        return await m.answer(f"این چت پیدا نشد یا بات داخلش نیست: {e}")
    if parts[0] == "remove":
        meta["force"] = [c for c in meta["force"] if c["id"] != chat.id]
        member_cache.clear()
        await save()
        return await m.answer("حذف شد.")
    link = parts[2] if len(parts) > 2 else (f"https://t.me/{chat.username}" if chat.username else "")
    if not link:
        return await m.answer("این چت خصوصی است؛ لینک دعوتش را هم بنویس: /forcejoin add -100... https://t.me/+...")
    try:
        me = await bot.get_chat_member(chat.id, bot.id)
        if me.status not in ("administrator", "creator"):
            return await m.answer("اول بات را در آن چت ادمین کن، بعد دوباره بزن.")
    except Exception as e:
        return await m.answer(f"بات به این چت دسترسی ندارد: {e}")
    meta["force"] = [c for c in meta["force"] if c["id"] != chat.id] + [{"id": chat.id, "title": chat.title or str(chat.id), "link": link}]
    member_cache.clear()
    await save()
    await m.answer(f"اضافه شد: {chat.title}\nتعداد قفل‌ها: {len(meta['force'])}")


# ---------- قیمت دلار و جایزه ----------
def read_rate(html):
    """اولین «قیمت دلار ... تومان» صفحه را پیدا می‌کند."""
    found = re.search(r"قیمت دلار[^<>\"]{0,80}?([0-9۰-۹][0-9۰-۹,٬]{4,10})\s*تومان", html)
    if not found:
        return None
    value = int(re.sub(r"[,٬]", "", found[1]))  # int ارقام فارسی را هم می‌خواند
    return value if 50_000 <= value <= 5_000_000 else None


def download_rate():
    req = urllib.request.Request(RATE_URL, headers={"User-Agent": "Mozilla/5.0 (khatoneshan-game)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return read_rate(r.read().decode("utf-8", "ignore"))


async def refresh_rate():
    rate = meta["rate"]
    if rate and rate.get("manual") and time.time() - rate["at"] < 86400:
        return
    try:
        value = await asyncio.to_thread(download_rate)
        if value:
            meta["rate"] = {"value": value, "at": int(time.time()), "manual": False}
        else:
            print("rate: price not found on page")
    except Exception as e:
        print("rate failed:", repr(e))


def prize():
    rate = meta["rate"]
    fresh = rate and time.time() - rate["at"] < 86400  # قیمت کهنه نشان داده نمی‌شود
    return {"usd": PRIZE_USD, "toman": rate["value"] * PRIZE_USD if fresh else None}


async def record_prize():
    """برنده مسابقه ۲۴ ساعته یک بار ثبت می‌شود و به او و ادمین خبر می‌رسد."""
    uid = online["winner"]
    if not uid or online.get("recorded"):
        return
    online["recorded"] = True
    user, amount = meta["users"].get(uid, {}), prize()["toman"]
    meta["winners"].append({"id": uid, "name": user.get("name", ""), "username": user.get("username", ""),
                            "country": online["players"][uid]["name"], "toman": amount, "at": int(time.time())})
    await save()
    toman = f" ({amount:,} تومان)" if amount else ""
    message = (f"You won the 24h match! Prize: ${PRIZE_USD}. The admin will contact you." if user.get("lang") == "en"
               else f"تو برنده مسابقه ۲۴ ساعته شدی! جایزه: {PRIZE_USD} دلار{toman}. ادمین برای پرداخت با تو تماس می‌گیرد.")
    handle = f"@{user['username']}" if user.get("username") else "بدون یوزرنیم"
    for chat, text in ((uid, message), (ADMIN, f"برنده مسابقه ۲۴ ساعته: {user.get('name', '')} ({handle})\n"
                                              f"شناسه: {uid}\nجایزه: {PRIZE_USD} دلار{toman}")):
        if chat:
            try:
                await bot.send_message(int(chat), text)
            except Exception as e:
                print("prize notify failed:", e)


@dp.message(Command("winners"), is_admin)
async def winners(m: Message):
    rows = [f"{time.strftime('%Y-%m-%d', time.gmtime(w['at'] + 12600))} | {w['id']} | @{w['username'] or '-'} | {w['country']}"
            for w in meta["winners"][-20:]]
    await m.answer("\n".join(rows) or "هنوز برنده‌ای ثبت نشده.")


@dp.message(Command("rate"), is_admin)
async def set_rate(m: Message, command: CommandObject):
    arg = (command.args or "").strip().replace(",", "")
    if arg == "auto":
        meta["rate"] = None
        await refresh_rate()
    elif arg.isdigit():
        meta["rate"] = {"value": int(arg), "at": int(time.time()), "manual": True}
    value = prize()["toman"]
    await m.answer((f"قیمت دلار: {value:,} تومان" if value else "قیمت دلار در دسترس نیست.")
                   + "\nثبت دستی تا ۲۴ ساعت: /rate 300000 ، خودکار: /rate auto")


ADMIN_COMMANDS = [("forcejoin", "عضویت اجباری کانال/گروه"), ("winners", "برندگان جایزه"), ("rate", "قیمت دلار"), ("stats", "آمار بات"), ("ban", "مسدود کردن: /ban 123"), ("unban", "رفع مسدودی: /unban 123"),
                  ("banlist", "فهرست مسدودها"), ("broadcast", "پیام همگانی: /broadcast متن"),
                  ("backup", "دریافت فایل اطلاعات"), ("endmatch", "پایان مسابقه: /endmatch quick یا prize"), ("reset", "ریست همه بازی‌ها")]


def stats_text():
    now = time.time()
    users = meta["users"].values()
    def describe(s):
        state = "در جریان" if s["end"] is not None and s["winner"] is None else "منتظر شروع"
        return f"{state}، {len(s['players'])} بازیکن"

    return "\n".join([
        f"کل کاربران: {len(users)}",
        f"فعال در ۲۴ ساعت: {sum(now - u['last'] < 86400 for u in users)}",
        f"کاربر تازه در ۲۴ ساعت: {sum(now - u['first'] < 86400 for u in users)}",
        f"مسابقه ۲۴ ساعته: {describe(online)}",
        f"مسابقه سریع: {describe(quick)}",
        f"در صف عضوگیری: {len(meta['waiting'])}",
        f"تمرین‌های در حافظه: {len(solo)}",
        f"مسدودها: {len(meta['banned'])}",
    ])


@dp.message(Command("stats"), is_admin)
async def stats(m: Message):
    await m.answer(stats_text())


@dp.message(Command("ban"), is_admin)
async def ban(m: Message, command: CommandObject):
    uid = (command.args or "").strip()
    if not uid.isdigit() or int(uid) == ADMIN:
        return await m.answer("مثال: /ban 123456789")
    async with lock:
        if uid not in meta["banned"]:
            meta["banned"].append(uid)
        for s in (online, quick):
            for cell, owner in list(s["cells"].items()):
                if owner == uid:
                    del s["cells"][cell]
            s["parts"] = {c: p for c, p in s.get("parts", {}).items() if p["uid"] != uid}
            s["marches"] = [x for x in s["marches"] if x["from"] != uid]
            s["battles"] = [x for x in s["battles"] if uid not in (x["from"], x["owner"])]
    await save()
    await m.answer(f"{uid} مسدود شد.")


@dp.message(Command("unban"), is_admin)
async def unban(m: Message, command: CommandObject):
    uid = (command.args or "").strip()
    if uid not in meta["banned"]:
        return await m.answer("این شناسه مسدود نیست.")
    meta["banned"].remove(uid)
    await save()
    await m.answer(f"{uid} آزاد شد.")


@dp.message(Command("banlist"), is_admin)
async def banlist(m: Message):
    await m.answer("\n".join(meta["banned"]) or "فهرست خالی است.")


@dp.message(Command("broadcast"), is_admin)
async def broadcast(m: Message, command: CommandObject):
    if not command.args:
        return await m.answer("مثال: /broadcast مسابقه تازه شروع شد")
    sent = 0
    for uid in list(meta["users"]):
        if uid in meta["banned"]:
            continue
        try:
            await bot.send_message(int(uid), command.args)
            sent += 1
        except Exception as e:
            print("broadcast failed:", e)
        await asyncio.sleep(0.05)  # محدودیت سرعت تلگرام
    await m.answer(f"برای {sent} نفر فرستاده شد.")


async def send_backup():
    await save()
    rows = await pool.fetch("SELECT key, data FROM kv")
    data = {"online": online, **{r["key"]: json.loads(r["data"]) for r in rows}}
    name = time.strftime("backup-%Y-%m-%d.json", time.gmtime(time.time() + 12600))
    await bot.send_document(ADMIN, BufferedInputFile(json.dumps(data, ensure_ascii=False).encode(), name))


@dp.message(Command("backup"), is_admin)
async def backup(m: Message):
    await send_backup()


@dp.message(Command("endmatch"), is_admin)
async def endmatch(m: Message, command: CommandObject):
    target = {"quick": quick, "prize": online}.get((command.args or "").strip())
    if target is None:
        return await m.answer("/endmatch quick  یا  /endmatch prize (برنده جایزه همین حالا اعلام می‌شود)")
    async with lock:
        if target["end"] is None or target["winner"] is not None:
            return await m.answer("مسابقه‌ای در جریان نیست.")
        target["end"] = time.time()
    await m.answer("مسابقه تمام می‌شود.")


@dp.message(Command("reset"), is_admin)
async def reset(m: Message, command: CommandObject):
    global online, quick
    if command.args != "yes":
        return await m.answer("همه بازی‌ها پاک می‌شوند (کاربران و مسدودها می‌مانند). برای تأیید: /reset yes")
    await send_backup()  # قبل از پاک کردن، نسخه پشتیبان
    async with lock:
        online, quick = game.new_state("online"), game.new_state("quick")
        solo.clear()
        meta["waiting"] = []
        await pool.execute("DELETE FROM kv WHERE key LIKE 'solo:%'")
        for key in [k for k in saved if k.startswith("solo:")]:
            del saved[key]
    await save()
    await m.answer("ریست شد.")


async def put(key, data):
    if saved.get(key) == data:
        return
    if key == "online":
        await pool.execute("UPDATE world SET data=$1 WHERE id=1", data)
    else:
        await pool.execute("INSERT INTO kv VALUES ($1, $2) ON CONFLICT (key) DO UPDATE SET data=$2", key, data)
    saved[key] = data


async def save():
    """هر چیزی که عوض شده در دیتابیس نوشته می‌شود."""
    async with lock:
        items = [("online", json.dumps(online)), ("quick", json.dumps(quick)), ("meta", json.dumps(meta))]
        items += [(f"solo:{uid}", json.dumps(s)) for uid, (s, _) in solo.items()]
        for key, data in items:
            await put(key, data)


last_sent = {}


async def notify(notes):
    """فقط پیام‌های مهم مسابقه آنلاین، و نه بیشتر از هر ۳۰ ثانیه یکی."""
    for uid, text in notes:
        important = (text.startswith(("هشدار", "مسابقه", "آژیر", "نبرد در خاک")) or "پیشنهاد دوستی" in text
                     or "تو را فتح کرد" in text)
        if not important or time.time() - last_sent.get(uid, 0) < 30:
            continue
        last_sent[uid] = time.time()
        try:
            await bot.send_message(int(uid), i18n.text(text, lang_of(uid)), reply_markup=keyboard(lang_of(uid)))
        except Exception as e:
            print("notify failed:", e)


ACTIONS = ("view", "join", "build", "attack", "strike", "reinforce", "retreat", "friend", "decline", "break", "restart")


def apply(s, uid, action, a, now):
    if action == "join":
        game.join(s, uid, a["name"], a["cell"], now)
    elif action == "build":
        game.build(s, uid, a["cell"], a["kind"], a["lon"], a["lat"], now)
    elif action == "attack":
        game.attack(s, uid, a["cell"], a["n"], a["kind"], now, a["lon"] or None, a["lat"] or None)
    elif action == "strike":
        game.strike(s, uid, a["cell"], a["kind"], a["lon"], a["lat"], now)
    elif action == "reinforce":
        game.reinforce(s, uid, a["cell"], a["n"], now)
    elif action == "retreat":
        game.retreat(s, uid, a["cell"], now)
    elif action == "friend":
        game.befriend(s, uid, a["other"], now)
    elif action == "decline":
        game.decline(s, uid, a["other"], now)
    elif action == "break":
        game.unfriend(s, uid, a["other"], now)


async def api(request: web.Request):
    global online, quick
    try:
        body = await request.json()
        user = verify(body.get("initData", ""), TOKEN)
        action, mode = body.get("action"), body.get("mode")
        lang = "en" if body.get("lang") == "en" else "fa"
        a = {"n": int(body.get("n") or 0), "cell": int(body.get("cell") or 0), "other": str(body.get("other")),
             "kind": str(body.get("kind")), "name": str(body.get("name") or ""),
             "lon": float(body.get("lon") or 0), "lat": float(body.get("lat") or 0)}
        if action not in ACTIONS or mode not in ("solo", "quick", "online") or not all(map(math.isfinite, (a["lon"], a["lat"]))):
            raise ValueError
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return web.json_response({"error": "درخواست نامعتبر / Invalid request"}, status=400)
    if not user:
        return web.json_response({"error": i18n.text("از داخل تلگرام وارد شو", lang)}, status=401)
    uid = str(user["id"])
    if uid in meta["banned"]:
        return web.json_response({"error": i18n.text("دسترسی تو مسدود شده است", lang)}, status=403)

    gaps = await missing_channels(uid)
    if gaps:
        return web.json_response({"error": i18n.text("اول در کانال‌های زیر عضو شو", lang), "join": gaps}, status=403)

    async with lock:
        now = time.time()
        info = meta["users"].setdefault(uid, {"first": now, "last": now})
        info["last"], info["name"], info["lang"] = int(now), user.get("first_name", ""), lang
        info["username"] = user.get("username", "")
        if mode == "solo" and uid not in solo:  # بعد از آپدیت، تمرین از دیتابیس برمی‌گردد
            data = await pool.fetchval("SELECT data FROM kv WHERE key=$1", f"solo:{uid}")
            if data and json.loads(data).get("v") == game.VERSION:
                solo[uid] = (json.loads(data), now)
        s = online if mode == "online" else quick if mode == "quick" else solo.get(uid, (None, 0))[0]
        # تمرین را هر وقت بخواهی از نو شروع می‌کنی؛ آنلاین فقط بعد از پایان
        if s is None or (action == "restart" and (mode == "solo" or s["winner"] is not None)):
            s = game.new_state(mode)
        game.resolve(s, now)
        error = None
        try:
            if uid in s["players"]:
                game.produce(s, uid, now)
            apply(s, uid, action, a, now)
        except game.LateJoin as e:
            error = str(e)
            if uid not in meta["waiting"]:  # فقط مسابقه سریع
                meta["waiting"].append(uid)
        except game.GameError as e:
            error = str(e)
        notes = game.collect(s, now)
        if mode == "online":
            online = s
        elif mode == "quick":
            quick = s
        else:
            solo[uid] = (s, now)
            notes = []
        result = {"error": i18n.text(error, lang)} if error else i18n.view(game.view(s, uid, now), lang)
        if mode == "online" and not error:
            result["prize"] = prize()
    await record_prize()
    asyncio.create_task(notify(notes))
    response = web.json_response(result)
    response.enable_compression()
    return response


async def shapes(_):
    response = web.json_response(world.SHAPES, headers={"Cache-Control": "max-age=3600"})
    response.enable_compression()
    return response


async def prize_info(_):
    return web.json_response(prize())


async def index(_):
    return web.FileResponse(Path(__file__).parent / "static" / "index.html", headers={"Cache-Control": "no-cache"})


rate_tried = [0]


async def ticker():
    last_save = 0
    while True:
        try:
            async with lock:
                now = time.time()
                notes = []
                for s in (online, quick):
                    game.resolve(s, now)
                    notes += game.collect(s, now)
                waiting = []
                if quick["winner"] is not None and meta["waiting"]:
                    waiting, meta["waiting"] = meta["waiting"], []
            await record_prize()
            await notify(notes)
            if now - (meta["rate"] or {}).get("at", 0) > 1800 and now - rate_tried[0] > 1800:
                rate_tried[0] = now
                asyncio.create_task(refresh_rate())
            for uid in waiting:
                try:
                    text = "عضوگیری مسابقه تازه باز شد. وارد شو و کشورت را بگیر."
                    await bot.send_message(int(uid), i18n.text(text, lang_of(uid)), reply_markup=keyboard(lang_of(uid)))
                except Exception as e:
                    print("notify failed:", e)
            if now - last_save >= 10:
                await save()
                last_save = now
                # تمرین‌های بیکار از حافظه خارج می‌شوند (در دیتابیس می‌مانند)
                for uid in [u for u, (_, used) in solo.items() if now - used > 1800]:
                    del solo[uid]
                    saved.pop(f"solo:{uid}", None)
            day = time.strftime("%Y-%m-%d", time.gmtime(now + 12600))       # وقت تهران
            if ADMIN and time.gmtime(now + 12600).tm_hour == 2 and meta["backup_day"] != day:
                await send_backup()
                meta["backup_day"] = day
        except Exception as e:
            print("tick failed:", repr(e))
        await asyncio.sleep(2)


async def main():
    global pool, online, quick
    await asyncio.to_thread(world.download)  # مرزهای واقعی
    pool = await asyncpg.create_pool(DB)
    await pool.execute("CREATE TABLE IF NOT EXISTS world (id int PRIMARY KEY, data text NOT NULL)")
    await pool.execute("INSERT INTO world VALUES (1, $1) ON CONFLICT DO NOTHING", json.dumps(game.new_state("online")))
    await pool.execute("CREATE TABLE IF NOT EXISTS kv (key text PRIMARY KEY, data text NOT NULL)")
    meta.update(json.loads(await pool.fetchval("SELECT data FROM kv WHERE key='meta'") or "{}"))
    online = json.loads(await pool.fetchval("SELECT data FROM world WHERE id=1"))
    quick = json.loads(await pool.fetchval("SELECT data FROM kv WHERE key='quick'") or "null")

    def usable(s, mode):  # ذخیره قوانین قدیمی کنار گذاشته می‌شود
        return s and s.get("v") == game.VERSION and s.get("rules") == 2 and s.get("mode") == mode

    online = online if usable(online, "online") else game.new_state("online")
    quick = quick if usable(quick, "quick") else game.new_state("quick")
    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/map", shapes), web.get("/prize", prize_info), web.post("/api", api)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", 8080))).start()
    task = asyncio.create_task(ticker())
    await bot.set_my_commands([BotCommand(command="start", description="شروع بازی"),
                               BotCommand(command="help", description="راهنما")])
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="نقشه", web_app=WebAppInfo(url=URL)))
    if ADMIN:
        try:  # منوی آبی ادمین: فهرست دستورها
            commands = [("start", "شروع بازی"), ("help", "راهنما")] + ADMIN_COMMANDS
            await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in commands],
                                      scope=BotCommandScopeChat(chat_id=ADMIN))
            await bot.set_chat_menu_button(chat_id=ADMIN, menu_button=MenuButtonCommands())
        except Exception as e:
            print("admin menu failed (first send /start to the bot):", e)
    try:
        await dp.start_polling(bot)
    finally:
        await save()  # هنگام آپدیت، آخرین وضعیت ذخیره می‌شود


if __name__ == "__main__":
    asyncio.run(main())
