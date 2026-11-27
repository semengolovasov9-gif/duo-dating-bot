
import os
import logging
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)

MENU = [
    ["❤️ Создать анкету", "🔎 Смотреть анкеты"],
    ["💌 Мои симпатии", "👤 Мой профиль"],
    ["ℹ️ Помощь"]
]

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = ReplyKeyboardMarkup(
        MENU, resize_keyboard=True
    )
    await update.message.reply_text(
        "❤️ Добро пожаловать в DUO!\n\n"
        "Знакомься, общайся и находи свою любовь "
        "по всей России!\n\n"
        "Сервис предназначен для пользователей от 18 лет.\n"
        "Выбери действие в меню:",
        reply_markup=keyboard
    )

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text

    if text == "❤️ Создать анкету":
        await update.message.reply_text(
            "Создание анкеты скоро появится ❤️"
        )
    elif text == "🔎 Смотреть анкеты":
        await update.message.reply_text(
            "Поиск анкет скоро появится 🔎"
        )
    elif text == "💌 Мои симпатии":
        await update.message.reply_text(
            "Здесь будут твои симпатии 💌"
        )
    elif text == "👤 Мой профиль":
        await update.message.reply_text(
            "Здесь будет твоя анкета 👤"
        )
    elif text == "ℹ️ Помощь":
        await update.message.reply_text(
            "DUO — знакомства, дружба и общение ❤️"
        )

def main():
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise RuntimeError("Не задан BOT_TOKEN")

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, menu))
    app.run_polling()

if __name__ == "__main__":
    main()
  
