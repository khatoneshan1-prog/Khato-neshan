import asyncio
import json
import math
import os
import time
from pathlib import Path

import asyncpg
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp,
                           Message, WebAppInfo)
from aiohttp import web

import game
import world
from auth import verify

TOKEN = os.environ["BOT_TOKEN"]
URL = os.environ["WEBAPP_URL"]
DB = os.environ["DATABASE_URL"]
bot = Bot(TOKEN)
dp = Dispatcher()
lock = asyncio.Lock()  # فقط یک نسخه (replica) اجرا شود
pool = None
online = None          # مسابقه آنلاین (در دیتابیس هم ذخیره می‌شود)
solo = {}              # تمرین با ربات، فقط در حافظه: uid -> (state, آخرین استفاده)
KB = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="ورود به میدان نبرد", web_app=WebAppInfo(url=URL))]])

WELCOME = (
    "<b>خط‌ونشان</b>\n"
    "<i>نبرد قلمرو روی کره زمین</i>\n\n"
    "کشورت را انتخاب کن، زیرساخت بساز، متحد پیدا کن و در یک ساعت بیشترین خاک را بگیر."
)
HELP = (
    "<b>راهنمای بازی</b>\n\n"
    "<b>حالت‌ها</b>  تمرین با ربات‌ها یا مسابقه آنلاین. هر مسابقه ۶۰ دقیقه است.\n"
    "<b>زیرساخت</b>  نوع را انتخاب کن و محلش را روی خاک خودت لمس کن. پخششان کن.\n"
    "<b>سربازخانه</b>  رشد ارتش و دفاع آن سرزمین را بیشتر می‌کند.\n"
    "<b>حمله</b>  زمینی از مرز، دریایی با بندر، هوایی با پایگاه.\n"
    "<b>دوستی</b>  صادرات را باز می‌کند، ولی خیانت همیشه ممکن است.\n"
    "<b>برنده</b>  کسی که در پایان بیشترین درصد خاک را دارد."
)


@dp.message(CommandStart())
async def start(m: Message):
    await m.answer(WELCOME, reply_markup=KB, parse_mode="HTML")


@dp.message(Command("help"))
async def help_(m: Message):
    await m.answer(HELP, reply_markup=KB, parse_mode="HTML")


last_sent = {}


async def notify(notes):
    """فقط پیام‌های مهم مسابقه آنلاین، و نه بیشتر از هر ۳۰ ثانیه یکی."""
    for uid, text in notes:
        important = text.startswith(("هشدار", "مسابقه", "آژیر")) or "پیشنهاد دوستی" in text
        if not important or time.time() - last_sent.get(uid, 0) < 30:
            continue
        last_sent[uid] = time.time()
        try:
            await bot.send_message(int(uid), text, reply_markup=KB)
        except Exception as e:
            print("notify failed:", e)


ACTIONS = ("view", "join", "build", "attack", "strike", "reinforce", "retreat", "friend", "decline", "break", "restart")


def apply(s, uid, action, a, now):
    if action == "join":
        game.join(s, uid, a["name"], a["cell"], now)
    elif action == "build":
        game.build(s, uid, a["cell"], a["kind"], a["lon"], a["lat"], now)
    elif action == "attack":
        game.attack(s, uid, a["cell"], a["n"], a["kind"], now)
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
    global online
    try:
        body = await request.json()
        user = verify(body.get("initData", ""), TOKEN)
        action, mode = body.get("action"), body.get("mode")
        a = {"n": int(body.get("n") or 0), "cell": int(body.get("cell") or 0), "other": str(body.get("other")),
             "kind": str(body.get("kind")), "name": str(body.get("name") or ""),
             "lon": float(body.get("lon") or 0), "lat": float(body.get("lat") or 0)}
        if action not in ACTIONS or mode not in ("solo", "online") or not all(map(math.isfinite, (a["lon"], a["lat"]))):
            raise ValueError
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return web.json_response({"error": "درخواست نامعتبر"}, status=400)
    if not user:
        return web.json_response({"error": "از داخل تلگرام وارد شو"}, status=401)
    uid = str(user["id"])

    async with lock:
        now = time.time()
        s = online if mode == "online" else solo.get(uid, (None, 0))[0]
        # تمرین را هر وقت بخواهی از نو شروع می‌کنی؛ آنلاین فقط بعد از پایان
        if s is None or (action == "restart" and (mode == "solo" or s["winner"] is not None)):
            s = game.new_state(mode)
        game.resolve(s, now)
        error = None
        try:
            if uid in s["players"]:
                game.produce(s, uid, now)
            apply(s, uid, action, a, now)
        except game.GameError as e:
            error = str(e)
        notes = game.collect(s, now)
        if mode == "online":
            online = s
        else:
            solo[uid] = (s, now)
            notes = []
        result = {"error": error} if error else game.view(s, uid, now)
    asyncio.create_task(notify(notes))
    return web.json_response(result)


async def shapes(_):
    return web.json_response(world.SHAPES)


async def index(_):
    return web.FileResponse(Path(__file__).parent / "static" / "index.html", headers={"Cache-Control": "no-cache"})


async def ticker():
    saved, last = 0, None
    while True:
        try:
            async with lock:
                now = time.time()
                game.resolve(online, now)
                notes = game.collect(online, now)
                data = json.dumps(online) if now - saved >= 10 else None
                for uid in [u for u, (_, used) in solo.items() if now - used > 2 * 3600]:
                    del solo[uid]
            if data and data != last:  # فقط وقتی چیزی عوض شده
                await pool.execute("UPDATE world SET data=$1 WHERE id=1", data)
                saved, last = now, data
            await notify(notes)
        except Exception as e:
            print("tick failed:", repr(e))
        await asyncio.sleep(2)


async def main():
    global pool, online
    await asyncio.to_thread(world.download)  # مرزهای واقعی
    pool = await asyncpg.create_pool(DB)
    await pool.execute("CREATE TABLE IF NOT EXISTS world (id int PRIMARY KEY, data text NOT NULL)")
    await pool.execute("INSERT INTO world VALUES (1, $1) ON CONFLICT DO NOTHING", json.dumps(game.new_state()))
    online = json.loads(await pool.fetchval("SELECT data FROM world WHERE id=1"))
    if online.get("v") != game.VERSION:
        online = game.new_state()
    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/map", shapes), web.post("/api", api)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", 8080))).start()
    task = asyncio.create_task(ticker())
    await bot.set_my_commands([BotCommand(command="start", description="شروع بازی"),
                               BotCommand(command="help", description="راهنما")])
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="نقشه", web_app=WebAppInfo(url=URL)))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
