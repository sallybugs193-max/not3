import json, sqlite3, time
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.types import ChatMemberStatus

config = json.load(open("config.json", encoding="utf-8"))
ranks = json.load(open("ranks.json", encoding="utf-8"))
locale = json.load(open("locale_ru.json", encoding="utf-8"))

bot = Bot(token=config["BOT_TOKEN"])
dp = Dispatcher()

db = sqlite3.connect("database.db")
c = db.cursor()
c.execute("""
CREATE TABLE IF NOT EXISTS users (
  user_id INTEGER,
  chat_id INTEGER,
  xp INTEGER,
  last_xp INTEGER,
  last_motivation INTEGER,
  PRIMARY KEY (user_id, chat_id)
)
""")
db.commit()

def get_rank(xp):
    for r in ranks:
        if r["min_xp"] <= xp < r["max_xp"]:
            return r
    return ranks[-1]

async def is_subscribed(user_id: int):
    try:
        member = await bot.get_chat_member(config["REQUIRED_CHAT"], user_id)
        return member.status not in ["left", "kicked"]
    except:
        return False

@dp.message(CommandStart())
async def start(msg: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=locale["btn_guide"], callback_data="guide")],
        [InlineKeyboardButton(text=locale["btn_support"], url=config["SUPPORT_URL"])]
    ])
    await msg.answer(locale["start_text"], reply_markup=kb)

@dp.callback_query(F.data == "guide")
async def guide(cb):
    await cb.message.answer(locale["guide_text"])

@dp.message(F.chat.type.in_({"group", "supergroup"}))
async def track(msg: Message):
    if not msg.text:
        return

    subscribed = await is_subscribed(msg.from_user.id)
    if not subscribed:
        await msg.reply(f"{locale['join_required']}\n{config['REQUIRED_CHAT']}")
        return

    now = int(time.time())
    c.execute("INSERT OR IGNORE INTO users VALUES (?, ?, 0, 0, 0)",
              (msg.from_user.id, msg.chat.id))
    c.execute("SELECT xp, last_xp, last_motivation FROM users WHERE user_id=? AND chat_id=?",
              (msg.from_user.id, msg.chat.id))
    xp, last_xp, last_mot = c.fetchone()

    if now - last_xp >= config["XP_COOLDOWN_SECONDS"]:
        xp += config["XP_PER_MESSAGE"]
        c.execute("UPDATE users SET xp=?, last_xp=? WHERE user_id=? AND chat_id=?",
                  (xp, now, msg.from_user.id, msg.chat.id))
        db.commit()

        rank = get_rank(xp)
        if rank["level"] in (1, 2) and now - last_mot >= config["MOTIVATION_INTERVAL_HOURS"] * 3600:
            text = locale["motivation_newgen"] if rank["level"] == 1 else locale["motivation_mid"]
            await msg.reply(text.format(name=msg.from_user.username or msg.from_user.first_name))
            c.execute("UPDATE users SET last_motivation=? WHERE user_id=? AND chat_id=?",
                      (now, msg.from_user.id, msg.chat.id))
            db.commit()

@dp.message(Command("rank"))
async def rank_cmd(msg: Message):
    if not await is_subscribed(msg.from_user.id):
        await msg.reply(f"{locale['join_required']}\n{config['REQUIRED_CHAT']}")
        return

    c.execute("SELECT xp FROM users WHERE user_id=? AND chat_id=?",
              (msg.from_user.id, msg.chat.id))
    row = c.fetchone()
    if not row:
        await msg.reply("Нет данных о твоём прогрессе.")
        return
    xp = row[0]
    r = get_rank(xp)
    await msg.reply(locale["rank_text"].format(rank=r["name"], level=r["level"], xp=xp))

@dp.message(Command("top"))
async def top_cmd(msg: Message):
    if not await is_subscribed(msg.from_user.id):
        await msg.reply(f"{locale['join_required']}\n{config['REQUIRED_CHAT']}")
        return

    c.execute("SELECT user_id, xp FROM users WHERE chat_id=? ORDER BY xp DESC LIMIT 10",
              (msg.chat.id,))
    rows = c.fetchall()
    text = "🏆 Топ активности:\n\n"
    for i, (_, xp) in enumerate(rows, 1):
        text += f"{i}. {xp} XP\n"
    await msg.reply(text)

if __name__ == "__main__":
    dp.run_polling(bot)
