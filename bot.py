import logging
import time
import json
import asyncio
import threading
import os
from contextlib import closing
from collections import defaultdict
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, ContextTypes, CommandHandler,
    MessageHandler, filters, CallbackQueryHandler
)
from telegram.error import TelegramError, Forbidden

# ==================== تنظیمات ====================
# توکن و کانال‌ها را اینجا وارد کنید
BOT_TOKEN = "توکن_ربات_خود_را_اینجا_بگذارید"
CHANNEL_IDS = ["@your_channel_1", "-1001234567890"]
CHANNEL_LINKS = ["https://t.me/your_channel_1", "https://t.me/your_channel_2"]

# آدرس سرویس شما در رندر (بعد از ساخت سرویس در رندر این را پر کنید)
# مثال: https://my-telegram-bot.onrender.com
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://YOUR-APP-NAME.onrender.com")

TOTAL_QUESTIONS = 24
MIN_QUESTIONS_PER_LEVEL = 2
TIME_LIMITS = {"A1": 45, "A2": 45, "B1": 60, "B2": 60, "C1": 90, "C2": 90}

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== وب‌سرور برای بیدار نگه داشتن رندر ====================
flask_app = Flask(__name__)

@flask_app.route('/')
def health_check():
    return "Bot is running!", 200

def run_flask():
    flask_app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))

# ==================== بانک سوالات ====================
QUESTIONS = {
    "A1": [
        {"q": "I ___ a student.", "options": ["is", "am", "are"], "answer": 1},
        {"q": "She ___ a book every night.", "options": ["read", "reads", "reading"], "answer": 1},
        {"q": "This is ___ apple.", "options": ["a", "an", "the"], "answer": 1},
        {"q": "They ___ from Iran.", "options": ["is", "am", "are"], "answer": 2},
        {"q": "I have two ___.", "options": ["cat", "cats", "cates"], "answer": 1},
        {"q": "The opposite of 'big' is ___.", "options": ["small", "tall", "long"], "answer": 0},
        {"q": "We eat breakfast in the ___.", "options": ["morning", "evening", "night"], "answer": 0},
        {"q": "He ___ a car.", "options": ["have", "has", "haves"], "answer": 1},
    ],
    "A2": [
        {"q": "Yesterday, I ___ to the park.", "options": ["go", "went", "gone"], "answer": 1},
        {"q": "She is ___ than her sister.", "options": ["tall", "taller", "tallest"], "answer": 1},
        {"q": "I have lived here ___ 2015.", "options": ["for", "since", "from"], "answer": 1},
        {"q": "If it rains, we ___ at home.", "options": ["stay", "will stay", "stayed"], "answer": 1},
        {"q": "I'm good ___ math.", "options": ["in", "at", "on"], "answer": 1},
        {"q": "The opposite of 'expensive' is ___.", "options": ["cheap", "rich", "costly"], "answer": 0},
        {"q": "She ___ TV when I called.", "options": ["watched", "was watching", "watches"], "answer": 1},
        {"q": "I'd like ___ coffee, please.", "options": ["some", "any", "a"], "answer": 0},
    ],
    "B1": [
        {"q": "I ___ TV when the phone rang.", "options": ["watched", "was watching", "have watched"], "answer": 1},
        {"q": "She asked me where I ___.", "options": ["live", "lived", "do live"], "answer": 1},
        {"q": "By the time we arrived, the movie ___.", "options": ["started", "has started", "had started"], "answer": 2},
        {"q": "He suggested ___ a break.", "options": ["to take", "taking", "take"], "answer": 1},
        {"q": "The word 'brief' means ___.", "options": ["long", "short", "boring"], "answer": 1},
        {"q": "I'm looking forward to ___ you.", "options": ["see", "seeing", "seen"], "answer": 1},
        {"q": "She's been working here ___ three years.", "options": ["since", "for", "from"], "answer": 1},
        {"q": "Choose the synonym of 'happy':", "options": ["sad", "glad", "angry"], "answer": 1},
    ],
    "B2": [
        {"q": "If I ___ known, I would have come.", "options": ["have", "had", "would have"], "answer": 1},
        {"q": "The report ___ by the manager yesterday.", "options": ["wrote", "was written", "has written"], "answer": 1},
        {"q": "She's used ___ up early.", "options": ["to get", "to getting", "get"], "answer": 1},
        {"q": "Not only ___ late, but he also forgot the documents.", "options": ["he was", "was he", "he is"], "answer": 1},
        {"q": "The word 'inevitable' means ___.", "options": ["avoidable", "unavoidable", "uncertain"], "answer": 1},
        {"q": "He was accused ___ stealing.", "options": ["of", "for", "with"], "answer": 0},
        {"q": "I wish I ___ more time yesterday.", "options": ["had", "had had", "have"], "answer": 1},
        {"q": "The plan is still ___ discussion.", "options": ["under", "in", "on"], "answer": 0},
    ],
    "C1": [
        {"q": "Had I known the consequences, I ___ differently.", "options": ["would act", "would have acted", "had acted"], "answer": 1},
        {"q": "The proposal is ___ to criticism.", "options": ["vulnerable", "vulnerability", "vulnerably"], "answer": 0},
        {"q": "He spoke with such ___ that everyone was convinced.", "options": ["conviction", "convict", "convincingly"], "answer": 0},
        {"q": "___ the bad weather, the event went ahead.", "options": ["Despite", "Although", "However"], "answer": 0},
        {"q": "The word 'ubiquitous' means ___.", "options": ["rare", "everywhere", "hidden"], "answer": 1},
        {"q": "She managed to ___ the issue without conflict.", "options": ["defuse", "diffuse", "refuse"], "answer": 0},
        {"q": "So ___ was the performance that the audience stood up.", "options": ["impressive", "impressed", "impressively"], "answer": 0},
        {"q": "He was ___ to accept the offer.", "options": ["reluctant", "reluctance", "reluctantly"], "answer": 0},
    ],
    "C2": [
        {"q": "The speech was full of ___ , designed to mislead the public.", "options": ["equivocation", "equivalence", "equation"], "answer": 0},
        {"q": "Such was the ___ of the storm that all flights were cancelled.", "options": ["severity", "severe", "severely"], "answer": 0},
        {"q": "Were it not for her ___, the project would have failed.", "options": ["perspicacity", "perspicuous", "perspicuously"], "answer": 0},
        {"q": "He managed to ___ the committee with his eloquence.", "options": ["placate", "place", "plate"], "answer": 0},
        {"q": "The argument was so ___ that no one could follow it.", "options": ["convoluted", "convivial", "conventional"], "answer": 0},
        {"q": "She gave a ___ account of the events, omitting nothing.", "options": ["meticulous", "superficial", "vague"], "answer": 0},
        {"q": "His remarks were ___ , open to multiple interpretations.", "options": ["ambiguous", "unambiguous", "definitive"], "answer": 0},
        {"q": "___ as it may seem, the theory has strong evidence.", "options": ["Counterintuitive", "Counterintuitively", "Counter"], "answer": 0},
    ],
}

LEVEL_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]
LEVEL_INDEX = {lvl: i for i, lvl in enumerate(LEVEL_ORDER)}

DESCRIPTIONS = {
    "A1": "مبتدی — می‌توانید عبارات بسیار ساده و روزمره را درک کنید.",
    "A2": "ابتدایی — می‌توانید جملات ساده درباره موضوعات آشنا را بفهمید.",
    "B1": "متوسط — می‌توانید با موقعیت‌های روزمره کنار بیایید.",
    "B2": "متوسط بالا — می‌توانید متون پیچیده را درک کنید و روان صحبت کنید.",
    "C1": "پیشرفته — تسلط خوبی دارید و در محیط‌های آکادمیک عمل می‌کنید.",
    "C2": "تسلط کامل — تقریباً در سطح گویشور بومی هستید.",
}

# ==================== حافظه موقت برای رندر (بدون دیتابیس) ====================
# در رندر رایگان فایل‌ها پاک می‌شوند، پس وضعیت را در RAM نگه می‌داریم
user_sessions = {}
active_timers = {}

def get_user_state(user_id):
    return user_sessions.get(user_id)

def save_user_state(user_id, state):
    user_sessions[user_id] = state

def delete_user_state(user_id):
    if user_id in user_sessions:
        del user_sessions[user_id]

def cancel_timer(user_id):
    task = active_timers.pop(user_id, None)
    if task and not task.done():
        task.cancel()

# ==================== مدیریت تایمر ====================
async def countdown_task(user_id: int, deadline: float, context: ContextTypes.DEFAULT_TYPE):
    try:
        while True:
            remaining = int(deadline - time.time())
            if remaining <= 0:
                break
            await asyncio.sleep(min(5, remaining))
        await on_timeout(user_id, context)
    except asyncio.CancelledError:
        pass

async def on_timeout(user_id: int, context: ContextTypes.DEFAULT_TYPE):
    state = get_user_state(user_id)
    if not state or state.get("finished") or not state.get("current_q_key"):
        return

    lvl = state["current_q_key"].split(":", 1)[0]
    state["answers"].append({"level": lvl, "correct": False, "timeout": True})
    state["current_level_idx"] = max(state["current_level_idx"] - 1, 0)
    state["current_q_key"] = ""
    save_user_state(user_id, state)

    try:
        await context.bot.send_message(chat_id=user_id, text="⏱ زمان تمام شد! این سوال نادرست ثبت شد.")
    except TelegramError:
        pass

    if len(state["answers"]) >= TOTAL_QUESTIONS:
        await finish_quiz(user_id, context)
    else:
        await send_next_question(user_id, context)

# ==================== بررسی عضویت ====================
async def check_membership(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    for channel_id in CHANNEL_IDS:
        try:
            member = await context.bot.get_chat_member(chat_id=channel_id, user_id=user_id)
            if member.status in ('left', 'kicked'):
                return False
        except (TelegramError, Forbidden) as e:
            logger.error(f"Membership check failed: {e}")
            return False
    return True

# ==================== انتخاب سوال ====================
def pick_next_question(level_idx: int, asked_keys: set) -> tuple:
    levels_to_try = [level_idx]
    if level_idx > 0: levels_to_try.append(level_idx - 1)
    if level_idx < len(LEVEL_ORDER) - 1: levels_to_try.append(level_idx + 1)

    for li in levels_to_try:
        lvl = LEVEL_ORDER[li]
        for q in QUESTIONS[lvl]:
            key = f"{lvl}:{q['q']}"
            if key not in asked_keys:
                return li, lvl, q, key
    return None, None, None, None

# ==================== ارسال سوال ====================
async def send_next_question(user_id: int, context: ContextTypes.DEFAULT_TYPE):
    state = get_user_state(user_id)
    if not state or state.get("finished"):
        return

    if len(state["answers"]) >= TOTAL_QUESTIONS:
        await finish_quiz(user_id, context)
        return

    li, lvl, q, key = pick_next_question(state["current_level_idx"], set(state["asked"]))
    if q is None:
        await finish_quiz(user_id, context)
        return

    state["asked"].append(key)
    time_limit = TIME_LIMITS.get(lvl, 60)
    deadline = time.time() + time_limit
    state["current_q_key"] = key
    state["question_sent_at"] = deadline
    save_user_state(user_id, state)

    q_num = len(state["answers"]) + 1
    text = f"📝 سوال {q_num} از {TOTAL_QUESTIONS}  [{lvl}]\n\n{q['q']}\n\n"
    for i, opt in enumerate(q['options']):
        text += f"{i+1}. {opt}\n"
    text += f"\n⏱ زمان: {time_limit} ثانیه"

    try:
        await context.bot.send_message(chat_id=user_id, text=text)
        cancel_timer(user_id)
        active_timers[user_id] = asyncio.create_task(countdown_task(user_id, deadline, context))
    except TelegramError as e:
        logger.error(f"Failed to send question: {e}")

# ==================== پردازش پاسخ ====================
async def handle_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()
    state = get_user_state(user_id)
    
    if not state or state.get("finished") or not state.get("current_q_key"):
        return

    if time.time() > state["question_sent_at"]:
        await update.message.reply_text("⏱ زمان این سوال تمام شده است.")
        return

    if not text.isdigit() or int(text) not in (1, 2, 3):
        await update.message.reply_text("لطفاً فقط عدد ۱، ۲ یا ۳ را ارسال کنید.")
        return

    cancel_timer(user_id)
    lvl, qtext = state["current_q_key"].split(":", 1)
    q_data = next((q for q in QUESTIONS[lvl] if q["q"] == qtext), None)
    if not q_data: return

    is_correct = (int(text) - 1 == q_data["answer"])
    state["answers"].append({"level": lvl, "correct": is_correct})
    state["current_level_idx"] = min(state["current_level_idx"] + 1, len(LEVEL_ORDER) - 1) if is_correct else max(state["current_level_idx"] - 1, 0)
    state["current_q_key"] = ""
    save_user_state(user_id, state)

    if is_correct:
        await update.message.reply_text("✅ درست بود!")
    else:
        await update.message.reply_text(f"❌ نادرست. پاسخ صحیح: {q_data['options'][q_data['answer']]}")

    if len(state["answers"]) >= TOTAL_QUESTIONS:
        await finish_quiz(user_id, context)
    else:
        await send_next_question(user_id, context)

# ==================== محاسبه سطح و پایان آزمون ====================
def compute_final_level(answers: list) -> str:
    stats = defaultdict(lambda: {"correct": 0, "total": 0})
    for a in answers:
        stats[a["level"]]["total"] += 1
        if a["correct"]: stats[a["level"]]["correct"] += 1

    ratios = {lvl: (stats[lvl]["correct"] / stats[lvl]["total"]) if stats[lvl]["total"] >= MIN_QUESTIONS_PER_LEVEL else None for lvl in LEVEL_ORDER}
    final = "A1"
    for lvl in LEVEL_ORDER:
        if ratios[lvl] is not None and ratios[lvl] >= 0.65:
            idx = LEVEL_INDEX[lvl]
            if idx == 0 or (ratios[LEVEL_ORDER[idx-1]] is not None and ratios[LEVEL_ORDER[idx-1]] >= 0.50):
                final = lvl
    return final

async def finish_quiz(user_id: int, context: ContextTypes.DEFAULT_TYPE):
    cancel_timer(user_id)
    state = get_user_state(user_id)
    if not state: return
    final_level = compute_final_level(state["answers"])

    stats = defaultdict(lambda: {"correct": 0, "total": 0})
    for a in state["answers"]:
        stats[a["level"]]["total"] += 1
        if a["correct"]: stats[a["level"]]["correct"] += 1

    report = "✅ آزمون تمام شد!\n\n📊 نتیجه تفصیلی:\n"
    for lvl in LEVEL_ORDER:
        if stats[lvl]["total"] > 0:
            report += f"• {lvl}: {stats[lvl]['correct']} از {stats[lvl]['total']}\n"
    report += f"\n🎯 سطح نهایی شما: **{final_level}**\n\n{DESCRIPTIONS[final_level]}"

    try:
        await context.bot.send_message(chat_id=user_id, text=report, parse_mode='Markdown')
    except TelegramError as e:
        logger.error(f"Failed to send report: {e}")

    delete_user_state(user_id)

# ==================== دستورات ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not await check_membership(user_id, context):
        keyboard = [[InlineKeyboardButton(f"عضویت در کانال {i+1}", url=link)] for i, link in enumerate(CHANNEL_LINKS)]
        keyboard.append([InlineKeyboardButton("✅ عضو شدم، بررسی کن", callback_data="check_join")])
        await update.message.reply_text("ابتدا در کانال‌های زیر عضو شوید:", reply_markup=InlineKeyboardMarkup(keyboard))
        return
    await start_quiz(user_id, context)

async def start_quiz(user_id: int, context: ContextTypes.DEFAULT_TYPE):
    cancel_timer(user_id)
    save_user_state(user_id, {"current_level_idx": 1, "asked": [], "answers": [], "current_q_key": "", "question_sent_at": 0, "finished": False})
    await send_next_question(user_id, context)

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    cancel_timer(user_id)
    delete_user_state(user_id)
    await update.message.reply_text("آزمون لغو شد. با /start دوباره شروع کنید.")

async def check_join_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    if await check_membership(user_id, context):
        await query.edit_message_text("✅ عضویت تایید شد! در حال شروع آزمون...")
        await start_quiz(user_id, context)
    else:
        await query.answer("❌ شما هنوز عضو نشده‌اید!", show_alert=True)

# ==================== اجرای اصلی با Webhook ====================
if __name__ == '__main__':
    # اجرای وب‌سرور Flask در یک Thread جداگانه برای بیدار نگه داشتن رندر
    threading.Thread(target=run_flask, daemon=True).start()

    # ساخت اپلیکیشن تلگرام
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(check_join_callback, pattern="check_join"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_answer))

    # راه‌اندازی Webhook
    logger.info(f"Starting webhook on {RENDER_EXTERNAL_URL}")
    app.run_webhook(
        listen="0.0.0.0",
        port=int(os.environ.get('PORT', 8080)),
        url_path=BOT_TOKEN,
        webhook_url=f"{RENDER_EXTERNAL_URL}/{BOT_TOKEN}"
)
