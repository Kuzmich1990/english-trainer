# -*- coding: utf-8 -*-
# English Daily — тренажёр английского в Telegram. Версия 3: ИИ-репетитор (Mistral) + подробная диагностика в логах.
# Токены берём из переменных окружения BOT_TOKEN и AI_API_KEY — они НЕ должны быть в коде!

import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'Bot is running')

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        return


def run_http():
    port = int(os.environ.get('PORT', 10000))
    HTTPServer(('0.0.0.0', port), HealthHandler).serve_forever()


threading.Thread(target=run_http, daemon=True).start()

# ---------- Диагностика при запуске ----------
print('=== STARTUP DIAGNOSTICS ===', flush=True)
BOT_TOKEN = os.environ.get('BOT_TOKEN', '')
AI_API_KEY = os.environ.get('AI_API_KEY', '')
print('BOT_TOKEN set:', bool(BOT_TOKEN), '(len', len(BOT_TOKEN), ')', flush=True)
if AI_API_KEY:
    print('AI_API_KEY set: True, len', len(AI_API_KEY), ', starts with:', AI_API_KEY[:4] + '...', flush=True)
else:
    print('AI_API_KEY set: False — переменная НЕ задана!', flush=True)

import requests
import telebot
from telebot import types

API_URL = 'https://api.mistral.ai/v1/chat/completions'
API_MODEL = os.environ.get('AI_API_MODEL', 'mistral-small-latest')
print('AI model:', API_MODEL, flush=True)

bot = telebot.TeleBot(BOT_TOKEN, threaded=True)

LEVELS = ['A1', 'A2', 'B1']
user_levels = {}   # chat_id -> уровень
user_topics = {}   # chat_id -> текущая тема урока
histories = {}     # chat_id -> история диалога

LESSONS = {
    'Кафе и ресторан': ['the bill — счёт', 'a menu — меню', 'to order — заказывать', 'delicious — очень вкусный', 'a tip — чаевые'],
    'Работа и встречи': ['a meeting — встреча', 'a deadline — срок', 'a colleague — коллега', 'busy — занятой', 'an email — письмо'],
    'Знакомство': ['a name — имя', 'from — из (города, страны)', 'to work — работать', 'nice to meet you — приятно познакомиться', 'a hobby — хобби'],
    'Путешествия': ['a trip — поездка', 'a ticket — билет', 'a hotel — отель', 'to book — бронировать', 'a suitcase — чемодан'],
}

LEVEL_PROMPTS = {
    'A1': 'You are a friendly English tutor for a beginner (A1). Use very simple short sentences (max 10 words). Reply in English. Gently correct the user\'s mistakes, then answer and ask one simple question.',
    'A2': 'You are a friendly English tutor for elementary level (A2). Use simple everyday sentences. Reply in English. Gently correct mistakes, then answer and ask a question to keep the conversation going.',
    'B1': 'You are a friendly English tutor for intermediate level (B1). Speak naturally but clearly. Reply in English. Correct noticeable mistakes briefly, then answer and ask a follow-up question.',
}


def build_messages(chat_id, user_text):
    level = user_levels.get(chat_id, 'A1')
    system = LEVEL_PROMPTS[level]
    topic = user_topics.get(chat_id)
    if topic:
        system += ' The user is learning the topic "' + topic + '". Lesson words: ' + ', '.join(LESSONS[topic]) + '. If the user uses one of these words, praise them.'
    msgs = [{'role': 'system', 'content': system}]
    msgs.extend(histories.get(chat_id, [])[-10:])
    msgs.append({'role': 'user', 'content': user_text})
    return msgs


def ask_tutor(chat_id, user_text):
    headers = {'Authorization': 'Bearer ' + AI_API_KEY, 'Content-Type': 'application/json'}
    payload = {
        'model': API_MODEL,
        'messages': build_messages(chat_id, user_text),
        'temperature': 0.6,
        'max_tokens': 300,
    }
    try:
        r = requests.post(API_URL, headers=headers, json=payload, timeout=45)
        print('AI status:', r.status_code, flush=True)
        if r.status_code != 200:
            print('AI error: HTTP', r.status_code, '-', r.text[:400], flush=True)
            return None
        data = r.json()
        reply = data['choices'][0]['message']['content'].strip()
        print('AI reply:', reply[:120], flush=True)
        return reply
    except Exception as e:
        print('AI exception:', type(e).__name__, '-', e, flush=True)
        return None


FALLBACK = 'Репетитор временно недоступен, попробуй ещё раз через минуту 🙏'


def remember(chat_id, role, content):
    h = histories.setdefault(chat_id, [])
    h.append({'role': role, 'content': content})
    if len(h) > 12:
        del h[:len(h) - 12]


@bot.message_handler(commands=['start'])
def cmd_start(m):
    chat_id = m.chat.id
    histories[chat_id] = []
    user_topics.pop(chat_id, None)
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row('A1', 'A2', 'B1')
    bot.send_message(chat_id, 'Привет! Я твой тренажёр английского English Daily.\nВыбери свой уровень — и начнём! 👇', reply_markup=kb)


@bot.message_handler(commands=['lesson'])
def cmd_lesson(m):
    chat_id = m.chat.id
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for topic in LESSONS:
        kb.row(topic)
    kb.row('A1', 'A2', 'B1')
    bot.send_message(chat_id, 'Выбери тему урока 👇', reply_markup=kb)


@bot.message_handler(content_types=['text'])
def on_text(m):
    chat_id = m.chat.id
    text = m.text.strip()

    if text in LEVELS:
        user_levels[chat_id] = text
        bot.send_message(chat_id, 'Отлично! Уровень ' + text + ' выбран. Репетитор будет говорить с тобой на этом уровне.\nПиши ему по-английски или нажми /lesson, чтобы взять слова урока.')
        return

    if text in LESSONS:
        user_topics[chat_id] = text
        words = '\n'.join('• ' + w for w in LESSONS[text])
        bot.send_message(chat_id, '📚 Урок: ' + text + '\n\nСлова урока:\n' + words + '\n\nПопробуй составить предложение с одним из этих слов — репетитор его разберёт!')
        return

    reply = ask_tutor(chat_id, text)
    if reply is None:
        bot.send_message(chat_id, FALLBACK)
        return

    remember(chat_id, 'user', text)
    remember(chat_id, 'assistant', reply)
    bot.send_message(chat_id, reply)


print('Bot starting polling...', flush=True)
bot.infinity_polling(skip_pending=True)
