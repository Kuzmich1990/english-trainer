import os
import time
import json
import threading
import http.server
import requests
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN")
AI_API_KEY = os.environ.get("AI_API_KEY")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.deepseek.com")
AI_MODEL = os.environ.get("AI_MODEL", "deepseek-chat")

print("=== STARTUP DIAGNOSTICS ===")
print(f"BOT_TOKEN set: {bool(BOT_TOKEN)}")
print(f"AI_API_KEY set: {bool(AI_API_KEY)}, starts with: {(AI_API_KEY or '')[:4]}...")
print(f"AI_BASE_URL: {AI_BASE_URL}")
print(f"AI model: {AI_MODEL}")

bot = telebot.TeleBot(BOT_TOKEN, threaded=False)

SYSTEM_PROMPT = (
    "You are a friendly English tutor bot. "
    "Reply ONLY in simple English. "
    "Keep replies short (2-4 sentences). "
    "If the user makes a grammar mistake, first respond to the meaning, "
    "then show the corrected phrase like: "
    "Better: \"...corrected sentence...\". "
    "Encourage the user and sometimes ask a follow-up question."
)

histories = {}
MAX_HISTORY = 8


def ai_reply(chat_id, user_text):
    history = histories.setdefault(chat_id, [])
    history.append({"role": "user", "content": user_text})
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history[-MAX_HISTORY:]
    url = AI_BASE_URL.rstrip("/") + "/chat/completions"
    try:
        r = requests.post(
            url,
            headers={
                "Authorization": "Bearer " + AI_API_KEY,
                "Content-Type": "application/json",
            },
            json={"model": AI_MODEL, "messages": messages, "max_tokens": 200},
            timeout=60,
        )
        print(f"AI status: {r.status_code}")
        if r.status_code == 200:
            data = r.json()
            answer = data["choices"][0]["message"]["content"]
            history.append({"role": "assistant", "content": answer})
            histories[chat_id] = history[-MAX_HISTORY:]
            print("AI reply:", answer[:120])
            return answer
        else:
            print("AI error:", r.status_code, r.text[:300])
            return None
    except Exception as e:
        print("AI exception:", e)
        return None


@bot.message_handler(content_types=["text"])
def on_message(message):
    text = (message.text or "").strip()
    if not text:
        return
    reply = ai_reply(message.chat.id, text)
    if reply is None:
        bot.reply_to(message, "Sorry, something went wrong. Please try again in a moment.")
    else:
        bot.reply_to(message, reply)


# Keep-alive web server: Render expects an open port on web services
PORT = int(os.environ.get("PORT", "10000"))


class HealthHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Bot is running")

    def log_message(self, *args):
        pass


def run_server():
    try:
        http.server.HTTPServer(("0.0.0.0", PORT), HealthHandler).serve_forever()
    except Exception as e:
        print("Health server error:", e)


def run_polling():
    print("Bot starting polling...")
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=30)
        except Exception as e:
            print("Polling error (will retry in 5s):", e)
            time.sleep(5)


threading.Thread(target=run_server, daemon=True).start()
print(f"Health server started on port {PORT}")
run_polling()
