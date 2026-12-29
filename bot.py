import os
import requests
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
AI_API_KEY = os.environ.get("AI_API_KEY", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.mistral.ai/v1").rstrip("/")
AI_MODEL = os.environ.get("AI_MODEL", "mistral-small-latest")

print("=== STARTUP DIAGNOSTICS ===")
print(f"BOT_TOKEN set: {bool(BOT_TOKEN)} (len {len(BOT_TOKEN)} )")
print(f"AI_API_KEY set: {bool(AI_API_KEY)}, len {len(AI_API_KEY)} , starts with: {AI_API_KEY[:5]}...")
print(f"AI_BASE_URL: {AI_BASE_URL}")
print(f"AI model: {AI_MODEL}")

bot = telebot.TeleBot(BOT_TOKEN, parse_mode=None)

SYSTEM_PROMPT = (
    "You are a friendly English tutor in a Telegram chat. "
    "Reply ONLY in simple English (A2-B1 level). "
    "Keep replies short (2-4 sentences). "
    "If the user makes a grammar or spelling mistake, gently correct it: "
    "first respond to the meaning, then show the corrected phrase like: "
    "Better: \"...corrected sentence...\". "
    "Encourage the user and sometimes ask a follow-up question."
)

histories = {}
FALLBACK = "Репетитор временно недоступен, попробуй ещё раз через минуту \U0001F64F"

def ai_reply(chat_id, text):
    history = histories.setdefault(chat_id, [])
    history.append({"role": "user", "content": text})
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history[-10:]
    try:
        r = requests.post(
            AI_BASE_URL + "/chat/completions",
            headers={
                "Authorization": "Bearer " + AI_API_KEY,
                "Content-Type": "application/json",
            },
            json={"model": AI_MODEL, "messages": messages},
            timeout=60,
        )
        print(f"AI status: {r.status_code}")
        if r.status_code == 200:
            reply = r.json()["choices"][0]["message"]["content"]
            history.append({"role": "assistant", "content": reply})
            if len(history) > 20:
                del history[:10]
            return reply
        print(f"AI error: HTTP {r.status_code} - {r.text[:300]}")
    except Exception as e:
        print(f"AI error: {e}")
    return None

@bot.message_handler(commands=["start"])
def cmd_start(m):
    histories.pop(m.chat.id, None)
    bot.reply_to(
        m,
        "Hi! I am your English tutor \U0001F916 "
        "Write to me in English and I will help you practice: "
        "I will answer and gently correct mistakes. Type /reset to start over."
    )

@bot.message_handler(commands=["reset"])
def cmd_reset(m):
    histories.pop(m.chat.id, None)
    bot.reply_to(m, "Okay, fresh start! Tell me about your day in English.")

@bot.message_handler(func=lambda m: True)
def echo_all(message):
    reply = ai_reply(message.chat.id, message.text)
    bot.reply_to(message, reply if reply else FALLBACK)

if __name__ == "__main__":
    print("Bot starting polling...")
    bot.infinity_polling(skip_pending=True)
