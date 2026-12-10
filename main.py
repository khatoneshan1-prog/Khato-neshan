import asyncio
import json
import math
import os
import random
import re
import time
import urllib.request
from pathlib import Path

import asyncpg
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BotCommand, BotCommandScopeChat, BufferedInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, LabeledPrice, MenuButtonCommands, MenuButtonWebApp, Message, WebAppInfo)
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
rooms = {}             # بازی با دوست: کد اتاق -> (state, آخرین استفاده)
BOT_NAME = ""
meta = {"users": {}, "banned": [], "waiting": [], "backup_day": "", "winners": [], "rate": None, "force": [], "prizes": [1, 0, 0], "reports": [], "paid_ids": []}
ADMIN_URL = os.environ["WEBAPP_URL"].rstrip("/") + "/admin"
RATE_URL = os.getenv("RATE_URL", "https://arzdigital.com/currencies/united-states-dollar/")
RATE_FALLBACK = ["https://alanchand.com/"]
saved = {}             # آخرین نسخه ذخیره‌شده هر کلید
LINE = "──────────────"
WELCOME = (
    "⚔️ <b>𓆩 خط‌ونشان 𓆪</b>\n┈┈┈┈┈┈┈┈┈┈\n"
    "🌍 نبرد قلمرو روی کره زمین\n\n"
    "⌖ تصاحب کشور و ساخت زیرساخت\n"
    "⚙️ مسابقه سریع ۱۵ دقیقه‌ای و رقابت آنلاین\n"
    "🏆 مسابقه ۲۴ ساعته با جایزه دلاری\n"
    "💎 دریافت جم رایگان روزانه\n\n"
    "┈┈┈┈┈┈┈┈┈┈\n⚔️ برای شروع، دکمه زیر را بزن."
)
HELP = (
    "<b>راهنمای خط‌ونشان</b>\n" + LINE + "\n\n"
    "<b>حالت‌های بازی</b>\n"
    "• مسابقه سریع: ۱۵ دقیقه، بدون جایزه، هر وقت خواستی\n"
    "• مسابقه ۲۴ ساعته: جایزه ۱ دلار برای نفر اول، ورود وسط بازی آزاد\n\n"
    "<b>پایه‌های بازی</b>\n"
    "• زیرساخت: نوعش را انتخاب کن و جایش را روی خاک خودت لمس کن\n"
    "• حمله: زمینی از مرز، دریایی با بندر، هوایی با پایگاه\n"
    "• موشک و بمب اتمی: سکوی موشک می‌خواهد و جای سوخته می‌ماند\n"
    "• دوستی: صادرات را باز می‌کند، ولی خیانت همیشه ممکن است\n"
    "• برنده: بیشترین درصد خاک در پایان\n\n"
    "<b>جم و لیگ</b>\n"
    "• ورود روزانه و دعوت دوست جم می‌دهد\n"
    "• با جم، طرح و رنگ ویژه برای کشورت می‌خری و سپر فعال می‌کنی\n"
    "• نتیجه هر مسابقه کاپ می‌دهد\n\n"
    "/profile حساب من   ·   /invite دعوت دوست"
)
WELCOME_EN = ("⚔️ <b>𓆩 Khat-o-Neshan 𓆪</b>\n┈┈┈┈┈┈┈┈┈┈\n🌍 Territory war on planet Earth\n\n"
              "⌖ Claim a country and build infrastructure\n⚙️ Practise vs bots or compete online\n"
              "🏆 24h match with a dollar prize\n💎 Free daily gems\n\n┈┈┈┈┈┈┈┈┈┈\n⚔️ Tap the button below to start.")
HELP_EN = ("<b>How to play</b>\n" + LINE + "\n\n"
           "<b>Modes</b>\n• Practice vs bots: 15 min, anytime\n• Quick online: 15 min, no prize\n"
           "• 24h match: $1 prize for first place, join anytime\n\n"
           "<b>Basics</b>\n• Building: pick a type, place it on your land\n• Attack by land, sea (port) or air (airbase)\n"
           "• Missiles and nukes scorch the ground\n• Alliances open exports, betrayal is always possible\n"
           "• Winner: most land at the end\n\n"
           "<b>Gems and leagues</b>\n• Daily login and invites earn gems\n• Spend them on patterns, colours and shields\n"
           "• Every match earns trophies\n\n/profile my account   ·   /invite invite a friend")


def keyboard(lang, admin=False, room=None):
    en = lang == "en"
    play = URL + (f"?room={room}" if room else "")
    rows = [[InlineKeyboardButton(text=("Join the game" if en else "ورود به بازی دوستت") if room else "Enter the battlefield" if en else "ورود به میدان نبرد", web_app=WebAppInfo(url=play))],
            [InlineKeyboardButton(text="Shop and league" if en else "فروشگاه و لیگ", web_app=WebAppInfo(url=URL)),
             InlineKeyboardButton(text="Guide" if en else "راهنما", callback_data="help")]]
    if admin:
        rows.append([InlineKeyboardButton(text="پنل مدیریت", web_app=WebAppInfo(url=ADMIN_URL))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "help")
async def help_button(c):
    lang = lang_of(c.from_user.id)
    await c.message.answer(HELP_EN if lang == "en" else HELP, reply_markup=keyboard(lang), parse_mode="HTML")
    await c.answer()


def lang_of(uid):
    return meta["users"].get(str(uid), {}).get("lang")


@dp.message(CommandStart())
async def start(m: Message, command: CommandObject):
    if str(m.from_user.id) in meta["banned"]:
        return
    now = int(time.time())
    uid = str(m.from_user.id)
    new = uid not in meta["users"]
    meta["users"].setdefault(uid, {"first": now, "last": now, "name": m.from_user.first_name})
    code = (command.args or "")
    if new and code.startswith("ref_") and code[4:] != uid and code[4:] in meta["users"]:
        meta["users"][uid]["ref_by"] = code[4:]   # پاداش وقتی پرداخت می‌شود که دوست واقعاً وارد بازی شود
    lang = lang_of(m.from_user.id)  # قبل از انتخاب زبان، هر دو متن
    if code.startswith("room_") and code[5:].isalnum():   # دعوت به بازی خصوصی
        text = ("Your friend invited you to a private match. Bots fill the rest of the map." if lang == "en"
                else "دوستت تو را به یک بازی خصوصی دعوت کرده است.\nدکمه زیر را بزن و کشورت را انتخاب کن.")
        return await m.answer(text, reply_markup=keyboard(lang, False, code[5:]))
    body = WELCOME_EN if lang == "en" else WELCOME if lang == "fa" else f"{WELCOME}\n\n{WELCOME_EN}"
    await m.answer(body, reply_markup=keyboard(lang, m.from_user.id == ADMIN), parse_mode="HTML")


@dp.message(Command("help"))
async def help_(m: Message):
    lang = lang_of(m.from_user.id)
    await m.answer(HELP_EN if lang == "en" else HELP, reply_markup=keyboard(lang), parse_mode="HTML")


@dp.pre_checkout_query()
async def pre_checkout(q):
    parts = (q.invoice_payload or "").split(":")
    await q.answer(ok=len(parts) == 3 and parts[0] == "gems" and parts[2] in PACKS and parts[1] == str(q.from_user.id),
                   error_message="پرداخت معتبر نیست")


@dp.message(F.successful_payment)
async def paid_gems(m: Message):
    pay = m.successful_payment
    _, uid, pack = pay.invoice_payload.split(":")
    if pay.telegram_payment_charge_id in meta["paid_ids"] or pack not in PACKS:
        return
    meta["paid_ids"] = (meta["paid_ids"] + [pay.telegram_payment_charge_id])[-500:]
    info = meta["users"].setdefault(uid, {"first": time.time(), "last": time.time()})
    info["gems"] = info.get("gems", 0) + PACKS[pack][0]
    await save()
    en = lang_of(uid) == "en"
    await m.answer(f"{PACKS[pack][0]} gems added to your account. Thank you!" if en else f"{PACKS[pack][0]} جم به حسابت اضافه شد. ممنون از حمایتت!")
    if ADMIN:
        try:
            await bot.send_message(ADMIN, f"خرید جم: کاربر {uid}، بسته {PACKS[pack][0]} جم، {PACKS[pack][1]} ستاره")
        except Exception:
            pass


@dp.message(Command("profile"))
async def profile_card(m: Message):
    uid = str(m.from_user.id)
    info = meta["users"].get(uid)
    if not info or uid in meta["banned"]:
        return await m.answer("اول /start را بزن.")
    en, points = lang_of(uid) == "en", info.get("points", 0)
    league = (["Bronze", "Silver", "Gold", "Diamond", "Legend"] if en else ["برنز", "نقره", "طلا", "الماس", "لجند"])[league_of(points)]
    need = next((n for n in LEAGUES if n > points), None)
    rows = ([f"<b>Your account</b>\n{LINE}", f"• Gems: <b>{info.get('gems', 0)}</b>", f"• League: <b>{league}</b> · {points} trophies",
             f"• Wins: {info.get('wins', 0)} · Login streak: {info.get('streak', 0)} days", f"• Invites: {info.get('refs', 0)}"] if en else
            [f"<b>حساب من</b>\n{LINE}", f"• جم: <b>{info.get('gems', 0)}</b>", f"• لیگ: <b>{league}</b> · {points} کاپ",
             f"• برد: {info.get('wins', 0)} · ورود پیاپی: {info.get('streak', 0)} روز", f"• دعوت موفق: {info.get('refs', 0)}"])
    if need:
        rows.append(f"• {need - points} trophies to the next league" if en else f"• {need - points} کاپ تا لیگ بعدی")
    await m.answer("\n".join(rows), reply_markup=keyboard(lang_of(uid)), parse_mode="HTML")


@dp.message(Command("invite"))
async def invite_card(m: Message):
    username = (await bot.me()).username
    link = f"https://t.me/{username}?start=ref_{m.from_user.id}"
    en = lang_of(m.from_user.id) == "en"
    share = f"https://t.me/share/url?url={link}&text=" + ("Let's play Khat-o-Neshan!" if en else "بیا خط‌ونشان بازی کنیم!")
    text = (f"<b>Invite friends</b>\n{LINE}\nYou and your friend get gems once they join a match ({REF_GEMS} for you).\n\n{link}" if en else
            f"<b>دعوت دوست</b>\n{LINE}\nوقتی دوستت وارد یک مسابقه شود، تو {REF_GEMS} جم و او {REF_FRIEND_GEMS} جم می‌گیرد.\n\n{link}")
    await m.answer(text, parse_mode="HTML", disable_web_page_preview=True,
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Share" if en else "ارسال برای دوستان", url=share)]]))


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


async def force_add(target, link=None):
    """چت را به فهرست عضویت اجباری اضافه می‌کند. خروجی: (موفق؟، پیام)."""
    target = int(target) if str(target).lstrip("-").isdigit() else str(target)
    try:
        chat = await bot.get_chat(target)
    except Exception as e:
        return False, f"این چت پیدا نشد یا بات داخلش نیست: {e}"
    link = link or (f"https://t.me/{chat.username}" if chat.username else "")
    if not link:
        return False, "این چت خصوصی است؛ لینک دعوتش را هم بده."
    try:
        me = await bot.get_chat_member(chat.id, bot.id)
        if me.status not in ("administrator", "creator"):
            return False, "اول بات را در آن چت ادمین کن، بعد دوباره امتحان کن."
    except Exception as e:
        return False, f"بات به این چت دسترسی ندارد: {e}"
    meta["force"] = [c for c in meta["force"] if c["id"] != chat.id] + [{"id": chat.id, "title": chat.title or str(chat.id), "link": link}]
    member_cache.clear()
    await save()
    return True, f"اضافه شد: {chat.title}"


async def force_remove(chat_id):
    meta["force"] = [c for c in meta["force"] if str(c["id"]) != str(chat_id)]
    member_cache.clear()
    await save()


@dp.message(Command("forcejoin"), is_admin)
async def forcejoin(m: Message, command: CommandObject):
    parts = (command.args or "").split()
    usage = ("عضویت اجباری (بات باید در آن کانال یا گروه ادمین باشد):\n"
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
    if parts[0] not in ("add", "remove"):   # «/forcejoin @channel» هم یعنی افزودن
        parts = ["add"] + parts
    if len(parts) < 2:
        return await m.answer(usage)
    if parts[0] == "remove":
        try:
            chat = await bot.get_chat(int(parts[1]) if parts[1].lstrip("-").isdigit() else parts[1])
            await force_remove(chat.id)
        except Exception:
            return await m.answer("پیدا نشد.")
        return await m.answer("حذف شد.")
    ok, text = await force_add(parts[1], parts[2] if len(parts) > 2 else None)
    await m.answer(text + (f"\nتعداد قفل‌ها: {len(meta['force'])}" if ok else ""))


# ---------- قیمت دلار و جایزه ----------
def read_rate(html):
    """قیمت دلار به تومان را از صفحه بیرون می‌کشد (تومان یا ریال، متن یا JSON)."""
    digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹٬،", "0123456789,,")
    text = html.translate(digits)
    candidates = [int(f[1].replace(",", "")) for f in re.finditer(r"قیمت دلار[^<>\"]{0,80}?([0-9][0-9,]{4,10})\s*تومان", text)]
    for found in re.finditer(r"([0-9][0-9,]{4,11})\s*(?:<[^>]{0,40}>\s*){0,3}(تومان|ریال)", text):
        value = int(found[1].replace(",", ""))
        candidates.append(value // 10 if found[2] == "ریال" else value)
    for found in re.finditer(r"(?:toman|irt|price_irt|priceToman|price)[\"']?\s*[:=]\s*[\"']?([0-9][0-9,.]{4,11})", text, re.I):
        try:
            candidates.append(int(float(found[1].replace(",", ""))))
        except ValueError:
            pass
    return next((v for v in candidates if 50_000 <= v <= 3_000_000), None)


def download_rate():
    for url in [RATE_URL] + RATE_FALLBACK:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (khatoneshan-game)", "Accept-Language": "fa,en"})
            with urllib.request.urlopen(req, timeout=20) as r:
                value = read_rate(r.read().decode("utf-8", "ignore"))
            if value:
                return value
            print("rate: price not found on", url)
        except Exception as e:
            print("rate failed:", url, repr(e))
    return None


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
    """جایزه نفرهای اول تا سوم؛ مبلغ‌ها را ادمین تعیین می‌کند."""
    rate = meta["rate"]
    fresh = rate and time.time() - rate["at"] < 86400   # قیمت کهنه نشان داده نمی‌شود
    prizes = (list(meta.get("prizes") or [1]) + [0, 0, 0])[:3]
    places = [{"usd": u, "toman": int(rate["value"] * u) if fresh and u else None} for u in prizes]
    return {"usd": prizes[0], "toman": places[0]["toman"], "places": places}


async def record_prize():
    """برندگان مسابقه ۲۴ ساعته (نفر اول تا سوم) یک بار ثبت می‌شوند و خبرشان می‌رسد."""
    if online["winner"] is None or online.get("recorded"):
        return
    online["recorded"] = True
    places = prize()["places"]
    for place, uid in enumerate(game.ranking(online)[:3]):
        usd, toman = places[place]["usd"], places[place]["toman"]
        if not usd:
            continue
        user = meta["users"].get(uid, {})
        meta["winners"].append({"id": uid, "name": user.get("name", ""), "username": user.get("username", ""), "place": place + 1,
                                "country": online["players"][uid]["name"], "usd": usd, "toman": toman, "at": int(time.time())})
        money = f" ({toman:,} تومان)" if toman else ""
        message = (f"You placed #{place + 1} in the 24h match! Prize: ${usd:g}. The admin will contact you." if user.get("lang") == "en"
                   else f"تو در مسابقه ۲۴ ساعته نفر {place + 1} شدی! جایزه: {usd:g} دلار{money}. ادمین برای پرداخت با تو تماس می‌گیرد.")
        handle = f"@{user['username']}" if user.get("username") else "بدون یوزرنیم"
        for chat, text in ((uid, message), (ADMIN, f"برنده مسابقه ۲۴ ساعته، نفر {place + 1}: {user.get('name', '')} ({handle})\n"
                                                  f"شناسه: {uid}\nجایزه: {usd:g} دلار{money}")):
            if chat:
                try:
                    await bot.send_message(int(chat), text)
                except Exception as e:
                    print("prize notify failed:", e)
    await save()


@dp.message(Command("gems"), is_admin)
async def give_gems(m: Message, command: CommandObject):
    parts = (command.args or "").split()
    if len(parts) != 2 or parts[0] not in meta["users"] or not parts[1].lstrip("-").isdigit():
        return await m.answer("/gems 123456 10  (شناسه و تعداد جم)")
    meta["users"][parts[0]]["gems"] = max(0, meta["users"][parts[0]].get("gems", 0) + int(parts[1]))
    await m.answer(f"موجودی: {meta['users'][parts[0]]['gems']} جم")


@dp.message(Command("winners"), is_admin)
async def winners(m: Message):
    rows = [f"{time.strftime('%Y-%m-%d', time.gmtime(w['at'] + 12600))} | {w['id']} | @{w['username'] or '-'} | {w['country']}" + (" | پرداخت شد" if w.get("paid") else "")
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


ADMIN_COMMANDS = [("panel", "پنل مدیریت (آمار، کاربران، مسابقه‌ها)"), ("stats", "آمار زنده"), ("broadcast", "پیام همگانی"),
                  ("ban", "مسدود کردن کاربر"), ("unban", "آزاد کردن کاربر"), ("banlist", "فهرست مسدودها"),
                  ("gems", "هدیه یا کسر جم"), ("forcejoin", "عضویت اجباری کانال و گروه"), ("rate", "قیمت دلار برای جایزه"),
                  ("winners", "برندگان جایزه"), ("endmatch", "پایان زودهنگام مسابقه"), ("backup", "فایل پشتیبان"),
                  ("reset", "شروع همه بازی‌ها از صفر")]


def stats_text():
    now = time.time()
    users = list(meta["users"].values())

    def describe(s):
        humans = sum(not p["bot"] for p in s["players"].values())
        running = s["end"] is not None and s["winner"] is None
        return ("در جریان" if running else "منتظر شروع") + f" · {humans} بازیکن"

    return "\n".join([
        f"<b>آمار خط‌ونشان</b>\n{LINE}",
        f"• کل کاربران: <b>{len(users)}</b>",
        f"• فعال در ۲۴ ساعت: <b>{sum(now - u['last'] < 86400 for u in users)}</b>",
        f"• کاربر تازه در ۲۴ ساعت: <b>{sum(now - u['first'] < 86400 for u in users)}</b>",
        f"• مسابقه ۲۴ ساعته: {describe(online)}",
        f"• مسابقه سریع: {describe(quick)}",
        f"• در صف عضوگیری: {len(meta['waiting'])}",
        f"• جم در گردش: {sum(u.get('gems', 0) for u in users)}",
        f"• مسدودها: {len(meta['banned'])}",
    ])


@dp.message(Command("panel"), is_admin)
async def panel(m: Message):
    await m.answer("پنل مدیریت آماده است.", reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="باز کردن پنل", web_app=WebAppInfo(url=ADMIN_URL))]]))


@dp.message(Command("stats"), is_admin)
async def stats(m: Message):
    await m.answer(stats_text(), parse_mode="HTML")


@dp.message(Command("ban"), is_admin)
async def ban(m: Message, command: CommandObject):
    uid = (command.args or "").strip()
    if not uid.isdigit() or int(uid) == ADMIN:
        return await m.answer("مثال: /ban 123456789")
    await do_ban(uid)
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
        online, quick = new_night(time.time()), game.new_state("quick")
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
        items += [(f"room:{code}", json.dumps(s)) for code, (s, _) in rooms.items()]
        for key, data in items:
            await put(key, data)


last_sent = {}


async def notify(notes):
    """فقط پیام‌های مهم مسابقه آنلاین، و نه بیشتر از هر ۳۰ ثانیه یکی."""
    for uid, text in notes:
        important = (text.startswith(("هشدار", "مسابقه", "آژیر", "نبرد در خاک")) or "پیشنهاد دوستی" in text
                     or "تو را فتح کرد" in text)
        urgent = text.startswith(("آژیر", "مسابقه تمام شد", "هشدار: ناوگان", "هشدار: جنگنده")) or "فتح کرد" in text
        if not important or time.time() - last_sent.get(uid, 0) < (8 if urgent else 30):
            continue
        last_sent[uid] = time.time()
        try:
            await bot.send_message(int(uid), i18n.text(text, lang_of(uid)), reply_markup=keyboard(lang_of(uid)))
        except Exception as e:
            print("notify failed:", e)


ACTIONS = ("view", "join", "build", "attack", "strike", "reinforce", "retreat", "friend", "decline", "break", "restart",
           "shield", "say", "liberate", "report", "room_new")

# ---------- جم، فروشگاه، لیگ، دعوت ----------
LEAGUES = [0, 300, 900, 2000, 4000]                      # برنز، نقره، طلا، الماس، لجند
POINTS = [30, 20, 12, 8, 8, 8, 8, 8, 8, 8]              # امتیاز رتبه‌های ۱ تا ۱۰؛ بقیه ۲
SHOP = {"pat_stripes": 15, "pat_dots": 15, "pat_grid": 20, "pat_waves": 20, "pat_chevron": 25, "pat_stars": 30,
        "pat_hex": 30, "pat_diamond": 30, "pat_zigzag": 25,
        "col_gold": 12, "col_crimson": 12, "col_emerald": 12, "col_violet": 12, "col_cyan": 12, "col_rose": 12,
        "glow_neon": 40, "glow_fire": 40, "glow_gold": 40, "glow_royal": 40, "glow_emerald": 45, "glow_ice": 45, "glow_crimson": 45,
        "title_wolf": 40, "title_eagle": 40, "title_lion": 45, "title_dragon": 55, "title_rocket": 45, "title_skull": 50, "title_fire": 50, "title_bolt": 60,
        "namec_gold": 25, "namec_cyan": 25, "namec_pink": 25, "namec_lime": 25, "namec_violet": 30, "namec_fire": 35,
        "trail_blue": 30, "trail_green": 30, "trail_gold": 30, "trail_pink": 30, "trail_ice": 40, "trail_violet": 40, "trail_inferno": 55}
PACKS = {"g10": (10, 5), "g30": (30, 15), "g50": (50, 25), "g100": (100, 50), "g300": (300, 150), "g700": (700, 350)}   # جم و بهای آن به ستاره تلگرام
REF_GEMS, REF_FRIEND_GEMS, REF_LIMIT = 3, 2, 30
NICK_COST = 20      # بار دوم به بعد تغییر نام جم می‌خواهد
top_cache = [0, []]


def league_of(points):
    return max(i for i, need in enumerate(LEAGUES) if points >= need)


def tehran_day(now):
    return time.strftime("%Y-%m-%d", time.gmtime(now + 12600))


def claim_daily(info, now):
    """پاداش ورود روزانه: فقط ۱ جم."""
    today = tehran_day(now)
    if info.get("daily") == today:
        return 0
    info["streak"] = info.get("streak", 0) + 1 if info.get("daily") == tehran_day(now - 86400) else 1
    gain = 1
    info["gems"] = info.get("gems", 0) + gain
    info["daily"] = today
    return gain


def settle(s):
    """پایان مسابقه آنلاین: امتیاز لیگ و جم به هر بازیکن واقعی (فقط یک بار)."""
    if s["mode"] in ("solo", "friend") or s["winner"] is None or s.get("settled"):
        return []
    s["settled"] = True
    order = game.ranking(s)
    big = 2 if s["mode"] == "online" else 1
    notes = []
    for uid, p in s["players"].items():
        info = meta["users"].get(uid)
        if p["bot"] or info is None:
            continue
        rank = order.index(uid) + 1 if uid in order else len(order) + 1
        points = (POINTS[rank - 1] if rank <= len(POINTS) else 2) * big
        gems = 0
        if rank == 1:
            gems = 10 if big == 2 else 2
            info["wins"] = info.get("wins", 0) + 1
        elif rank <= 3:
            gems = 4 if big == 2 else 0
        info["points"] = info.get("points", 0) + points
        info["gems"] = info.get("gems", 0) + gems
        s.setdefault("earned", {})[uid] = [rank, points, gems]
        notes.append((uid, f"مسابقه تمام شد. رتبه تو: {rank}، {points} کاپ و {gems} جم گرفتی."))
    return notes


def drain_gems(s):
    """جم‌هایی که از گنج به دست آمده به حساب بازیکن می‌رود."""
    for uid, n in s.pop("gem_drops", []):
        if uid in meta["users"]:
            meta["users"][uid]["gems"] = meta["users"][uid].get("gems", 0) + n


def pay_referral(uid):
    """وقتی دعوت‌شده برای اولین بار وارد بازی شد، هر دو جم می‌گیرند."""
    info = meta["users"].get(uid, {})
    boss = meta["users"].get(info.get("ref_by", ""))
    if not boss or info.get("ref_paid") or boss.get("refs", 0) >= REF_LIMIT:
        return None
    info["ref_paid"] = True
    boss["refs"] = boss.get("refs", 0) + 1
    boss["gems"] = boss.get("gems", 0) + REF_GEMS
    info["gems"] = info.get("gems", 0) + REF_FRIEND_GEMS
    return info["ref_by"]


async def dm(uid, fa, en):
    try:
        await bot.send_message(int(uid), en if lang_of(uid) == "en" else fa)
    except Exception as e:
        print("dm failed:", e)


def board(now):
    if now - top_cache[0] > 20:
        rows = sorted(((i["points"], i.get("name", ""), u) for u, i in meta["users"].items() if i.get("points")), reverse=True)
        top_cache[:] = [now, rows]
    return top_cache[1]


def report_message(s, uid, mode, msg_id, now):
    """بازیکن پیام چت یک نفر دیگر را گزارش می‌کند؛ ادمین در بات و پنل می‌بیند."""
    msg = next((c for c in s.get("chat", []) if str(c["id"]) == msg_id), None)
    if not msg or msg["uid"] == uid or str(msg["uid"]).startswith("bot"):
        raise game.GameError("پیام پیدا نشد")
    key = f"{uid}|{mode}|{msg['id']}|{msg['text'][:24]}"
    if any(r.get("key") == key for r in meta["reports"]):
        raise game.GameError("این پیام را قبلاً گزارش کرده‌ای")
    sender = s["players"].get(msg["uid"], {})
    report = {"id": f"{int(now)}{random.randrange(100, 999)}", "by": uid, "target": msg["uid"], "text": msg["text"], "mode": mode,
              "at": int(now), "status": "open", "key": key, "tname": sender.get("name", "")}
    meta["reports"].append(report)
    del meta["reports"][:-300]
    asyncio.create_task(notify_report(report))


def report_line(r):
    target = meta["users"].get(r["target"], {})
    reporter = meta["users"].get(r["by"], {})
    return (f"<b>گزارش تخلف در چت</b>\n{LINE}\n"
            f"متخلف: {esc(r.get('tname') or target.get('name', ''))} (<code>{r['target']}</code>)\n"
            f"گزارش‌دهنده: {esc(reporter.get('name', ''))}\n"
            f"بازی: {r['mode']}\n\n«{esc(r['text'])}»")


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def notify_report(r):
    if not ADMIN:
        return
    rows = [[InlineKeyboardButton(text="مسدود دائم", callback_data=f"rp:{r['id']}:ban"),
             InlineKeyboardButton(text="محدودیت چت ۲۴ ساعت", callback_data=f"rp:{r['id']}:mute")],
            [InlineKeyboardButton(text="بی‌اثر", callback_data=f"rp:{r['id']}:skip"),
             InlineKeyboardButton(text="پنل مدیریت", web_app=WebAppInfo(url=ADMIN_URL))]]
    try:
        await bot.send_message(ADMIN, report_line(r), parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    except Exception as e:
        print("report notify failed:", e)


DECISIONS = {"ban": "کاربر مسدود شد", "mute": "چت کاربر ۲۴ ساعت محدود شد", "skip": "گزارش بی‌اثر شد"}


async def decide_report(rid, decision):
    report = next((r for r in meta["reports"] if r["id"] == rid), None)
    if not report or decision not in DECISIONS:
        return "گزارش پیدا نشد"
    if report["status"] != "open":
        return "این گزارش قبلاً بررسی شده است"
    report["status"] = decision
    target = report["target"]
    if decision == "ban" and not target.startswith("bot") and target != str(ADMIN):
        await do_ban(target)
    elif decision == "mute":
        meta["users"].setdefault(target, {"first": time.time(), "last": time.time()})["mute"] = int(time.time()) + 86400
        await dm(target, "به‌خاطر گزارش تخلف، چت تو ۲۴ ساعت محدود شد.", "Your chat is restricted for 24 hours after a report.")
    await save()
    if decision != "skip":
        await dm(report["by"], "گزارشت بررسی شد و اقدام لازم انجام شد. ممنون!", "Your report was reviewed and handled. Thanks!")
    return DECISIONS[decision]


@dp.callback_query(F.data.startswith("rp:"))
async def report_button(c):
    if c.from_user.id != ADMIN:
        return await c.answer()
    _, rid, decision = c.data.split(":")
    result = await decide_report(rid, decision)
    try:
        await c.message.edit_text(c.message.html_text + f"\n\n<b>نتیجه:</b> {result}", parse_mode="HTML")
    except Exception:
        pass
    await c.answer(result)


def log_name(uid, info, old):
    """هر نام‌گذاری و تغییر نام برای بررسی ادمین ثبت می‌شود."""
    meta.setdefault("namelog", []).append({"id": uid, "old": old, "new": info["nick"], "username": info.get("username", ""),
                                           "tg": info.get("tg", ""), "at": int(time.time())})
    del meta["namelog"][:-300]


def claim_nick(uid, info, name):
    """نام بازی یک‌بار انتخاب می‌شود؛ نباید فحش یا تکراری باشد."""
    name = " ".join(str(name).split())[:20]
    if len(name) < 2:
        raise game.GameError("برای کشورت یک نام بنویس")
    if game.profane(name):
        raise game.GameError("این نام مناسب نیست")
    if any(i != uid and u.get("nick", "").casefold() == name.casefold() for i, u in meta["users"].items()):
        raise game.GameError("این نام گرفته شده")
    info["nick"] = info["name"] = name


async def profile_api(request: web.Request):
    try:
        body = await request.json()
        user = verify(body.get("initData", ""), TOKEN)
        action, item, slot = body.get("action") or "view", str(body.get("item") or ""), str(body.get("slot") or "")
        lang = "en" if body.get("lang") == "en" else "fa"
        if action not in ("view", "buy", "equip", "rename", "gems"):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return web.json_response({"error": "درخواست نامعتبر / Invalid request"}, status=400)
    if not user:
        return web.json_response({"error": i18n.text("از داخل تلگرام وارد شو", lang)}, status=401)
    uid = str(user["id"])
    if uid in meta["banned"]:
        return web.json_response({"error": i18n.text("دسترسی تو مسدود شده است", lang)}, status=403)
    gaps = await missing_channels(uid)
    # نام بازی همان ورود اول پرسیده می‌شود، پیش از صفحه عضویت اجباری
    naming = bool(gaps) and not meta["users"].get(uid, {}).get("nick") and action in ("view", "rename")
    if gaps and not naming:
        return web.json_response({"error": i18n.text("اول در کانال‌های زیر عضو شو", lang), "join": gaps}, status=403)
    username = (await bot.me()).username
    async with lock:
        now = time.time()
        info = meta["users"].setdefault(uid, {"first": now, "last": now})
        info["last"], info["lang"], info["username"] = int(now), lang, user.get("username", "")
        info["name"] = info.get("nick") or user.get("first_name", "")
        info["tg"] = user.get("first_name", "")
        claimed, error, invoice = (0 if naming else claim_daily(info, now)), None, None
        owned, skin = info.setdefault("owned", []), info.setdefault("skin", {})
        if action == "buy":
            if item not in SHOP:
                error = "این آیتم وجود ندارد"
            elif item in owned:
                error = "قبلاً خریده‌ای"
            elif info.get("gems", 0) < SHOP[item]:
                error = "جم کافی نداری"
            else:
                info["gems"] -= SHOP[item]
                owned.append(item)
                skin[item.split("_")[0][:4]] = item  # خریدن، همان لحظه هم می‌پوشاند
        elif action == "gems":
            if item not in PACKS:
                error = "این بسته وجود ندارد"
            else:
                try:
                    gems, stars = PACKS[item]
                    invoice = await bot.create_invoice_link(
                        title=f"{gems} جم", description=f"{gems} جم برای خط‌ونشان", payload=f"gems:{uid}:{item}", provider_token="",
                        currency="XTR", prices=[LabeledPrice(label=f"{gems} جم", amount=stars)])
                except Exception as e:
                    print("invoice failed:", e)
                    error = "پرداخت الان در دسترس نیست"
        elif action == "rename":
            first = not info.get("nick")
            cost = 0 if first or info.get("renames", 0) < 1 else NICK_COST   # یک‌بار رایگان، بعد با جم
            old = info.get("nick", "")
            try:
                if cost and info.get("gems", 0) < cost:
                    raise game.GameError(f"برای تغییر دوباره نام {NICK_COST} جم لازم است")
                claim_nick(uid, info, item)
                info["gems"] = info.get("gems", 0) - cost
                if not first:
                    info["renames"] = info.get("renames", 0) + 1
                log_name(uid, info, old)
            except game.GameError as e:
                error = str(e)
        elif action == "equip":
            if item and item not in owned:
                error = "اول آن را بخر"
            elif item:
                skin[item.split("_")[0][:4]] = item
            else:
                skin.pop(slot, None)
        points, rows = info.get("points", 0), board(now)
        data = {"gems": info.get("gems", 0), "streak": info.get("streak", 0), "points": points, "league": league_of(points),
                "next": next((n for n in LEAGUES if n > points), None), "leagues": LEAGUES, "owned": owned, "skin": skin, "refs": info.get("refs", 0),
                "wins": info.get("wins", 0), "shop": SHOP, "packs": PACKS, "invoice": invoice if action == "gems" and not error else None, "claimed": claimed, "nick": info.get("nick", ""),
                "rank": 1 + sum(r[0] > points for r in rows) if points else None,
                "top": [[r[1], r[0], league_of(r[0]), (now - meta["users"][r[2]].get("last", 0) < 90) if meta.get("presence") else None, r[2] == uid] for r in rows[:100]],
                "first": info.get("first"), "renames": info.get("renames", 0), "refs": info.get("refs", 0), "streak": info.get("streak", 0),
                "rename_cost": 0 if not info.get("nick") or info.get("renames", 0) < 1 else NICK_COST,
                "link": f"https://t.me/{username}?start=ref_{uid}", "ref_gems": REF_GEMS}
    if action == "buy" and not error:
        await save()
    return web.json_response({"error": i18n.text(error, lang)} if error else data)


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
    elif action == "liberate":
        game.liberate(s, uid, a["n"], now)
    elif action == "say":
        game.say(s, uid, a["name"], a["kind"], now)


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
        if action not in ACTIONS or mode not in ("solo", "quick", "online", "friend") or not all(map(math.isfinite, (a["lon"], a["lat"]))):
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
        info["last"], info["lang"] = int(now), lang
        info["name"] = info.get("nick") or user.get("first_name", "")
        info["username"] = user.get("username", "")
        if mode == "solo" and uid not in solo:  # بعد از آپدیت، تمرین از دیتابیس برمی‌گردد
            data = await pool.fetchval("SELECT data FROM kv WHERE key=$1", f"solo:{uid}")
            if data and json.loads(data).get("v") == game.VERSION:
                solo[uid] = (json.loads(data), now)
        code = str(body.get("room") or "")[:12]
        if mode == "friend":
            if action == "room_new":
                code = "".join(random.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(8))
                s = game.new_state("friend")
                s["code"], s["host"] = code, uid
            else:
                s = rooms.get(code, (None, 0))[0]
                if s is None and code.isalnum():
                    data = await pool.fetchval("SELECT data FROM kv WHERE key=$1", f"room:{code}")
                    s = json.loads(data) if data else None
                if s is None:
                    return web.json_response({"error": i18n.text("این اتاق پیدا نشد", lang)})
        else:
            s = online if mode == "online" else quick if mode == "quick" else solo.get(uid, (None, 0))[0]
        # تمرین را هر وقت بخواهی از نو شروع می‌کنی؛ آنلاین فقط بعد از پایان
        if mode != "friend" and (s is None or (action == "restart" and (mode == "solo" or s["winner"] is not None))):
            s = game.new_state(mode)
            if mode == "online":
                game.schedule_nightly(s, now)
        game.PRESENCE = bool(meta.get("presence"))
        game.resolve(s, now)
        drain_gems(s)
        settled = settle(s)
        error = None
        late = False
        paid = None
        try:
            if uid in s["players"]:
                game.produce(s, uid, now)
                s["players"][uid]["seen"] = now
            if action == "room_new":
                pass
            elif action == "report":
                report_message(s, uid, mode, a["other"], now)
            elif action == "shield":
                cost = game.SHIELD_ITEM[mode][2]
                if info.get("gems", 0) < cost:
                    raise game.GameError("جم کافی نداری")
                game.shield(s, uid, now)
                info["gems"] = info.get("gems", 0) - cost
            else:
                if action == "say" and info.get("mute", 0) > now:
                    raise game.GameError("چت تو موقتاً محدود شده است")
                if action == "join" and mode == "friend" and uid not in s["players"] and sum(not p["bot"] for p in s["players"].values()) >= 2:
                    raise game.GameError("این اتاق پر است")
                if action == "join":   # نام بازی فقط یک‌بار گرفته می‌شود
                    if info.get("nick"):
                        a["name"] = info["nick"]
                    else:
                        claim_nick(uid, info, a["name"])
                        a["name"] = info["nick"]
                        log_name(uid, info, "")
                apply(s, uid, action, a, now)
            if action == "join":
                paid = pay_referral(uid)
        except game.LateJoin as e:
            error, late = str(e), True
            if uid not in meta["waiting"]:  # فقط مسابقه سریع
                meta["waiting"].append(uid)
        except game.GameError as e:
            error = str(e)
        notes = game.collect(s, now) + settled
        if mode == "online":
            online = s
        elif mode == "quick":
            quick = s
        elif mode == "friend":
            rooms[s["code"]] = (s, now)
            notes = []
        else:
            solo[uid] = (s, now)
            notes = []
        result = {"error": i18n.text(error, lang), "late": late} if error else i18n.view(game.view(s, uid, now), lang)
        if mode == "online" and not error:
            result["prize"] = prize()
        if not error and mode == "friend":
            result["room"] = s["code"]
            result["host"] = s["host"] == uid
            result["humans"] = sum(not p["bot"] for p in s["players"].values())
            result["link"] = f"https://t.me/{BOT_NAME}?start=room_{s['code']}"
        if not error:
            result["gems"] = info.get("gems", 0)
            if s.get("earned", {}).get(uid):
                result["earned"] = s["earned"][uid]
            result["skins"] = {i: meta["users"][i]["skin"] for i in result["players"] if meta["users"].get(i, {}).get("skin")}
    await record_prize()
    asyncio.create_task(notify(notes))
    if paid:
        asyncio.create_task(dm(paid, f"دوستت وارد بازی شد: {REF_GEMS} جم گرفتی.", f"Your friend joined: you got {REF_GEMS} gems."))
    response = web.json_response(result)
    response.enable_compression()
    return response


async def shapes(_):
    response = web.json_response(world.SHAPES, headers={"Cache-Control": "max-age=3600"})
    response.enable_compression()
    return response


async def prize_info(_):
    return web.json_response(prize())


async def admin_page(_):
    return web.FileResponse(Path(__file__).parent / "static" / "admin.html", headers={"Cache-Control": "no-cache"})


def overview(now):
    users = list(meta["users"].values())
    per_day = {}
    for u in users:
        per_day[tehran_day(u.get("first", now))] = per_day.get(tehran_day(u.get("first", now)), 0) + 1

    def match(key, title, s):
        running = s["end"] is not None and s["winner"] is None
        winner = s["players"].get(s["winner"], {}).get("name") if s["winner"] else None
        return {"key": key, "title": title, "running": running, "players": sum(not p["bot"] for p in s["players"].values()),
                "left": max(0, int(s["end"] - now)) if running else None, "winner": winner}

    return {"users": len(users), "active_1d": sum(now - u.get("last", 0) < 86400 for u in users),
            "active_7d": sum(now - u.get("last", 0) < 7 * 86400 for u in users),
            "new_1d": sum(now - u.get("first", 0) < 86400 for u in users), "banned": len(meta["banned"]),
            "gems": sum(u.get("gems", 0) for u in users), "waiting": len(meta["waiting"]), "solo": len(solo),
            "namelog": list(reversed(meta.get("namelog", [])[-30:])),
            "growth": [[tehran_day(now - 86400 * i)[5:], per_day.get(tehran_day(now - 86400 * i), 0)] for i in range(13, -1, -1)],
            "matches": [match("prize", "مسابقه ۲۴ ساعته", online), match("quick", "مسابقه سریع", quick)],
            "reports": [r for r in reversed(meta["reports"]) if r["status"] == "open"][:30], "rate": prize(), "presence": bool(meta.get("presence")), "prizes": (list(meta.get("prizes") or [1]) + [0, 0, 0])[:3], "force": meta["force"], "winners": [{**w, "i": i} for i, w in reversed(list(enumerate(meta["winners"]))[-30:])],
            "top": [[r[1], r[0]] for r in board(now)[:5]]}


async def do_ban(uid):
    """کاربر را مسدود می‌کند و قلمروش را در همه بازی‌ها (آنلاین، سریع و تمرین) آزاد می‌کند."""
    async with lock:
        if uid not in meta["banned"]:
            meta["banned"].append(uid)
        states = [online, quick] + ([solo[uid][0]] if uid in solo else [])
        for s in states:
            freed = {c for c, owner in s["cells"].items() if owner == uid}
            for c in freed:
                del s["cells"][c]
            s["buildings"] = [b for b in s["buildings"] if str(b["cell"]) not in freed]
            s["parts"] = {c: p for c, p in s.get("parts", {}).items() if p["uid"] != uid and c not in freed}
            s["marches"] = [x for x in s["marches"] if x["from"] != uid]
            s["battles"] = [x for x in s["battles"] if uid not in (x["from"], x["owner"])]
            if s["treasure"] and s["treasure"]["cell"] in {int(c) for c in freed}:
                game.spawn_treasure(s)
        if uid in solo:
            del solo[uid]
        meta["waiting"] = [w for w in meta["waiting"] if w != uid]
    await save()


async def send_all(text):
    for uid in list(meta["users"]):
        if uid in meta["banned"]:
            continue
        try:
            await bot.send_message(int(uid), text)
        except Exception as e:
            print("broadcast failed:", e)
        await asyncio.sleep(0.05)


async def adminapi(request: web.Request):
    try:
        body = await request.json()
        user = verify(body.get("initData", ""), TOKEN)
    except (ValueError, TypeError, AttributeError):
        return web.json_response({"error": "درخواست نامعتبر"}, status=400)
    if not user or not ADMIN or user["id"] != ADMIN:
        return web.json_response({"error": "دسترسی ندارید"}, status=403)
    action, now, note = body.get("action", "overview"), time.time(), None
    uid = str(body.get("id") or "")
    if action == "users":
        q = str(body.get("q") or "").strip().lower().lstrip("@")
        rows = [(u.get("last", 0), i, u) for i, u in meta["users"].items()
                if not q or q == i or q in u.get("name", "").lower() or q in u.get("username", "").lower()]
        rows.sort(reverse=True)
        return web.json_response({"users": [{"id": i, "name": u.get("name", ""), "username": u.get("username", ""), "last": int(now - last),
                                             "gems": u.get("gems", 0), "points": u.get("points", 0), "banned": i in meta["banned"],
                                             "lang": u.get("lang")} for last, i, u in rows[:30]]})
    if action == "ban" and uid.isdigit() and int(uid) != ADMIN:
        await do_ban(uid)
        note = "مسدود شد"
    elif action == "unban" and uid in meta["banned"]:
        meta["banned"].remove(uid)
        await save()
        note = "آزاد شد"
    elif action == "gems" and uid in meta["users"]:
        meta["users"][uid]["gems"] = max(0, meta["users"][uid].get("gems", 0) + int(body.get("n") or 0))
        await save()
        note = "جم‌ها به‌روز شد"
    elif action == "broadcast" and str(body.get("text") or "").strip():
        asyncio.create_task(send_all(str(body["text"]).strip()))
        note = f"پیام برای {len(meta['users']) - len(meta['banned'])} نفر در صف ارسال است"
    elif action == "endmatch":
        target = {"quick": quick, "prize": online}.get(body.get("which"))
        if target is None or target["end"] is None or target["winner"] is not None:
            return web.json_response({"error": "مسابقه‌ای در جریان نیست"})
        async with lock:
            target["end"] = now
        note = "مسابقه تمام می‌شود"
    elif action == "presence":
        meta["presence"] = bool(body.get("value"))
        note = "نمایش آنلاین/آفلاین " + ("روشن شد" if meta["presence"] else "خاموش شد")
    elif action == "rate":
        value = str(body.get("value") or "").replace(",", "")
        if value == "auto":
            meta["rate"] = None
            await refresh_rate()
        elif value.isdigit():
            meta["rate"] = {"value": int(value), "at": int(now), "manual": True}
        note = "قیمت دلار به‌روز شد"
    elif action == "report":
        note = await decide_report(str(body.get("report") or ""), str(body.get("decision") or ""))
    elif action == "prizes":
        try:
            values = [max(0.0, round(float(x), 2)) for x in (list(body.get("values") or []) + [0, 0, 0])[:3]]
        except (TypeError, ValueError):
            return web.json_response({"error": "عدد نامعتبر"})
        meta["prizes"] = values
        await save()
        note = "جایزه‌ها ذخیره شد"
    elif action == "paid":
        index = int(body.get("index", -1))
        if 0 <= index < len(meta["winners"]):
            meta["winners"][index]["paid"] = not meta["winners"][index].get("paid")
            await save()
    elif action == "force_add":
        ok, note = await force_add(str(body.get("chat") or "").strip(), str(body.get("link") or "").strip() or None)
        if not ok:
            return web.json_response({"error": note})
    elif action == "force_remove":
        await force_remove(body.get("chat"))
    elif action == "backup":
        await send_backup()
        note = "فایل پشتیبان در چت بات فرستاده شد"
    return web.json_response({**overview(now), "note": note})


async def index(_):
    return web.FileResponse(Path(__file__).parent / "static" / "index.html", headers={"Cache-Control": "no-cache"})


rate_tried = [0]


def new_night(now):
    s = game.new_state("online")
    game.schedule_nightly(s, now)
    return s


async def ticker():
    global online
    last_save = 0
    while True:
        try:
            async with lock:
                now = time.time()
                notes = []
                for s in (online, quick):
                    game.resolve(s, now)
                    drain_gems(s)
                    notes += game.collect(s, now) + settle(s)
                waiting = []
                if quick["winner"] is not None and meta["waiting"]:
                    waiting, meta["waiting"] = meta["waiting"], []
            await record_prize()
            async with lock:   # مسابقه ۲۴ ساعته هر شب ۰۰:۰۰ تهران تازه شروع می‌شود
                if online["winner"] is not None and online.get("recorded", True):
                    online = new_night(now)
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
                for code in [c for c, (_, used) in rooms.items() if now - used > 3600]:
                    del rooms[code]
            day = time.strftime("%Y-%m-%d", time.gmtime(now + 12600))       # وقت تهران
            if ADMIN and time.gmtime(now + 12600).tm_hour == 2 and meta["backup_day"] != day:
                await send_backup()
                meta["backup_day"] = day
        except Exception as e:
            print("tick failed:", repr(e))
        await asyncio.sleep(2)


async def main():
    global pool, online, quick, BOT_NAME
    BOT_NAME = (await bot.me()).username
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

    now = time.time()
    online = online if usable(online, "online") else new_night(now)
    if online["end"] is None:   # هنوز کسی وارد نشده: از همین حالا تا نیمه‌شب
        game.schedule_nightly(online, now)
    elif "day" not in online:   # مسابقه در جریان نسخه قبل: همین نیمه‌شب تمام می‌شود
        online["day"] = min(online["end"], game.tehran_midnight(now))
        online["end"] = online["day"]
    quick = quick if usable(quick, "quick") else game.new_state("quick")
    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/map", shapes), web.get("/prize", prize_info), web.post("/api", api), web.post("/profile", profile_api),
                    web.get("/admin", admin_page), web.post("/adminapi", adminapi)])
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
