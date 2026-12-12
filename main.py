import os
import threading
import logging
from datetime import datetime, timezone
from flask import Flask, jsonify
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
ADMIN_IDS = {int(x.strip()) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip().isdigit()}

app = Flask(__name__)
drafts = {}

@app.get("/")
def home():
    return jsonify({
        "service": "SHARIFI AI Reporting Agent",
        "status": "running",
        "note": "This service prepares evidence-based report drafts; it does not mass-submit reports."
    })

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_IDS and update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("دسترسی شما فعال نیست.")
        return
    keyboard = [[InlineKeyboardButton("ساخت گزارش جدید", callback_data="new")]]
    await update.message.reply_text(
        "به SHARIFI AI خوش آمدید.\n"
        "لینک محتوای عمومی را بفرستید تا یک پرونده بررسی و متن گزارش پیشنهادی ساخته شود.\n"
        "گزارش فقط باید بر اساس شواهد واقعی باشد.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def new_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    context.user_data["stage"] = "platform"
    keyboard = [
        [InlineKeyboardButton(p, callback_data=f"platform:{p}")]
        for p in ["Facebook", "Instagram", "TikTok", "YouTube", "Telegram", "X"]
    ]
    await q.edit_message_text("پلتفرم را انتخاب کنید:", reply_markup=InlineKeyboardMarkup(keyboard))

async def choose_platform(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    platform = q.data.split(":", 1)[1]
    context.user_data["platform"] = platform
    context.user_data["stage"] = "link"
    await q.edit_message_text(f"پلتفرم: {platform}\nحالا لینک عمومی پست یا پروفایل را بفرستید.")

async def receive_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    stage = context.user_data.get("stage")
    text = (update.message.text or "").strip()
    if stage == "link":
        if not text.startswith(("https://", "http://")):
            await update.message.reply_text("لطفاً یک لینک معتبر با https:// بفرستید.")
            return
        context.user_data["link"] = text
        context.user_data["stage"] = "issue"
        keyboard = [
            [InlineKeyboardButton("نفرت‌پراکنی", callback_data="issue:Hate speech")],
            [InlineKeyboardButton("تهدید یا تحریک خشونت", callback_data="issue:Threats or incitement")],
            [InlineKeyboardButton("نقض حریم خصوصی", callback_data="issue:Privacy violation")],
            [InlineKeyboardButton("محتوای جنسی نامناسب", callback_data="issue:Sexually explicit content")],
            [InlineKeyboardButton("اطلاعات نادرست", callback_data="issue:False information")],
            [InlineKeyboardButton("سایر موارد", callback_data="issue:Other")],
        ]
        await update.message.reply_text("نوع تخلف احتمالی را انتخاب کنید:", reply_markup=InlineKeyboardMarkup(keyboard))
    elif stage == "evidence":
        context.user_data["evidence"] = text
        await build_report(update, context)
    else:
        await update.message.reply_text("برای آغاز، /start را بزنید.")

async def choose_issue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    issue = q.data.split(":", 1)[1]
    context.user_data["issue"] = issue
    context.user_data["stage"] = "evidence"
    await q.edit_message_text(
        "شواهد مشخص را کوتاه بنویسید؛ مثلاً نقل‌قول، زمان انتشار یا توضیح محتوای قابل مشاهده.\n"
        "از حدس، توهین یا ادعای تأییدنشده خودداری کنید."
    )

async def build_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    d = context.user_data
    platform = d.get("platform", "Unknown")
    link = d.get("link", "")
    issue = d.get("issue", "Other")
    evidence = d.get("evidence", "")
    report = (
        f"Subject: Request for review – {issue}\\n\\n"
        f"I am requesting a review of the following {platform} content:\\n{link}\\n\\n"
        f"Reason for concern: {issue}.\\n\\n"
        f"Relevant details/evidence provided by the reporter:\\n{evidence}\\n\\n"
        "Please review the content against your Community Standards and take any action "
        "you consider appropriate if a violation is confirmed. I am submitting this "
        "report in good faith and request an impartial review."
    )
    await update.message.reply_text(
        "پیش‌نویس گزارش آماده شد. پیش از ارسال، صحت شواهد را بررسی کنید:\n\n" + report
    )
    context.user_data.clear()

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("/start — آغاز\n/help — راهنما")

def run_bot():
    if not TOKEN:
        logging.error("TELEGRAM_BOT_TOKEN is missing")
        return
    application = Application.builder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_cmd))
    application.add_handler(CallbackQueryHandler(new_report, pattern="^new$"))
    application.add_handler(CallbackQueryHandler(choose_platform, pattern="^platform:"))
    application.add_handler(CallbackQueryHandler(choose_issue, pattern="^issue:"))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text))
    application.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN in Render Environment Variables.")
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
