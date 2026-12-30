# -*- coding: utf-8 -*-
# English Daily bot — version 10 (aiai.by + memory + RU/EN bilingual mode)
import os
import time
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.aiai.by")
AI_MODEL = os.environ.get("AI_MODEL", "deepseek-v4.1-flash")
AI_API_KEY = os.environ.get("AI_API_KEY", "")

# Dialog memory: chat_id -> list of messages {"role": ..., "content": ...}
HISTORY = {}
MAX_HISTORY = 10  # how many last messages we send to the model

print("=== STARTUP DIAGNOSTICS ===")
print(f"BOT_TOKEN set: {bool(BOT_TOKEN)}")
print(f"AI_BASE_URL: {AI_BASE_URL}")
print(f"AI model: {AI_MODEL}")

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

def ask_ai(chat_id, text):
    history = HISTORY.setdefault(chat_id, [])
    history.append({"role": "user", "content": text})

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history[-MAX_HISTORY:]

    payload = {
        "model": AI_MODEL,
        "messages": messages,
        "max_tokens": 300,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {AI_API_KEY}",
    }

    endpoints = [
        AI_BASE_URL.rstrip("/") + "/v1/chat/completions",
        AI_BASE_URL.rstrip("/"),
    ]

    for attempt in range(3):
        for url in endpoints:
            try:
                r = requests.post(url, json=payload, headers=headers, timeout=60)
                if r.status_code == 200:
                    data = r.json()
                    reply = data["choices"][0]["message"]["content"].strip()
                    print(f"AI status: 200 (endpoint {url})")
                    print(f"AI reply: {reply[:150]}")
                    if reply:
                        history.append({"role": "assistant", "content": reply})
                        if len(history) > MAX_HISTORY:
                            del history[:-MAX_HISTORY]
                        return reply
                    print("AI warning: empty reply")
                else:
                    print(f"AI error: HTTP {r.status_code} - {r.text[:200]}")
            except Exception as e:
                print(f"AI error: {e}")
        # Failed: remove the user message so history stays clean
        if history and history[-1]["role"] == "user":
            history.pop()
        time.sleep(3 * (attempt + 1))
    return None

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

@bot.message_handler(commands=["start"])
def cmd_start(message):
    HISTORY.pop(message.chat.id, None)
    bot.reply_to(
        message,
        "Привет! Я твой репетитор английского 🇬🇧\n"
        "Пиши мне по-русски или по-английски — я помогу учить язык: "
        "отвечу на русском с английским переводом, а когда напишешь по-английски — "
        "буду общаться на английском и исправлять ошибки.\n"
        "Начнём? Напиши что-нибудь!"
    )

@bot.message_handler(commands=["clear"])
def cmd_clear(message):
    HISTORY.pop(message.chat.id, None)
    bot.reply_to(message, "Память очищена. Начинаем заново! О чём поговорим?")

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
bot.infinity_polling(skip_pending=True)
