# -*- coding: utf-8 -*-
# English Daily bot — version 8 (Pollinations, no API key)
import os
import time
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://text.pollinations.ai/openai")
AI_MODEL = os.environ.get("AI_MODEL", "openai")
AI_API_KEY = os.environ.get("AI_API_KEY", "")
print("=== STARTUP DIAGNOSTICS ===")
print(f"BOT_TOKEN set: {bool(BOT_TOKEN)}")
print(f"AI_BASE_URL: {AI_BASE_URL}")
print(f"AI model: {AI_MODEL}")

bot = telebot.TeleBot(BOT_TOKEN, threaded=False)

SYSTEM_PROMPT = (
    "You are a friendly English tutor bot. "
    "Answer ONLY in simple English. "
    "Keep answers short (2-4 sentences). "
    "If the user makes a grammar mistake, first answer the point, "
    "then show the corrected sentence, like: 'Correct: ...' "
    "Then ask one short follow-up question to keep the conversation going."
)

def ask_ai(text):
    endpoints = [
        AI_BASE_URL.rstrip("/") + "/v1/chat/completions",
        AI_BASE_URL.rstrip("/"),
    ]
    payload = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "max_tokens": 300,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {AI_API_KEY}",
    }
    for attempt in range(3):
        for url in endpoints:
            try:
                r = requests.post(url, json=payload, headers=headers, timeout=60)
                if r.status_code == 200:
                    data = r.json()
                    reply = data["choices"][0]["message"]["content"].strip()
                    print(f"AI status: 200 (endpoint {url})")
                    print(f"AI reply: {reply[:150]}")
                    return reply
                print(f"AI error: HTTP {r.status_code} - {r.text[:200]}")
            except Exception as e:
                print(f"AI error: {e}")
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
    bot.reply_to(
        message,
        "Hi! I'm your English tutor bot.\n"
        "Just write me anything in English and I will answer, "
        "correct your mistakes and keep the conversation going. "
        "Let's practice!"
    )

@bot.message_handler(func=lambda m: True, content_types=["text"])
def any_text(message):
    bot.send_chat_action(message.chat.id, "typing")
    reply = ask_ai(message.text)
    if reply:
        bot.reply_to(message, reply)
    else:
        bot.reply_to(
            message,
            "Sorry, something went wrong. Please try again in a moment."
        )

print("Bot starting polling...")
bot.infinity_polling(skip_pending=True)
