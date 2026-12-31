# ================== bot.py — ПОЛНАЯ ВЕРСИЯ ==================
# Канал:  @english_daily_by   |   Бот: @english_daily_lesson_bot
# Функции:
#   9:00  — слово дня в канал
#   13:00 — контент-пост (тренд-разбор)
#   19:00 — вечерний лайфхак
#   21:00 — напоминание ученикам бота (сохранить стрик)
#   /start — приветствие, выбор уровня
#   /quiz  — квиз-тренажёр с прогрессом и стриком
#   /postlunch, /postevening — ручная публикация для проверки

import asyncio
import json
import logging
import os
import random
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# ---------------- НАСТРОЙКИ ----------------
BOT_TOKEN = os.environ["BOT_TOKEN"]           # токен из переменных окружения Render
CHANNEL_TARGET = "@english_daily_by"          # куда постим
BOT_LINK = "@english_daily_lesson_bot"        # ссылка на бота в постах
MINSK_TZ = timezone(timedelta(hours=3))       # UTC+3, Минск

WORD_STATE_FILE = "word_state.json"           # день последнего слова дня
CONTENT_STATE_FILE = "content_state.json"     # состояние контент-постов
USER_STATE_FILE = "users_state.json"          # состояние учеников

# ---------------- СЛОВАРЬ (слово дня = квиз: один источник) ----------------
QUIZ_DATA = {
    "grateful":   {"trans": "ˈɡreɪtfəl",  "ru": "благодарный",
                   "example": "I am grateful for your help.",
                   "options": ["благодарный", "великий", "грациозный", "жадный"]},
    "achieve":    {"trans": "əˈtʃiːv",    "ru": "достигать",
                   "example": "You can achieve your goals step by step.",
                   "options": ["достигать", "верить", "выбирать", "избегать"]},
    "improve":    {"trans": "ɪmˈpruːv",   "ru": "улучшать",
                   "example": "I want to improve my English every day.",
                   "options": ["улучшать", "перемещать", "удивлять", "обещать"]},
    "challenge":  {"trans": "ˈtʃælɪndʒ", "ru": "вызов, трудная задача",
                   "example": "Learning a language is a fun challenge.",
                   "options": ["вызов, трудная задача", "шанс", "изменение", "шум"]},
    "habit":      {"trans": "ˈhæbɪt",     "ru": "привычка",
                   "example": "Five words a day is a great habit.",
                   "options": ["привычка", "хобби", "шляпа", "хаос"]},
    "curious":    {"trans": "ˈkjʊəriəs",  "ru": "любознательный",
                   "example": "Curious people learn faster.",
                   "options": ["любознательный", "странный", "усталый", "смелый"]},
    "confident":  {"trans": "ˈkɒnfɪdənt", "ru": "уверенный",
                   "example": "Speak English with a confident voice.",
                   "options": ["уверенный", "застенчивый", "счастливый", "злой"]},
    "mistake":    {"trans": "mɪˈsteɪk",   "ru": "ошибка",
                   "example": "Every mistake teaches you something new.",
                   "options": ["ошибка", "машина", "минута", "мечта"]},
    "gradually":  {"trans": "ˈɡrædʒuəli", "ru": "постепенно",
                   "example": "Gradually, words become sentences.",
                   "options": ["постепенно", "быстро", "редко", "вместе"]},
    "goal":       {"trans": "ɡəʊl",       "ru": "цель",
                   "example": "My goal is to speak English freely.",
                   "options": ["цель", "золото", "голос", "гольф"]},
    "brave":      {"trans": "breɪv",      "ru": "смелый",
                   "example": "Be brave and speak English today.",
                   "options": ["смелый", "бледный", "богатый", "грубый"]},
    "useful":     {"trans": "ˈjuːsfəl",   "ru": "полезный",
                   "example": "This phrase is very useful.",
                   "options": ["полезный", "использованный", "бесполезный", "быстрый"]},
    "patient":    {"trans": "ˈpeɪʃnt",    "ru": "терпеливый; пациент",
                   "example": "Be patient — progress takes time.",
                   "options": ["терпеливый", "застенчивый", "поторопившийся", "родитель"]},
    "actually":   {"trans": "ˈæktʃuəli",  "ru": "на самом деле (не «актуально»!)",
                   "example": "Actually, I love learning new words.",
                   "options": ["на самом деле", "фактический", "актуально", "активно"]},
    "eventually": {"trans": "ɪˈventʃuəli", "ru": "в конце концов",
                   "example": "Eventually, you will speak fluently.",
                   "options": ["в конце концов", "возможно", "событийно", "иногда"]},
}

# ---------------- УТИЛИТЫ СОСТОЯНИЯ ----------------

def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def today_str():
    return datetime.now(MINSK_TZ).strftime("%Y-%m-%d")


# ---------------- УРОВНИ И СТРИК ----------------

LEVEL_LABELS = {"A1": "🌱 A1 — новичок", "A2": "🌿 A2 — элементарный",
                "B1": "🌳 B1 — средний", "B2": "🏔 B2 — уверенный"}

WELCOME_TEXT = (
    "👋 Привет, {name}! Я — кот-репетитор из канала «Английский» 😺\n\n"
    "Меня зовут English Daily, и я буду тренировать тебя каждый день:\n"
    "• слова дня и квизы по ним\n"
    "• проверка твоих предложений\n"
    "• серия дней 🔥 — не срывай её!\n\n"
    "Выбери свой уровень — и начнём:"
)


def get_user(users, user_id):
    return users.setdefault(str(user_id), {
        "name": None, "level": None, "streak": 0, "last_day": None,
        "correct": 0, "total": 0, "source": None,
    })


def update_streak(user):
    today = today_str()
    yesterday = (datetime.now(MINSK_TZ) - timedelta(days=1)).strftime("%Y-%m-%d")
    if user["last_day"] == today:
        return user["streak"]
    user["streak"] = user["streak"] + 1 if user["last_day"] == yesterday else 1
    user["last_day"] = today
    return user["streak"]


def progress_bar(done, width=10):
    done = max(0, min(done, width))
    return "⬛" * done + "⬜" * (width - done)


# ---------------- /START И ВЫБОР УРОВНЯ ----------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = load_json(USER_STATE_FILE, {})
    user = get_user(users, update.effective_user.id)
    user["name"] = update.effective_user.first_name or "друг"
    user["source"] = context.args[0] if context.args else "direct"
    streak = update_streak(user)
    save_json(USER_STATE_FILE, users)

    streak_line = f"\n🔥 Твоя серия: {streak} дн." if streak > 1 else ""

    if user["level"] is None:
        keyboard = [[InlineKeyboardButton(LEVEL_LABELS[lvl], callback_data=f"level:{lvl}")]
                    for lvl in LEVEL_LABELS]
        await update.message.reply_text(
            WELCOME_TEXT.format(name=user["name"]) + streak_line,
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    else:
        await update.message.reply_text(
            f"🐱 С возвращением, {user['name']}!{streak_line}\n"
            f"Уровень: {LEVEL_LABELS[user['level']]}\n\n"
            "Пора тренироваться — /quiz",
        )


async def choose_level(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    users = load_json(USER_STATE_FILE, {})
    user = get_user(users, query.from_user.id)
    user["level"] = query.data.split(":")[1]
    save_json(USER_STATE_FILE, users)
    await query.edit_message_text(
        f"✅ Уровень {LEVEL_LABELS[user['level']]} выбран.\n\n"
        "Начнём с разминки! Жми /quiz — дам первое задание 😺"
    )


# ---------------- КВИЗ-ТРЕНАЖЁР ----------------

async def quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = load_json(USER_STATE_FILE, {})
    user = get_user(users, update.effective_user.id)
    if user["level"] is None:
        await update.message.reply_text("Сначала выбери уровень — просто напиши /start")
        return

    word = random.choice(list(QUIZ_DATA))
    context.user_data["current_word"] = word
    data = QUIZ_DATA[word]

    keyboard = [[InlineKeyboardButton(opt, callback_data=f"quiz:{word}:{i}")]
                for i, opt in enumerate(data["options"])]
    await update.message.reply_text(
        f"🧠 Что означает слово?\n\n"
        f"<b>{word}</b> [{data['trans']}]\n\n"
        f"{progress_bar(user['total'] % 10)} {user['total'] % 10}/10",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )


async def quiz_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    _, word, choice_idx = query.data.split(":")
    data = QUIZ_DATA[word]
    picked = data["options"][int(choice_idx)]

    users = load_json(USER_STATE_FILE, {})
    user = get_user(users, query.from_user.id)
    user["total"] += 1
    streak = update_streak(user)

    if picked == data["answer"]:
        user["correct"] += 1
        save_json(USER_STATE_FILE, users)
        text = (f"✅ Верно! <b>{word}</b> — {data['ru']}\n\n"
                f"💬 {data['example']}\n\n"
                f"{progress_bar(user['total'] % 10 or 10)} {user['total'] % 10 or 10}/10"
                f"   🔥 {streak} дн.\n\n"
                "Ещё слово? — /quiz")
    else:
        save_json(USER_STATE_FILE, users)
        text = (f"❌ Почти! Правильный ответ: <b>{data['ru']}</b>\n\n"
                f"💬 {data['example']}\n\n"
                "Не сдавайся — ошибки и есть тренировка 😺\n"
                "Ещё попытка — /quiz")

    await query.edit_message_text(text, parse_mode="HTML")


# ---------------- СЛОВО ДНЯ: 9:00 В КАНАЛ ----------------

def word_of_the_day_text(word):
    data = QUIZ_DATA[word]
    return (
        f"📚 <b>Слово дня</b> — {today_str()}\n\n"
        f"🔤 <b>{word}</b> [{data['trans']}] — {data['ru']}\n\n"
        f"💬 {data['example']}\n\n"
        f"🧠 Тренируй это слово в квизе — жми: {BOT_LINK}\n"
        f"✍️ Напиши боту своё предложение с этим словом — проверю!"
    )


async def send_word_of_the_day(bot) -> bool:
    state = load_json(WORD_STATE_FILE, {})
    if state.get("word_last") == today_str():
        return False  # сегодня уже отправляли
    word = random.choice(list(QUIZ_DATA))
    try:
        await bot.send_message(chat_id=CHANNEL_TARGET, text=word_of_the_day_text(word),
                               parse_mode="HTML")
    except Exception as e:
        logger.warning("Word of the day failed: %s", e)
        return False
    state["word_last"] = today_str()
    save_json(WORD_STATE_FILE, state)
    logger.info("Scheduler: word of the day sent (%s)", word)
    return True


async def word_scheduler_loop(app: Application):
    logger.info("Word scheduler started: 9:00 Minsk")
    while True:
        try:
            now = datetime.now(MINSK_TZ)
            if now.hour >= 9:
                await send_word_of_the_day(app.bot)
            await asyncio.sleep(60)
        except Exception as e:
            logger.warning("Word scheduler error: %s", e)
            await asyncio.sleep(60)


# ---------------- КОНТЕНТ-ПЛАНИРОВЩИК: 13:00 И 19:00 ----------------

LUNCH_POSTS = [
    {"photo": "cards/lunch_neural.jpg",
     "text": ("🤖 Все обсуждают нейросети — разбираем слова из этой темы:\n\n"
              "tool — инструмент\nprompt — запрос к ИИ\nskip — пропускать\n\n"
              "«Нейросеть» по-английски — не brain-network, а neural network. "
              "Звучит наряднее, правда?\n\n"
              f"✍️ Напиши боту предложение с любым из этих слов — проверю бесплатно: {BOT_LINK}")},
    {"photo": None,
     "text": ("😱 Ловушки переводчика:\n\n"
              "«актуальный» ≠ actual (это «фактический»). Правильно: topical или relevant\n"
              "«симпатия» ≠ sympathy (это «сочувствие»). Симпатия — crush или liking\n\n"
              "Таких слов-обманчиков в английском десятки — разберём их в следующих постах.\n\n"
              f"✍️ Проверь себя — напиши боту предложение с actual: {BOT_LINK}")},
]

EVENING_POSTS = [
    {"photo": "cards/evening_real.jpg",
     "text": ("❌ Не говори «I very like it» — эта ошибка выдаёт новичка мгновенно.\n\n"
              "✅ Правильно: I really like it. / I love it.\n\n"
              "Слова-усилители really, totally, absolutely делают речь живой — "
              "носители пользуются ими в каждом втором предложении.\n\n"
              f"✍️ Пришли боту своё предложение с really — проверю: {BOT_LINK}")},
    {"photo": "cards/evening_gonna.jpg",
     "text": ("🎬 «You're gonna be fine» — слышал это в каждом втором сериале?\n\n"
              "Gonna = разговорное going to. В сериалах говорят так, "
              "в учебниках — стесняются 😏\n\n"
              "5 сокращений из Netflix:\n"
              "gonna — going to\nwanna — want to\ngotta — got to\n"
              "kinda — kind of\nlemme — let me\n\n"
              f"✍️ Составь с любым предложение — бот проверит: {BOT_LINK}")},
]

SPECIAL_POSTS = {
    # обеденный пост 1 января заменяется новогодним
    "2027-01-01": {"photo": "cards/resolution.jpg",
                   "text": ("🎉 «New Year, new me» — так говорят в англоязычном мире "
                            "1 января. Но есть слово точнее:\n\n"
                            "resolution [ˌrezəˈluːʃn] — новогоднее обещание, решение\n\n"
                            "💬 My New Year's resolution is to learn English every day.\n\n"
                            f"✍️ Напиши боту свою новогоднюю цель по-английски — "
                            f"проверю и подскажу: {BOT_LINK}\n"
                            "С Новым годом! 🥂")},
}

SLOTS = [("lunch", 13, 0, LUNCH_POSTS), ("evening", 19, 0, EVENING_POSTS)]


async def send_content_post(bot, post) -> bool:
    caption = post["text"]
    photo = post.get("photo")
    try:
        if photo and os.path.exists(photo):
            with open(photo, "rb") as ph:
                await bot.send_photo(chat_id=CHANNEL_TARGET, photo=ph,
                                     caption=caption, parse_mode="HTML")
        else:
            await bot.send_message(chat_id=CHANNEL_TARGET, text=caption,
                                   parse_mode="HTML")
        return True
    except Exception as e:
        logger.warning("Content post failed: %s", e)
        return False


async def content_scheduler_loop(app: Application):
    logger.info("Content scheduler started: lunch 13:00, evening 19:00 Minsk")
    while True:
        try:
            now = datetime.now(MINSK_TZ)
            today = today_str()
            now_minutes = now.hour * 60 + now.minute
            state = load_json(CONTENT_STATE_FILE, {})
            for slot, hour, minute, series in SLOTS:
                if now_minutes < hour * 60 + minute:
                    continue
                if state.get(slot + "_last") == today:
                    continue
                post = SPECIAL_POSTS.get(today) if slot == "lunch" else None
                idx = state.get(slot + "_idx", 0)
                if post is None:
                    post = series[idx % len(series)]
                if await send_content_post(app.bot, post):
                    state[slot + "_last"] = today
                    if post is not SPECIAL_POSTS.get(today):
                        state[slot + "_idx"] = idx + 1
                    save_json(CONTENT_STATE_FILE, state)
                    logger.info("Scheduler: %s post sent (%s)", slot, today)
        except Exception as e:
            logger.warning("Content scheduler error: %s", e)
        await asyncio.sleep(60)


async def postlunch(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_json(CONTENT_STATE_FILE, {})
    idx = state.get("lunch_idx", 0)
    if await send_content_post(context.bot, LUNCH_POSTS[idx % len(LUNCH_POSTS)]):
        state["lunch_idx"] = idx + 1
        save_json(CONTENT_STATE_FILE, state)
    await update.message.reply_text("Обеденный пост отправлен ✅")


async def postevening(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_json(CONTENT_STATE_FILE, {})
    idx = state.get("evening_idx", 0)
    if await send_content_post(context.bot, EVENING_POSTS[idx % len(EVENING_POSTS)]):
        state["evening_idx"] = idx + 1
        save_json(CONTENT_STATE_FILE, state)
    await update.message.reply_text("Вечерний пост отправлен ✅")


# ---------------- НАПОМИНАНИЯ: 21:00 ----------------

async def reminder_loop(app: Application):
    logger.info("Trainer reminder loop started (21:00 Minsk)")
    while True:
        try:
            now = datetime.now(MINSK_TZ)
            if now.hour >= 21:
                users = load_json(USER_STATE_FILE, {})
                changed = False
                for uid, user in users.items():
                    if user.get("level") is None or user.get("reminded") == today_str():
                        continue
                    if user.get("last_day") == today_str():
                        text = (f"🔥 Серия {user['streak']} дн. сохранена! "
                                "До встречи завтра 😺")
                    else:
                        text = (f"⏰ Не теряй серию {user['streak']} дн.! "
                                "Одно слово за минуту — успеешь: /quiz 😺")
                    try:
                        await app.bot.send_message(chat_id=int(uid), text=text)
                        user["reminded"] = today_str()
                        changed = True
                    except Exception:
                        pass  # пользователь заблокировал бота — пропускаем
                if changed:
                    save_json(USER_STATE_FILE, users)
                await asyncio.sleep(3600)
            else:
                await asyncio.sleep(600)
        except Exception as e:
            logger.warning("Reminder error: %s", e)
            await asyncio.sleep(60)


# ---------------- ЗАПУСК ----------------

async def on_startup(app: Application):
    app.create_task(word_scheduler_loop(app))
    app.create_task(content_scheduler_loop(app))
    app.create_task(reminder_loop(app))
    logger.info("Bot is up: schedulers running")


def main():
    app = Application.builder().token(BOT_TOKEN).post_init(on_startup).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("quiz", quiz))
    app.add_handler(CommandHandler("postlunch", postlunch))
    app.add_handler(CommandHandler("postevening", postevening))
    app.add_handler(CallbackQueryHandler(choose_level, pattern="^level:"))
    app.add_handler(CallbackQueryHandler(quiz_answer, pattern="^quiz:"))

    logger.info("Starting polling…")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
