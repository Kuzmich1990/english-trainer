
import os
import time
import requests
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
AI_API_KEY = os.environ.get("AI_API_KEY", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.deepseek.com")
AI_MODEL = os.environ.get("AI_MODEL", "deepseek-chat")

print("=== STARTUP DIAGNOSTICS ===")
print(f"BOT_TOKEN set: {bool(BOT_TOKEN)} (len {len(BOT_TOKEN)} )")
print(f"AI_API_KEY set: {bool(AI_API_KEY)}, len {len(AI_API_KEY)} , starts with: {AI_API_KEY[:5]}...")
print(f"AI_BASE_URL: {AI_BASE_URL}")
print(f"AI model: {AI_MODEL}")

bot = telebot.TeleBot(BOT_TOKEN)

SYSTEM_PROMPT = (
    "You are a friendly English tutor bot. "
    "Reply ONLY in simple English. "
    "Keep replies short (2-4 sentences). "
    "If the user makes a grammar mistake, "
    "first respond to the meaning, then show the corrected phrase like: "
    "\"Better: \\\"...corrected sentence...\\\".\" "
    "Encourage the user and sometimes ask a follow-up question."
)

histories = {}
API_URL = AI_BASE_URL.rstrip("/") + "/chat/completions"


def ask_ai(chat_id, user_text):
    history = histories.setdefault(chat_id, [{"role": "system", "content": SYSTEM_PROMPT}])
    history.append({"role": "user", "content": user_text})
    if len(history) > 21:
        history = [history[0]] + history[-20:]
        histories[chat_id] = history
    try:
        resp = requests.post(
            API_URL,
            headers={"Authorization": "Bearer " + AI_API_KEY, "Content-Type": "application/json"},
            json={"model": AI_MODEL, "messages": history, "max_tokens": 300, "temperature": 0.7},
            timeout=60,
        )
        print(f"AI status: {resp.status_code}")
        if resp.status_code != 200:
            print(f"AI error: HTTP {resp.status_code} - {resp.text[:500]}")
            return None
        data = resp.json()
        reply = data["choices"][0]["message"]["content"]
        history.append({"role": "assistant", "content": reply})
        return reply
    except Exception as e:
        print(f"AI error: {e}")
        return None


@bot.message_handler(commands=["start"])
def cmd_start(message):
    bot.reply_to(
        message,
        "Hi! I am your English practice bot. Just write anything in English "
        "— I will reply and gently correct your mistakes.",
    )


@bot.message_handler(func=lambda m: True)
def on_message(message):
    text = (message.text or "").strip()
    if not text:
        return
    reply = ask_ai(message.chat.id, text)
    if reply:
        bot.reply_to(message, reply)
    else:
        bot.reply_to(message, "Репетитор временно недоступен, попробуй ещё раз через минуту \U0001F64F")


while True:
    try:
        print("Bot starting polling...")
        bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=10)
    except Exception as e:
        print(f"Polling error (will retry in 5s): {e}")
        time.sleep(5)
