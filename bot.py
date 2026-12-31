# -*- coding: utf-8 -*-
# English Daily bot — version 17 (catch-up scheduler + /postnow + image cards)
import os
import io
import json
import time
import random
import threading
from datetime import datetime, timezone, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests
import telebot
from telebot import types

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.aiai.by")
AI_MODEL = os.environ.get("AI_MODEL", "deepseek-v4.1-flash")
AI_MODEL_FALLBACK = os.environ.get("AI_MODEL_FALLBACK", "")
AI_API_KEY = os.environ.get("AI_API_KEY", "")
AI_MAX_TOKENS = int(os.environ.get("AI_MAX_TOKENS", "1500"))

CHANNEL_ID = os.environ.get("CHANNEL_ID", "")
CHANNEL_USERNAME = os.environ.get("CHANNEL_USERNAME", "english_daily_by")
POST_HOUR_MINSK = int(os.environ.get("POST_HOUR_MINSK", "9"))

HISTORY = {}
MAX_HISTORY = 10

print("=== STARTUP DIAGNOSTICS ===")
print(f"BOT_TOKEN set: {bool(BOT_TOKEN)}")
print(f"AI model: {AI_MODEL} / fallback: {AI_MODEL_FALLBACK or '(none)'}")
print(f"Channel target: {CHANNEL_ID or CHANNEL_USERNAME}")
print(f"Daily post hour (Minsk): {POST_HOUR_MINSK}:00")

bot = telebot.TeleBot(BOT_TOKEN, threaded=False)

CHAT_SYSTEM_PROMPT = (
    "You are a friendly English tutor bot for Russian-speaking learners. "
    "If the user writes in Russian: reply in Russian, then ALWAYS add the "
    "English version after it, and gently encourage them to write a simple "
    "sentence in English. If the user writes in English: answer ONLY in "
    "simple English. Keep answers short (2-4 sentences). If there is a "
    "grammar mistake, show the corrected sentence like: 'Correct: ...' "
    "Then ask one short follow-up question. "
    "Do not use markdown formatting like ** or ` in your answers — plain text only."
)

CHECK_SYSTEM_PROMPT = (
    "Ты — добрый, но строгий репетитор английского. Проверяешь домашнее "
    "задание ученика. Правила: 1) Ответь кратко по-русски: что хорошо, "
    "какие ошибки (с английскими исправлениями). Не используй символы "
    "разметки вроде ** — пиши простым текстом. 2) Похвали за прогресс. "
    "3) Последней строкой напиши СТРОГО один из вариантов:\n"
    "ОЦЕНКА: ЗАЧЁТ — если задание в целом выполнено (мелкие ошибки допустимы)\n"
    "ОЦЕНКА: ДОРАБОТАЙ — если задание не выполнено или ошибок много.\n"
    "Не добавляй ничего после этой строки."
)

LEVEL_TEST_PROMPT = (
    "Определи уровень английского по тексту ученика по шкале CEFR: "
    "A1, A2, B1 или B2. Учитывай грамматику, лексику и связность. "
    "Ответь СТРОГО одной строкой формата: УРОВЕНЬ: X1 — 1-2 предложения "
    "почему (по-русски). Например: 'УРОВЕНЬ: A2 — простые фразы верные, "
    "но времена путаются.'"
)

# ---------- CURRICULUM ----------

LEVELS_INFO = {
    "A1": "Начинаю с нуля — базовые фразы и простые времена",
    "A2": "Простые фразы — могу рассказать о себе и Everyday-ситуации",
    "B1": "Уверенный средний — свободно говорю на бытовые темы",
    "B2": "Продвинутый — сложные времена, тонкости и стиль",
}

LESSONS = {
    "A1": [
        {"title": "Глагол to be (am / is / are)",
         "theory": "В английском нельзя сказать «я красивая» без глагола. Используй am/is/are:\nI am a student. — Я студент.\nShe is happy. — Она счастливая.\nThey are friends. — Они друзья.",
         "task": "Напиши 3 предложения о себе по образцу: «I am …». Например: возраст, профессия, настроение."},
        {"title": "Present Simple — привычки и факты",
         "theory": "Регулярные действия: I work. She works (с he/she/it добавляй -s).\nI drink coffee every morning.\nHe lives in Minsk.",
         "task": "Напиши 3 предложения о том, что ты делаешь каждый день."},
        {"title": "Вопросы и отрицания",
         "theory": "Вопрос: Do you like tea? / Does he work?\nОтрицание: I don't like tea. / He doesn't work.\nDo/Does + основная форма глагола.",
         "task": "Напиши 2 вопроса и 2 отрицания о своей жизни (например, про еду, работу, хобби)."},
        {"title": "Have got и this/that",
         "theory": "I have got a car. — У меня есть машина.\nThis is my phone. (близко) / That is his house. (далеко)\nThese/those — для множественного числа.",
         "task": "Напиши 3 предложения: 2 с have got (что у тебя есть) и 1 с this или that."},
        {"title": "Числа, время и дни недели",
         "theory": "Monday, Tuesday, Wednesday…\nВремя: It is 5 o'clock. / It is half past two. — Пол третьего.\nI wake up at 7 am.",
         "task": "Напиши, во сколько ты встаёшь и что делаешь в понедельник (2-3 предложения)."},
        {"title": "Прошлое: was / were",
         "theory": "I was at home yesterday. — Я был дома вчера.\nWe were tired. — Мы устали.\nwas — I/he/she/it, were — you/we/they.",
         "task": "Расскажи 2-3 предложения: где ты был вчера и какое было настроение."},
    ],
    "A2": [
        {"title": "Present Continuous — что происходит сейчас",
         "theory": "am/is/are + глагол-ing:\nI am reading a book now.\nShe is cooking dinner.\nThey are playing football.",
         "task": "Опиши, что происходит вокруг тебя прямо сейчас (3 предложения)."},
        {"title": "Past Simple — рассказ о прошлом",
         "theory": "Правильные глаголы: work → worked, play → played.\nНеправильные: go → went, see → saw, have → had.\nI visited grandma last weekend.",
         "task": "Расскажи 3 предложения о своих прошлых выходных."},
        {"title": "Будущее: will и going to",
         "theory": "will — решение в момент речи: I will help you!\nbe going to — план: I am going to visit Poland in summer.",
         "task": "Напиши 2 плана на будущее с going to и 1 спонтанное обещание с will."},
        {"title": "Сравнения: bigger, more interesting",
         "theory": "Короткие слова: big → bigger, cheap → cheaper.\nДлинные: expensive → more expensive.\nThe best, the most interesting — превосходная степень.",
         "task": "Сравни 2 города, 2 фильма или 2 напитка (3 предложения)."},
        {"title": "Can, must, should",
         "theory": "can — могу: I can swim.\nmust — должен: You must stop here.\nshould — стоит/следует: You should rest.",
         "task": "Дай другу 3 совета с should и напиши 1 вещь, которую ты умеешь делать (can)."},
        {"title": "Some / any и еда",
         "theory": "some — в утверждениях: I have some milk.\nany — в вопросах и отрицаниях: Do we have any bread? I don't have any sugar.",
         "task": "Напиши 3 предложения про еду дома: что есть, чего нет и что купишь."},
    ],
    "B1": [
        {"title": "Present Perfect — опыт и результат",
         "theory": "have/has + V3: I have seen this film. She has never been to Rome.\nМаркеры: already, just, yet, never, ever.",
         "task": "Напиши 3 предложения о своём опыте: что ты уже делал в жизни и чего никогда не делал."},
        {"title": "Past Simple vs Past Continuous",
         "theory": "Длительное действие + короткое событие:\nI was cooking when the phone rang.\nPast Continuous: was/were + -ing.",
         "task": "Напиши 2 предложения по схеме «я делал что-то, когда вдруг…»."},
        {"title": "Условные предложения 1 и 2 типа",
         "theory": "1 тип (реальное): If it rains, I will stay home.\n2 тип (нереальное): If I had money, I would travel the world.",
         "task": "Напиши по одному предложению с If… will и If… would."},
        {"title": "Passive voice — страдательный залог",
         "theory": "be + V3: The cake was made by my mom.\nThis bridge was built in 1950.\nThe house is being repaired.",
         "task": "Напиши 2 предложения в пассиве: про еду, здание или изобретение."},
        {"title": "Фразовые глаголы",
         "theory": "get up — вставать, give up — сдаваться, look forward to — ждать с нетерпением, run out of — заканчиваться (о запасах).",
         "task": "Используй 3 фразовых глагола из урока в своих предложениях."},
        {"title": "Слова-связки",
         "theory": "however — однако, although — хотя, because of — из-за, in my opinion — по моему мнению.\nОни делают речь плавной.",
         "task": "Напиши короткое мнение (3 предложения) о соцсетях, используя however, although и in my opinion."},
    ],
    "B2": [
        {"title": "Present Perfect Continuous",
         "theory": "have/has been + -ing: I have been learning English for 3 years.\nПодчёркивает длительность процесса до сих пор.",
         "task": "Расскажи о 2 занятиях, которыми занимаешься уже долго (for/since)."},
        {"title": "Условные 3 типа и mixed",
         "theory": "3 тип (упущенный шанс): If I had studied, I would have passed.\nMixed: If I had taken that job, I would live in Berlin now.",
         "task": "Напиши 1 предложение 3 типа о своём прошлом и 1 mixed о прошлом, повлиявшем на настоящее."},
        {"title": "Reported speech",
         "theory": "He said (that) he was tired.\nВопрос: She asked where I lived.\nСдвиг времён: present → past.",
         "task": "Передай чужие слова: напиши 2 предложения в косвенной речи."},
        {"title": "Инверсия и усиление",
         "theory": "Never have I seen such a mess!\nNot only did he arrive late, but he also forgot the documents.\nИспользуется для драмы и акцента.",
         "task": "Напиши 2 восклицательных предложения с инверсией (Never have I… / Not only…)."},
        {"title": "Коллокации и продвинутая лексика",
         "theory": "make a decision (не do), take responsibility, heavy rain, tight deadline, narrow-minded.\nСловосочетания важнее отдельных слов.",
         "task": "Используй 4 коллокации из урока в коротком рассказе о рабочей неделе."},
        {"title": "Стиль: формальный и неформальный",
         "theory": "Неформально: Hey! I'm super busy, talk later!\nФормально: Dear Mr. Smith, I regret to inform you that I am unavailable on Monday.\nСледи за тоном: сокращения, сленг, пассив.",
         "task": "Напиши одно и то же сообщение (отказ от встречи) в двух стилях: другу и начальнику."},
    ],
}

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
USERS_FILE = "users.json"
LAST_POST_FILE = "last_post.json"
MINSK_TZ = timezone(timedelta(hours=3))

def minsk_now():
    return datetime.now(MINSK_TZ)

def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default

def save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except OSError as e:
        print(f"File error ({path}): {type(e).__name__}: {e}")

def get_user(uid):
    users = load_json(USERS_FILE, {})
    return users.get(uid, {"level": None, "progress": {}, "awaiting": None})

def set_user(uid, data):
    users = load_json(USERS_FILE, {})
    users[uid] = data
    save_json(USERS_FILE, users)

def clean_md(text):
    if not text:
        return text
    for mark in ("**", "__", "##", "###", "`"):
        text = text.replace(mark, "")
    return text

# ---------- CARD RENDERING ----------

def find_font(size, bold=False):
    from PIL import ImageFont
    names = ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"] if bold else ["DejaVuSans.ttf", "DejaVuSans-Bold.ttf"]
    dirs = [
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/dejavu",
        "/usr/share/fonts",
        os.path.dirname(os.path.abspath(__file__)),
    ]
    for d in dirs:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
    return ImageFont.load_default()

def make_card(word):
    """Рисует карточку слова дня на фирменном фоне. Возвращает BytesIO с PNG."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1080, 1350
    script_dir = os.path.dirname(os.path.abspath(__file__))
    bg_path = os.path.join(script_dir, "card_bg.png")
    img = None
    if os.path.exists(bg_path):
        try:
            bg = Image.open(bg_path).convert("RGB")
            scale = max(W / bg.width, H / bg.height)
            bg = bg.resize((int(bg.width * scale) + 1, int(bg.height * scale) + 1), Image.LANCZOS)
            left = (bg.width - W) // 2
            top = (bg.height - H) // 2
            img = bg.crop((left, top, left + W, top + H))
        except Exception as e:
            print(f"Card: background failed ({type(e).__name__}: {e})")
    if img is None:
        img = Image.new("RGB", (W, H), (14, 20, 36))
        d0 = ImageDraw.Draw(img)
        for i in range(H):
            t = i / H
            d0.line([(0, i), (W, i)], fill=(14 + int(8 * t), 20 + int(18 * t), 36 + int(26 * t)))
    draw = ImageDraw.Draw(img)

    def centered(text, y, font, fill=(255, 255, 255)):
        if not text:
            return
        x1, _, x2, _ = draw.textbbox((0, 0), text, font=font)
        x = (W - (x2 - x1)) // 2
        draw.text((x + 3, y + 3), text, font=font, fill=(0, 0, 0))
        draw.text((x, y), text, font=font, fill=fill)

    def wrap(text, font, max_w):
        lines, cur = [], ""
        for w_ in text.split():
            test = (cur + " " + w_).strip()
            if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = w_
        if cur:
            lines.append(cur)
        return lines

    GOLD = (255, 213, 110)
    LIGHT = (240, 240, 248)
    SOFT = (205, 205, 218)

    f_head = find_font(36, bold=True)
    centered("СЛОВО ДНЯ", 150, f_head, GOLD)
    centered(minsk_now().strftime("%d.%m.%Y"), 200, f_head, SOFT)

    f_word = find_font(170, bold=True)
    for size in range(170, 59, -10):
        f_word = find_font(size, bold=True)
        if draw.textbbox((0, 0), word[0], font=f_word)[2] <= W - 160:
            break
    centered(word[0], 420, f_word, LIGHT)

    f_ipa = find_font(64)
    centered(word[1], 630, f_ipa, GOLD)

    f_tr = find_font(72, bold=True)
    centered(word[2], 740, f_tr, LIGHT)

    f_ex = find_font(46)
    ex_lines = wrap(word[3], f_ex, W - 200)
    y = 900
    for ln in ex_lines:
        centered(ln, y, f_ex, SOFT)
        y += 62

    f_bot = find_font(42, bold=True)
    centered("@english_daily_by", 1230, f_bot, GOLD)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

def word_post_text(word):
    return (
        f"📅 Слово дня — {minsk_now().strftime('%d.%m.%Y')}\n\n"
        f"🔤 <b>{word[0]}</b> [{word[1]}] — {word[2]}\n\n"
        f"💬 {word[3]}\n\n"
        f"✍️ Напиши своё предложение с этим словом — бот-репетитор проверит: @english_daily_lesson_bot"
    )

def send_word_card(chat_id, word):
    text = word_post_text(word)
    try:
        buf = make_card(word)
        bot.send_photo(chat_id, buf, caption=text, parse_mode="HTML")
        print(f"Card sent: {word[0]}")
    except Exception as e:
        print(f"Card error: {type(e).__name__}: {e} — fallback to text")
        bot.send_message(chat_id, text, parse_mode="HTML")

def level_keyboard():
    kb = types.InlineKeyboardMarkup()
    for code, desc in LEVELS_INFO.items():
        kb.add(types.InlineKeyboardButton(f"{code} — {desc}", callback_data=f"level:{code}"))
    kb.add(types.InlineKeyboardButton("🤔 Не знаю уровень — определить за меня", callback_data="level:test"))
    return kb

def menu_keyboard():
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("📚 Продолжить урок", callback_data="learn"))
    kb.add(types.InlineKeyboardButton("🔁 Сменить уровень", callback_data="levels"))
    kb.add(types.InlineKeyboardButton("🔤 Слово дня", callback_data="word"))
    return kb

def lesson_text(data):
    level = data["level"]
    done = data.get("progress", {}).get(level, 0)
    lessons = LESSONS[level]
    if done >= len(lessons):
        return None
    lesson = lessons[done]
    return (
        f"📖 <b>Урок {done + 1} из {len(lessons)} · уровень {level}</b>\n"
        f"<b>{lesson['title']}</b>\n\n"
        f"{lesson['theory']}\n\n"
        f"✍️ <b>Задание:</b> {lesson['task']}\n\n"
        f"Пиши ответ прямо сюда — я проверю и поставлю зачёт ✅"
    )

def send_lesson(chat_id, uid):
    data = get_user(uid)
    if not data.get("level"):
        bot.send_message(chat_id, "Сначала выбери уровень:", reply_markup=level_keyboard())
        return
    text = lesson_text(data)
    if text is None:
        bot.send_message(
            chat_id,
            f"🎓 Ты прошёл все уроки уровня {data['level']}! Отличная работа.\n"
            f"Хочешь подняться выше?",
            reply_markup=level_keyboard(),
        )
        return
    data["awaiting"] = "answer"
    set_user(uid, data)
    bot.send_message(chat_id, text, parse_mode="HTML")

def extract_reply(data):
    try:
        msg = data["choices"][0]["message"]
        return (msg.get("content") or "").strip()
    except (KeyError, IndexError, TypeError):
        return ""

def ask_ai(messages):
    models = [AI_MODEL]
    if AI_MODEL_FALLBACK and AI_MODEL_FALLBACK != AI_MODEL:
        models.append(AI_MODEL_FALLBACK)
    payload = {"messages": messages, "max_tokens": AI_MAX_TOKENS, "temperature": 0.5}
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {AI_API_KEY}"}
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
                        print(f"AI warning: not JSON from {model}: {r.text[:300]}")
                        continue
                    reply = extract_reply(data)
                    if reply:
                        print(f"AI ok: {model}, attempt {attempt + 1}")
                        return clean_md(reply)
                    print(f"AI warning: empty reply from {model}")
                else:
                    print(f"AI error: HTTP {r.status_code} from {model}: {r.text[:300]}")
            except Exception as e:
                print(f"AI error: {type(e).__name__}: {e}")
        time.sleep(3 * (attempt + 1))
    return None

def ai_chat(chat_id, text):
    history = HISTORY.setdefault(chat_id, [])
    history.append({"role": "user", "content": text})
    messages = [{"role": "system", "content": CHAT_SYSTEM_PROMPT}] + history[-MAX_HISTORY:]
    reply = ask_ai(messages)
    if reply:
        history.append({"role": "assistant", "content": reply})
        if len(history) > MAX_HISTORY:
            del history[:-MAX_HISTORY]
    else:
        history.pop()
    return reply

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

# ---------- SCHEDULER ----------

def scheduler_loop():
    while True:
        now = minsk_now()
        today = now.strftime("%Y-%m-%d")
        last = load_json(LAST_POST_FILE, {})
        if last.get("date") != today and now.hour >= POST_HOUR_MINSK:
            word = WORDS[now.toordinal() % len(WORDS)]
            target_chat = CHANNEL_ID or CHANNEL_USERNAME
            try:
                send_word_card(target_chat, word)
                save_json(LAST_POST_FILE, {"date": today})
                print(f"Scheduler: posted word of the day ({word[0]})")
            except Exception as e:
                print(f"Scheduler error: {type(e).__name__}: {e}")
        target = now.replace(hour=POST_HOUR_MINSK, minute=0, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        wait = (target - now).total_seconds()
        print(f"Scheduler: next channel post at {target.strftime('%d.%m.%Y %H:%M')} Minsk (in {int(wait)} s)")
        time.sleep(min(wait + 10, 3600))

threading.Thread(target=scheduler_loop, daemon=True).start()

# ---------- HANDLERS ----------

@bot.message_handler(commands=["start"])
def cmd_start(message):
    uid = str(message.chat.id)
    HISTORY.pop(message.chat.id, None)
    data = get_user(uid)
    if data.get("level"):
        bot.send_message(
            message.chat.id,
            "С возвращением! 🇬🇧\nВыбирай, чем займёмся:",
            reply_markup=menu_keyboard(),
        )
    else:
        bot.send_message(
            message.chat.id,
            "Привет! Я твой репетитор английского 🇬🇧\n\n"
            "Здесь не просто слова — здесь полноценные уроки: короткая теория, "
            "задание, проверка и переход к следующей теме.\n\n"
            "Чтобы подобрать курс, выбери свой уровень:",
            reply_markup=level_keyboard(),
        )

@bot.message_handler(commands=["learn"])
def cmd_learn(message):
    send_lesson(message.chat.id, str(message.chat.id))

@bot.message_handler(commands=["levels"])
def cmd_levels(message):
    bot.send_message(message.chat.id, "Выбери уровень (прогресс каждого уровня сохраняется):",
                     reply_markup=level_keyboard())

@bot.message_handler(commands=["progress"])
def cmd_progress(message):
    data = get_user(str(message.chat.id))
    if not data.get("level"):
        bot.send_message(message.chat.id, "Сначала выбери уровень:", reply_markup=level_keyboard())
        return
    lines = []
    for code in ["A1", "A2", "B1", "B2"]:
        done = data.get("progress", {}).get(code, 0)
        total = len(LESSONS[code])
        bar = "🟩" * (done * 10 // total) + "⬜" * (10 - done * 10 // total)
        mark = " 👈 текущий" if code == data["level"] else ""
        lines.append(f"{code}: {bar} {done}/{total}{mark}")
    bot.send_message(message.chat.id, "📊 Твой прогресс:\n\n" + "\n".join(lines))

@bot.message_handler(commands=["word"])
def cmd_word(message):
    uid = str(message.chat.id)
    used = load_json(WORDS_FILE, {})
    user_used = used.get(uid, [])
    available = [w for w in WORDS if w[0] not in user_used]
    if not available:
        user_used = []
        available = WORDS
    word = random.choice(available)
    user_used.append(word[0])
    used[uid] = user_used
    save_json(WORDS_FILE, used)
    send_word_card(message.chat.id, word)

@bot.message_handler(commands=["postnow"])
def cmd_postnow(message):
    word = WORDS[minsk_now().toordinal() % len(WORDS)]
    send_word_card(CHANNEL_ID or CHANNEL_USERNAME, word)
    save_json(LAST_POST_FILE, {"date": minsk_now().strftime("%Y-%m-%d")})
    bot.send_message(message.chat.id, "Пост ушёл в канал ✅ Проверь — он там?")

@bot.message_handler(commands=["clear"])
def cmd_clear(message):
    HISTORY.pop(message.chat.id, None)
    bot.send_message(message.chat.id, "Память диалога очищена. Начинаем заново! О чём поговорим?")

@bot.callback_query_handler(func=lambda c: True)
def on_callback(call):
    uid = str(call.message.chat.id)
    data = get_user(uid)
    try:
        if call.data.startswith("level:"):
            code = call.data.split(":", 1)[1]
            if code == "test":
                data["awaiting"] = "level_test"
                set_user(uid, data)
                bot.answer_callback_query(call.id)
                bot.send_message(
                    call.message.chat.id,
                    "Напиши 3-5 предложений о себе по-английски: кто ты, чем занимаешься, "
                    "почему учишь язык. Не волнуйся об ошибках — я определю уровень именно по тому, "
                    "как ты пишешь естественно ✍️",
                )
                return
            data["level"] = code
            data["awaiting"] = None
            data.setdefault("progress", {})
            set_user(uid, data)
            bot.answer_callback_query(call.id)
            done = data.get("progress", {}).get(code, 0)
            bot.send_message(
                call.message.chat.id,
                f"Отлично! Уровень <b>{code}</b> выбран.\n"
                f"{LEVELS_INFO[code]}.\n\n"
                f"Пройдено уроков на этом уровне: {done} из {len(LESSONS[code])}.\n"
                f"Первый урок уже ждёт:",
                parse_mode="HTML",
            )
            send_lesson(call.message.chat.id, uid)
        elif call.data == "learn":
            bot.answer_callback_query(call.id)
            send_lesson(call.message.chat.id, uid)
        elif call.data == "levels":
            bot.answer_callback_query(call.id)
            bot.send_message(call.message.chat.id, "Выбери уровень:",
                             reply_markup=level_keyboard())
        elif call.data == "word":
            bot.answer_callback_query(call.id)
            used = load_json(WORDS_FILE, {})
            user_used = used.get(uid, [])
            available = [w for w in WORDS if w[0] not in user_used]
            if not available:
                user_used = []
                available = WORDS
            word = random.choice(available)
            user_used.append(word[0])
            used[uid] = user_used
            save_json(WORDS_FILE, used)
            send_word_card(call.message.chat.id, word)
    except Exception as e:
        print(f"Callback error: {type(e).__name__}: {e}")

@bot.message_handler(func=lambda m: True, content_types=["text"])
def any_text(message):
    uid = str(message.chat.id)
    data = get_user(uid)

    if data.get("awaiting") == "level_test":
        data["awaiting"] = None
        set_user(uid, data)
        bot.send_chat_action(message.chat.id, "typing")
        reply = ask_ai([
            {"role": "system", "content": LEVEL_TEST_PROMPT},
            {"role": "user", "content": f"Текст ученика:\n{message.text}"},
        ])
        if reply and "УРОВЕНЬ:" in reply:
            parts = reply.split("УРОВЕНЬ:", 1)[1].strip().split()
            level = parts[0].strip().strip(",.!?").upper()[:2]
            if level in LEVELS_INFO:
                data["level"] = level
                data["awaiting"] = None
                set_user(uid, data)
                why = reply.split("—", 1)[1].strip() if "—" in reply else ""
                bot.send_message(
                    message.chat.id,
                    f"Определил: твой уровень <b>{level}</b>.\n{why}\n\n"
                    f"Начинаем курс {level} — вот первый урок:",
                    parse_mode="HTML",
                )
                send_lesson(message.chat.id, uid)
                return
        bot.send_message(
            message.chat.id,
            "Не смог точно определить уровень — выбери вручную, это займёт секунду:",
            reply_markup=level_keyboard(),
        )
        return

    if data.get("awaiting") == "answer":
        level = data["level"]
        done = data.get("progress", {}).get(level, 0)
        lessons = LESSONS[level]
        if done >= len(lessons):
            data["awaiting"] = None
            set_user(uid, data)
            send_lesson(message.chat.id, uid)
            return
        lesson = lessons[done]
        bot.send_chat_action(message.chat.id, "typing")
        reply = ask_ai([
            {"role": "system", "content": CHECK_SYSTEM_PROMPT},
            {"role": "user", "content":
                f"Уровень ученика: {level}\n"
                f"Тема урока: {lesson['title']}\n"
                f"Теория урока:\n{lesson['theory']}\n"
                f"Задание: {lesson['task']}\n\n"
                f"Ответ ученика:\n{message.text}"},
        ])
        if not reply:
            bot.send_message(message.chat.id, "Извини, проверка не прошла — попробуй отправить ответ ещё раз.")
            return
        passed = "ОЦЕНКА: ЗАЧЁТ" in reply.upper()
        clean_reply = clean_md(reply.split("ОЦЕНКА:")[0].strip())
        if passed:
            data.setdefault("progress", {})[level] = done + 1
            data["awaiting"] = None
            set_user(uid, data)
            done_new = done + 1
            if done_new >= len(lessons):
                bot.send_message(
                    message.chat.id,
                    f"{clean_reply}\n\n🎓 Это был последний урок уровня {level}! "
                    f"Ты прошёл весь курс. Хочешь перейти на следующий уровень?",
                    reply_markup=level_keyboard(),
                )
            else:
                kb = types.InlineKeyboardMarkup()
                kb.add(types.InlineKeyboardButton("➡️ Следующий урок", callback_data="learn"))
                bot.send_message(
                    message.chat.id,
                    f"✅ Зачёт! Урок {done_new} из {len(lessons)} пройден.\n\n{clean_reply}",
                    reply_markup=kb,
                )
        else:
            bot.send_message(
                message.chat.id,
                f"📝 {clean_reply}\n\nПодправь и пришли ответ снова — я перечитаю 🙌"
            )
        return

    bot.send_chat_action(message.chat.id, "typing")
    reply = ai_chat(message.chat.id, message.text)
    if reply:
        bot.reply_to(message, reply)
    else:
        bot.reply_to(message, "Извини, что-то пошло не так. Попробуй ещё раз через минуту.")

print("Bot starting polling...")
while True:
    try:
        bot.polling(non_stop=True, timeout=30, skip_pending=True)
    except Exception as e:
        print(f"Polling restarted after: {type(e).__name__}")
        time.sleep(5)
