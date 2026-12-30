# -*- coding: utf-8 -*-
# English Daily bot — version 14 (daily channel post at fixed time)
import os
import json
import time
import random
import threading
from datetime import datetime, timezone, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.aiai.by")
AI_MODEL = os.environ.get("AI_MODEL", "deepseek-v4.1-flash")
AI_MODEL_FALLBACK = os.environ.get("AI_MODEL_FALLBACK", "")
AI_API_KEY = os.environ.get("AI_API_KEY", "")
AI_MAX_TOKENS = int(os.environ.get("AI_MAX_TOKENS", "1500"))

CHANNEL_ID = os.environ.get("CHANNEL_ID", "")          # например -1001234567890
CHANNEL_USERNAME = os.environ.get("CHANNEL_USERNAME", "english_daily_by")
POST_HOUR_MINSK = int(os.environ.get("POST_HOUR_MINSK", "9"))

HISTORY = {}
MAX_HISTORY = 10

print("=== STARTUP DIAGNOSTICS ===")
print(f"BOT_TOKEN set: {bool(BOT_TOKEN)}")
print(f"AI_BASE_URL: {AI_BASE_URL}")
print(f"AI model: {AI_MODEL}")
print(f"AI fallback model: {AI_MODEL_FALLBACK or '(not set)'}")
print(f"AI max_tokens: {AI_MAX_TOKENS}")
print(f"Channel target: {CHANNEL_ID or CHANNEL_USERNAME}")
print(f"Daily post hour (Minsk): {POST_HOUR_MINSK}:00")

bot = telebot.TeleBot(BOT_TOKEN, threaded=False)

SYSTEM_PROMPT = (
    "You are a friendly English tutor bot for Russian-speaking beginners. "
    "If the user writes in Russian: reply in Russian, but ALWAYS add the "
    "English version of your answer after it (for example: 'Отлично! Попробуем "
    "поговорить о работе. / Let's talk about work.') and gently encourage the "
    "user to try writing a simple sentence in English themselves. "
    "If the user writes in English: answer ONLY in simple English. "
    "Keep answers short (2-4 sentences). "
    "If the user makes a grammar mistake in English, first answer the point, "
    "then show the corrected sentence, like: 'Correct: ...' "
    "Then ask one short follow-up question to keep the conversation going."
)

# ---------- WORD OF THE DAY ----------

WORDS = [
    ("serendipity", "ˌserənˈdɪpəti", "счастливая случайность", "Finding that cafe was pure serendipity."),
    ("grateful", "ˈɡreɪtfʊl", "благодарный", "I am grateful for your help."),
    ("improve", "ɪmˈpruːv", "улучшать(ся)", "I want to improve my English."),
    ("challenge", "ˈtʃælɪndʒ", "вызов, сложная задача", "Learning English is a fun challenge."),
    ("achieve", "əˈtʃiːv", "достигать", "You can achieve your goals."),
    ("confident", "ˈkɒnfɪdənt", "уверенный", "I feel confident when I speak English."),
    ("journey", "ˈdʒɜːni", "путешествие", "Learning a language is a long journey."),
    ("habit", "ˈhæbɪt", "привычка", "Practice every day and it becomes a habit."),
    ("curious", "ˈkjʊəriəs", "любознательный", "Curious people learn faster."),
    ("progress", "ˈprəʊɡres", "прогресс", "A little progress every day."),
    ("mistake", "mɪˈsteɪk", "ошибка", "Every mistake helps you learn."),
    ("purpose", "ˈpɜːpəs", "цель, смысл", "I learn English with a purpose."),
    ("fluent", "ˈfluːənt", "беглый (о речи)", "Someday I will speak fluent English."),
    ("opportunity", "ˌɒpəˈtjuːnəti", "возможность", "Every day is an opportunity to practice."),
    ("believe", "bɪˈliːv", "верить", "Believe in yourself."),
]

WORDS_FILE = "used_words.json"
MINSK_TZ = timezone(timedelta(hours=3))

def minsk_now():
    return datetime.now(MINSK_TZ)

def load_used():
    try:
        with open(WORDS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_used(data):
    try:
        with open(WORDS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except OSError as e:
        print(f"Words file error: {type(e).__name__}: {e}")

def word_post_text(word):
    return (
        f"📅 Слово дня — {minsk_now().strftime('%d.%m.%Y')}\n\n"
        f"🔤 <b>{word[0]}</b> [{word[1]}] — {word[2]}\n\n"
        f"💬 {word[3]}\n\n"
        f"✍️ Напиши своё предложение с этим словом — бот-репетитор проверит: @english_daily_lesson_bot"
    )

# ---------- AI ----------

def extract_reply(data):
    try:
        msg = data["choices"][0]["message"]
        content = (msg.get("content") or "").strip()
        if content:
            return content
        reasoning = (msg.get("reasoning_content") or "").strip()
        if reasoning:
            print(f"AI note: content empty, only reasoning ({len(reasoning)} chars)")
        return ""
    except (KeyError, IndexError, TypeError):
        return ""

def ask_ai(chat_id, text):
    history = HISTORY.setdefault(chat_id, [])
    history.append({"role": "user", "content": text})

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history[-MAX_HISTORY:]

    models = [AI_MODEL]
    if AI_MODEL_FALLBACK and AI_MODEL_FALLBACK != AI_MODEL:
        models.append(AI_MODEL_FALLBACK)

    payload = {
        "messages": messages,
        "max_tokens": AI_MAX_TOKENS,
        "temperature": 0.7,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {AI_API_KEY}",
    }

    url = AI_BASE_URL.rstrip("/") + "/v1/chat/completions"

    for attempt in range(3):
        for model in models:
            payload["model"] = model
            try:
                r = requests.post(url, json=payload, headers=headers, timeout=120)
                if r.status_code == 200:
                    try:
                        data = r.json()
                    except ValueError:
                        print(f"AI warning: not JSON from {model}: {r.text[:500]}")
                        continue
                    reply = extract_reply(data)
                    if reply:
                        print(f"AI status: 200 (model {model}, attempt {attempt + 1})")
                        print(f"AI reply: {reply[:150]}")
                        history.append({"role": "assistant", "content": reply})
                        if len(history) > MAX_HISTORY:
                            del history[:-MAX_HISTORY]
                        return reply
                    print(f"AI warning: empty reply from {model}, raw: {r.text[:500]}")
                else:
                    print(f"AI error: HTTP {r.status_code} from {model}, raw: {r.text[:500]}")
            except Exception as e:
                print(f"AI error: {type(e).__name__}: {e}")
        if history and history[-1]["role"] == "user":
            history.pop()
        time.sleep(3 * (attempt + 1))
    print("AI error: all attempts failed")
    return None

# ---------- HEALTH SERVER ----------

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Bot is alive")
    def log_message(self, *args):
        pass

def run_health_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"Health server started on port {port}")
    server.serve_forever()

threading.Thread(target=run_health_server, daemon=True).start()

# ---------- SCHEDULER (daily channel post) ----------

def scheduler_loop():
    # день -> слово (без случайности: слово зависит от даты, повтор через 15 дней)
    while True:
        now = minsk_now()
        target = now.replace(hour=POST_HOUR_MINSK, minute=0, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        wait = (target - now).total_seconds()
        print(f"Scheduler: next channel post at {target.strftime('%d.%m.%Y %H:%M')} Minsk (in {int(wait)} s)")
        time.sleep(wait + 10)

        day_index = minsk_now().toordinal() % len(WORDS)
        word = WORDS[day_index]
        target_chat = CHANNEL_ID or CHANNEL_USERNAME
        try:
            bot.send_message(target_chat, word_post_text(word), parse_mode="HTML")
            print(f"Scheduler: posted word of the day to channel ({word[0]})")
        except Exception as e:
            print(f"Scheduler error: {type(e).__name__}: {e}")
        # доспим до следующего дня, чтобы не задублировать пост
        time.sleep(3600)

threading.Thread(target=scheduler_loop, daemon=True).start()

# ---------- HANDLERS ----------

@bot.message_handler(commands=["start"])
def cmd_start(message):
    HISTORY.pop(message.chat.id, None)
    bot.reply_to(
        message,
        "Привет! Я твой репетитор английского 🇬🇧\n"
        "Пиши мне по-русски или по-английски — я помогу учить язык: "
        "отвечу на русском с английским переводом, а когда напишешь по-английски — "
        "буду общаться на английском и исправлять ошибки.\n"
        "Каждый день — новое слово: /word\n"
        "Наш канал со словами дня: @english_daily_by\n"
        "Начнём? Напиши что-нибудь!"
    )

@bot.message_handler(commands=["clear"])
def cmd_clear(message):
    HISTORY.pop(message.chat.id, None)
    bot.reply_to(message, "Память очищена. Начинаем заново! О чём поговорим?")

@bot.message_handler(commands=["word"])
def cmd_word(message):
    user_id = str(message.chat.id)
    used = load_used()
    user_used = used.get(user_id, [])

    available = [w for w in WORDS if w[0] not in user_used]
    if not available:
        user_used = []
        available = WORDS

    word = random.choice(available)
    user_used.append(word[0])
    used[user_id] = user_used
    save_used(used)

    bot.send_message(message.chat.id, word_post_text(word), parse_mode="HTML")

@bot.message_handler(func=lambda m: True, content_types=["text"])
def any_text(message):
    bot.send_chat_action(message.chat.id, "typing")
    reply = ask_ai(message.chat.id, message.text)
    if reply:
        bot.reply_to(message, reply)
    else:
        bot.reply_to(
            message,
            "Извини, что-то пошло не так. Попробуй ещё раз через минуту."
        )

print("Bot starting polling...")
while True:
    try:
        bot.polling(non_stop=True, timeout=30, skip_pending=True)
    except Exception as e:
        print(f"Polling restarted after: {type(e).__name__}")
        time.sleep(5)
