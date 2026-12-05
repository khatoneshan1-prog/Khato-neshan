import asyncio
import json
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
KB = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="ورود به میدان نبرد", web_app=WebAppInfo(url=URL))]])


async def transact(fn):
    """وضعیت را می‌خواند، تغییر می‌دهد، ذخیره می‌کند و بعد اعلان‌ها را می‌فرستد."""
    async with lock:
        raw = await pool.fetchval("SELECT data FROM world WHERE id=1")
        state = json.loads(raw)
        if state.get("v") != game.VERSION:  # نقشه عوض شده: بازی از نو
            state = game.new_state()
        now = time.time()
        game.resolve(state, now)
        error = result = None
        try:
            result = fn(state, now)
        except game.GameError as e:
            error = str(e)
        notes = [(uid, t) for uid, p in state["players"].items() for t in p["inbox"]]
        for p in state["players"].values():
            p["log"] = (p.get("log", []) + [[now, t] for t in p["inbox"]])[-20:]  # گزارش‌ها
            p["inbox"] = []
        await pool.execute("UPDATE world SET data=$1 WHERE id=1", json.dumps(state))
    for uid, text in notes:
        try:
            await bot.send_message(int(uid), text, reply_markup=KB)
        except Exception as e:
            print("notify failed:", e)
    return result, error


WELCOME = (
    "<b>خط‌ونشان</b>\n"
    "<i>نبرد قلمرو روی کره زمین</i>\n\n"
    "سرزمین خودت را بگیر، ارتش و کارخانه بساز، پیمان صلح ببند "
    "و هر وقت زورت رسید مرزها را جابه‌جا کن."
)
HELP = (
    "<b>راهنمای بازی</b>\n\n"
    "<b>اقتصاد</b>  هر سرزمین ساعتی غذا یا آهن می‌دهد. کارخانه تولیدش را سه برابر می‌کند.\n"
    "<b>ارتش</b>  هر سرباز: ۲ غذا و ۱ آهن.\n"
    "<b>حمله</b>  فقط به همسایه. ارتش یک ساعت بعد می‌رسد.\n"
    "<b>صلح</b>  دو طرف باید قبول کنند.\n"
    "<b>سپر</b>  تازه‌واردها ۴۸ ساعت امن‌اند، تا وقتی خودشان به بازیکنی حمله نکنند."
)


@dp.message(CommandStart())
async def start(m: Message):
    await m.answer(WELCOME, reply_markup=KB, parse_mode="HTML")


@dp.message(Command("help"))
async def help_(m: Message):
    await m.answer(HELP, reply_markup=KB, parse_mode="HTML")


async def api(request: web.Request):
    try:
        body = await request.json()
        user = verify(body.get("initData", ""), TOKEN)
        action = body.get("action")
        n = int(body.get("n") or 0)
        cell = int(body.get("cell") or 0)
        other = str(body.get("other"))
    except (ValueError, TypeError, AttributeError, KeyError):
        return web.json_response({"error": "درخواست نامعتبر"}, status=400)
    if not user:
        return web.json_response({"error": "از داخل تلگرام وارد شو"}, status=401)
    uid = str(user["id"])

    def run(s, now):
        if action == "join":
            game.join(s, uid, user.get("first_name", "بازیکن"), now)
        elif uid in s["players"]:
            game.produce(s, uid, now)
            if action == "recruit":
                game.recruit(s, uid, n, now)
            elif action == "attack":
                game.attack(s, uid, cell, n, now)
            elif action == "peace":
                game.offer_peace(s, uid, other, now)
            elif action == "factory":
                game.build_factory(s, uid, cell, now)
            elif action == "bomb":
                game.bomb(s, uid, cell, now)
            elif action == "break":
                game.break_peace(s, uid, other, now)
        return game.view(s, uid, now)

    result, error = await transact(run)
    return web.json_response({"error": error} if error else result)


async def shapes(_):
    return web.json_response(world.SHAPES)


async def index(_):
    return web.FileResponse(Path(__file__).parent / "static" / "index.html")


async def ticker():
    while True:
        try:
            await transact(lambda s, now: None)
        except Exception as e:
            print("tick failed:", e)
        await asyncio.sleep(30)


async def main():
    global pool
    await asyncio.to_thread(world.download)  # مرزهای واقعی
    pool = await asyncpg.create_pool(DB)
    await pool.execute("CREATE TABLE IF NOT EXISTS world (id int PRIMARY KEY, data text NOT NULL)")
    await pool.execute("INSERT INTO world VALUES (1, $1) ON CONFLICT DO NOTHING", json.dumps(game.new_state()))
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
