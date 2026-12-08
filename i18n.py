"""ترجمه انگلیسی پیام‌های سرور. متن اصلی بازی فارسی ذخیره می‌شود."""
import re

import game

BOT_EN = ["Aria", "Alborz", "Sahand", "Karun", "Damavand", "Zagros", "Hyrcan", "Pars", "Mad", "Khazar", "Sepehr", "Turan",
          "Atropat", "Kavir", "Arg", "Shahin", "Palang", "Simorgh", "Kaveh", "Rostam", "Arash", "Nimruz", "Bakhtar",
          "Khavar", "Mehr", "Tir", "Bahram", "Kayvan", "Nahid", "Akhtar"]
NAMES = dict(zip(game.BOT_NAMES, BOT_EN))

RULES = [(re.compile("^" + fa + "$"), en) for fa, en in [
    ("اول وارد بازی شو", "Join the game first"),
    ("این مسابقه تمام شده است", "This match is over"),
    ("سرزمین نامعتبر", "Invalid territory"),
    ("این مسابقه تمام شده؛ مسابقه تازه را شروع کن", "This match is over; start a new one"),
    (r"جنگ شروع شده است\. وقتی عضوگیری بعدی باز شود خبرت می‌کنیم\.", "The war has started. We'll message you when the next sign-up opens."),
    ("تو الان در بازی هستی", "You are already playing"),
    ("برای کشورت یک نام بنویس", "Enter a name for your country"),
    ("این نام گرفته شده", "That name is taken"),
    ("چت تو موقتاً محدود شده است", "Your chat is temporarily restricted"),
    ("این اتاق پر است", "This room is full"),
    ("این اتاق پیدا نشد", "Room not found"),
    ("پیام پیدا نشد", "Message not found"),
    ("این پیام را قبلاً گزارش کرده‌ای", "You already reported this message"),
    ("این بسته وجود ندارد", "That pack does not exist"),
    ("پرداخت الان در دسترس نیست", "Payments are unavailable right now"),
    ("این نام مناسب نیست", "That name is not allowed"),
    ("برای تغییر دوباره نام ۲۰ جم لازم است", "Changing your name again costs 20 gems"),
    (r"در گنج (\S+) جم هم پیدا کردی\.", r"The treasure also held \1 gems."),
    ("این پیام مناسب نیست", "That message is not allowed"),
    ("این سرزمین دیگر آزاد نیست", "This territory is no longer free"),
    ("پول کافی نیست", "Not enough money"),
    ("این سرزمین ساحل ندارد", "This territory has no coast"),
    ("بندر باید کنار دریا باشد", "A port must be on the coast"),
    ("داخل خاک خودت را لمس کن", "Pick a spot inside your own land"),
    ("فقط در خاک خودت می‌توانی بسازی", "You can only build on your own land"),
    ("ظرفیت این سرزمین پر است", "This territory is full"),
    ("این بخش در دست دشمن است", "The enemy holds this part"),
    ("خیلی نزدیک ساختمان دیگر است", "Too close to another building"),
    ("این کشور هنوز سپر دارد", "This country is still shielded"),
    ("اول در کانال‌های زیر عضو شو", "Join the channels below first"),
    (r"هشدار: ناوگان دریایی (.+) به سمت خاک تو حرکت کرد\.", r"Warning: \1's naval fleet is heading for your land."),
    (r"هشدار: جنگنده‌های (.+) به سمت خاک تو حرکت کردند\.", r"Warning: \1's fighter jets are heading for your land."),
    ("سهمیه سپر این مسابقه تمام شده است", "You have used up your shield for this match"),
    ("سپر هنوز فعال است", "Your shield is still active"),
    ("سپر فعال شد؛ تا پایان آن کسی نمی‌تواند به تو حمله کند.", "Shield on: nobody can attack you until it ends."),
    ("چت فقط در مسابقه‌های آنلاین است", "Chat is only in online matches"),
    ("پیام خالی است", "Empty message"),
    ("کمی صبر کن", "Slow down a little"),
    ("جم کافی نداری", "Not enough gems"),
    ("سرباز کافی نیست", "Not enough soldiers"),
    ("این منطقه سوخته دیگر وجود ندارد", "That burnt area no longer exists"),
    ("اول خاکی داشته باش", "Own some land first"),
    ("منطقه سوخته بازسازی شد.", "The burnt area was rebuilt."),
    ("منطقه سوخته آزاد شد و جزو خاک تو شد.", "The burnt area was liberated and is now yours."),
    (r"(.+) منطقه سوخته‌ات را آزاد کرد\.", r"\1 liberated your burnt area."),
    ("قبلاً خریده‌ای", "You already own it"),
    (r"مسابقه تمام شد\. رتبه تو: (\d+)، (\d+) کاپ و (\d+) جم گرفتی\.", r"Match over. Your rank: \1. You earned \2 trophies and \3 gems."),
    ("این آیتم وجود ندارد", "No such item"),
    ("اول آن را بخر", "Buy it first"),
    ("حمله زمینی فقط از مرز مشترک", "Land attacks need a shared border"),
    ("اول بندر بساز", "Build a port first"),
    ("اول پایگاه هوایی بساز", "Build an airbase first"),
    ("اول سکوی موشک بساز", "Build a missile silo first"),
    ("راه دریایی به آنجا وجود ندارد", "No sea route to that place"),
    ("نوع حمله نامعتبر", "Invalid attack type"),
    ("این سرزمین مال خودت است", "This territory is yours"),
    ("سرباز کافی نداری", "Not enough soldiers"),
    (r"هر پرواز حداکثر (\d+) سرباز", r"Each flight carries at most \1 soldiers"),
    ("به خاک خودت نمی‌توانی حمله کنی", "You cannot attack your own land"),
    ("این منطقه در حال پاکسازی است", "This area is already being cleared"),
    ("نیروها برای پاکسازی اعزام شدند؛ پس از پاکسازی منطقه رنگ تو را می‌گیرد.", "Troops were sent to clear it; once cleared the area takes your colour."),
    ("منطقه پاکسازی شد و جزو خاک تو شد.", "The area was cleared and is now yours."),
    (r"(.+) برای پاکسازی منطقهٔ سوخته‌ات نیرو فرستاد\.", r"\1 sent troops to clear your scorched area."),
    (r"(بمب|موشک) به سرزمین آزاد خورد\.", r"The \1 hit free land."),
    (r"در همان سرزمین با نیروی (.+) درگیر شدی\.", r"You clashed with \1's forces on that land."),
    (r"(.+) هم به همین سرزمین رسید و با تو درگیر شد\.", r"\1 also reached that land and clashed with you."),
    ("اینجا نبردی نداری", "You have no battle here"),
    ("حمله‌ای برای عقب‌نشینی نداری", "No attack to retreat from"),
    ("کشور نامعتبر", "Invalid country"),
    ("همین حالا دوست هستید", "You are already allies"),
    ("پیشنهادی وجود ندارد", "There is no offer"),
    ("پیمانی وجود ندارد", "There is no alliance"),
    ("دسترسی تو مسدود شده است", "You have been banned"),
    ("درخواست نامعتبر", "Invalid request"),
    ("از داخل تلگرام وارد شو", "Open the game from Telegram"),
    (r"خیانت! (.+) پیمان دوستی با تو را زیر پا گذاشت\.", r"Betrayal! \1 broke the alliance with you."),
    (r"آژیر خطر: (.+) بمب اتمی به سمت خاک تو پرتاب کرد\.", r"Red alert: \1 launched a nuke at your land."),
    (r"هشدار: نیروهای (.+) به سمت خاک تو حرکت کردند\.", r"Warning: \1's forces are moving toward your land."),
    (r"هشدار: موشک (.+) در راه است\.", r"Warning: a missile from \1 is incoming."),
    (r"پدافند تو موشک را رهگیری کرد\.", "Your air defense intercepted the missile."),
    (r"پدافند دشمن موشک تو را زد\.", "Enemy air defense shot down your missile."),
    (r"(بمب|موشک) به هدف خورد: (\d+) زیرساخت و (\d+) سرباز نابود شد\.", r"Strike hit: \2 buildings and \3 soldiers destroyed."),
    (r"آنجا نبرد دیگری در جریان بود؛ نیروها برگشتند\.", "Another battle was under way there; your troops returned."),
    (r"نبرد در خاک تو شروع شد\. نیروی کمکی بفرست\.", "A battle started on your land. Send reinforcements."),
    (r"پیروزی! یک سرزمین فتح شد و (\d+) اسیر به ارتشت پیوستند\.", r"Victory! Territory conquered; \1 prisoners joined your army."),
    (r"(.+) یک سرزمین تو را فتح کرد\.", r"\1 conquered one of your territories."),
    (r"گنج را به دست آوردی: (.+) دلار\.", r"You seized the treasure: $\1."),
    (r"حمله متوقف شد؛ بخشی که گرفته‌ای مرز تازه است\.", "Attack stalled; the land you took is the new border."),
    (r"حمله شکست خورد و نیروهایت از بین رفتند\.", "Attack failed and your troops were lost."),
    (r"دفاع موفق بود؛ (\d+) اسیر گرفتی\.", r"Defense held; you took \1 prisoners."),
    (r"(.+) پیمان دوستی را پذیرفت\. صادرات بین شما فعال شد\.", r"\1 accepted your alliance. Exports are now open."),
    (r"با (.+) دوست شدی\.", r"You are now allied with \1."),
    (r"(.+) پیشنهاد دوستی داد\.", r"\1 offers an alliance."),
    (r"(.+) پیشنهاد دوستی تو را رد کرد\.", r"\1 rejected your alliance offer."),
    (r"(.+) پیمان دوستی را لغو کرد\.", r"\1 cancelled the alliance."),
    (r"مسابقه تمام شد\. برنده: (.+)", r"Match over. Winner: \1"),
    (r"عضوگیری مسابقه تازه باز شد\. وارد شو و کشورت را بگیر\.", "Sign-up for a new match is open. Jump in and claim your country."),
]]


def text(message, lang):
    if lang != "en":
        return message
    for pattern, english in RULES:
        found = pattern.match(message)
        if found and message.startswith("گنج را"):   # مبلغ فارسی (۱٫۵ میلیارد) به انگلیسی
            amount = found[1].translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789.")).replace("میلیارد", "billion").replace("میلیون", "million")
            return f"You seized the treasure: ${amount}."
        if found:
            # اسم ربات‌ها هم انگلیسی می‌شود
            return re.sub(r"\\(\d)", lambda m: NAMES.get(found[int(m[1])], found[int(m[1])]), english)
    return message


def view(v, lang):
    if lang != "en":
        return v
    v["players"] = {i: {**p, "name": NAMES.get(p["name"], p["name"]) if p["bot"] else p["name"]}
                    for i, p in v["players"].items()}
    v["winner"] = NAMES.get(v["winner"], v["winner"])
    v["marches"] = [{**m, "who": NAMES.get(m["who"], m["who"])} for m in v["marches"]]
    v["log"] = [[i, t, text(m, lang)] for i, t, m in v["log"]]
    return v
