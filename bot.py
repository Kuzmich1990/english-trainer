# -*- coding: utf-8 -*-
# English Daily — тренажёр английского в Telegram. Версия 1 (MVP).
# Токен берём из переменной окружения BOT_TOKEN — он НЕ должен быть в коде!

import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'Bot is running')

def run_http():
    port = int(os.environ.get('PORT', 10000))
    HTTPServer(('0.0.0.0', port), HealthHandler).serve_forever()

threading.Thread(target=run_http, daemon=True).start()
import telebot
from telebot import types

BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise SystemExit("Ошибка: не задана переменная окружения BOT_TOKEN")

bot = telebot.TeleBot(BOT_TOKEN)

# ---------- Учебный контент ----------

LEVELS = {
    "A1": "Beginner",
    "A2": "Elementary",
    "B1": "Intermediate",
}

# Мини-уроки: тема -> фразы (по уровню пока упрощённо, общие)
LESSONS = {
    "cafe": {
        "title": "☕ At the cafe",
        "phrases": [
            ("Can I see the menu, please?", "Можно посмотреть меню?"),
            ("I would like a coffee, please.", "Я хотел(а) бы кофе, пожалуйста."),
            ("How much is it?", "Сколько это стоит?"),
            ("Could I have the bill?", "Можно счёт?"),
            ("It was delicious!", "Было очень вкусно!"),
        ],
        "words": [
            ("a menu", "меню"),
            ("a coffee", "кофе"),
            ("the bill", "счёт"),
            ("delicious", "вкусный"),
            ("to order", "заказывать"),
        ],
    },
    "work": {
        "title": "💼 At work",
        "phrases": [
            ("I have a meeting at 10.", "У меня встреча в 10."),
            ("Could you send me the file?", "Можешь прислать мне файл?"),
            ("I am working on the project.", "Я работаю над проектом."),
            ("Let's discuss it later.", "Давай обсудим это позже."),
            ("Sorry, I am busy right now.", "Извини, я сейчас занят(а)."),
        ],
        "words": [
            ("a meeting", "встреча"),
            ("a file", "файл"),
            ("a project", "проект"),
            ("busy", "занятой"),
            ("later", "позже"),
        ],
    },
    "travel": {
        "title": "✈️ Traveling",
        "phrases": [
            ("Where is the train station?", "Где находится вокзал?"),
            ("One ticket to Minsk, please.", "Один билет в Минск, пожалуйста."),
            ("What time does it leave?", "Во сколько он отправляется?"),
            ("I am looking for a hotel.", "Я ищу гостиницу."),
            ("How far is it?", "Как далеко это?"),
        ],
        "words": [
            ("a station", "станция/вокзал"),
            ("a ticket", "билет"),
            ("to leave", "отправляться"),
            ("a hotel", "гостиница"),
            ("far", "далеко"),
        ],
    },
}

user_levels = {}   # telegram_id -> уровень
user_progress = {} # telegram_id -> множество пройденных тем

# ---------- Клавиатуры ----------

def level_keyboard():
    kb = types.InlineKeyboardMarkup()
    kb.row(types.InlineKeyboardButton("🟢 A1 — Beginner", callback_data="level:A1"))
    kb.row(types.InlineKeyboardButton("🟡 A2 — Elementary", callback_data="level:A2"))
    kb.row(types.InlineKeyboardButton("🟠 B1 — Intermediate", callback_data="level:B1"))
    return kb

def topics_keyboard():
    kb = types.InlineKeyboardMarkup()
    kb.row(types.InlineKeyboardButton("☕ Кафе", callback_data="topic:cafe"))
    kb.row(types.InlineKeyboardButton("💼 Работа", callback_data="topic:work"))
    kb.row(types.InlineKeyboardButton("✈️ Путешествия", callback_data="topic:travel"))
    return kb

# ---------- Обработчики ----------

@bot.message_handler(commands=["start"])
def cmd_start(message):
    bot.send_message(
        message.chat.id,
        "Привет! 👋 Я тренажёр английского прямо в Telegram.\n\n"
        "Как это работает:\n"
        "1. Выбираешь уровень\n"
        "2. Получаешь мини-урок: живые фразы на реальную тему\n"
        "3. Слова из урока запоминаешь с повторениями\n\n"
        "Выбери свой уровень:",
        reply_markup=level_keyboard(),
    )

@bot.message_handler(commands=["lesson"])
def cmd_lesson(message):
    if message.chat.id not in user_levels:
        bot.send_message(message.chat.id, "Сначала выбери уровень: /start")
        return
    bot.send_message(message.chat.id, "Какая тема интересует?", reply_markup=topics_keyboard())

@bot.message_handler(commands=["help"])
def cmd_help(message):
    bot.send_message(
        message.chat.id,
        "Команды:\n"
        "/start — выбрать уровень\n"
        "/lesson — получить мини-урок\n"
        "/help — эта справка",
    )

@bot.callback_query_handler(func=lambda c: c.data.startswith("level:"))
def on_level(call):
    level = call.data.split(":")[1]
    user_levels[call.message.chat.id] = level
    bot.answer_callback_query(call.id, f"Уровень выбран: {level}")
    bot.edit_message_text(
        f"Отлично! Твой уровень: {level} — {LEVELS[level]}.\n"
        "Теперь выбери тему урока:",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=topics_keyboard(),
    )

@bot.callback_query_handler(func=lambda c: c.data.startswith("topic:"))
def on_topic(call):
    chat_id = call.message.chat.id
    topic = call.data.split(":")[1]
    lesson = LESSONS[topic]
    phrases = "\n".join(f"🔹 {en}\n   {ru}" for en, ru in lesson["phrases"])
    words = ", ".join(f"{en} — {ru}" for en, ru in lesson["words"])
    user_progress.setdefault(chat_id, set()).add(topic)
    bot.answer_callback_query(call.id)
    bot.edit_message_text(
        f"{lesson['title']}\n\n{phrases}\n\n"
        f"📚 Слова урока:\n{words}\n\n"
        "Попробуй составить с одним из слов своё предложение — я подскажу, правильно ли оно звучит!",
        chat_id,
        call.message.message_id,
    )

# Любой текст — заглушка первой версии (ИИ-репетитор добавим позже)
@bot.message_handler(func=lambda m: True)
def echo(message):
    bot.send_message(
        message.chat.id,
        "Пока я умею только давать уроки 🙂\nНапиши /lesson и выбери тему.",
    )

if __name__ == "__main__":
    print("Бот запущен!")
    bot.infinity_polling()
