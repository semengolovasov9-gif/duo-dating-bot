
import os
import html
import sqlite3
import logging

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(level=logging.INFO)

DB_NAME = "duo.db"

MENU = [
    ["❤️ Создать анкету", "🔎 Смотреть анкеты"],
    ["💌 Мои симпатии", "👤 Мой профиль"],
    ["ℹ️ Помощь"],
]

def init_db():
    with sqlite3.connect(DB_NAME) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                user_id INTEGER PRIMARY KEY,
                name TEXT,
                age INTEGER,
                gender TEXT,
                city TEXT,
                seeking TEXT,
                purpose TEXT,
                photo TEXT,
                about TEXT
            )
        """)

def get_profile(user_id):
    with sqlite3.connect(DB_NAME) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (user_id,)
        ).fetchone()
        return dict(row) if row else None

def save_profile(user_id, data):
    with sqlite3.connect(DB_NAME) as db:
        db.execute("""
            INSERT INTO profiles
            (user_id, name, age, gender, city, seeking,
             purpose, photo, about)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
            name=excluded.name,
            age=excluded.age,
            gender=excluded.gender,
            city=excluded.city,
            seeking=excluded.seeking,
            purpose=excluded.purpose,
            photo=excluded.photo,
            about=excluded.about
        """, (
            user_id,
            data["name"],
            data["age"],
            data["gender"],
            data["city"],
            data["seeking"],
            data["purpose"],
            data.get("photo"),
            data["about"],
        ))

def keyboard(rows):
    return ReplyKeyboardMarkup(
        rows,
        resize_keyboard=True,
        one_time_keyboard=True
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    profile = get_profile(update.effective_user.id)

    await update.message.reply_text(
        "❤️ Добро пожаловать в DUO!\n\n"
        "Знакомься, общайся и находи близких по духу людей!\n\n"
        "Сервис предназначен только для пользователей от 18 лет.",
        reply_markup=keyboard(MENU)
    )

    if not profile:
        await begin_registration(update, context)

async def begin_registration(update, context):
    context.user_data.clear()
    context.user_data["step"] = "consent"

    await update.effective_message.reply_text(
        "❤️ Давай создадим твою анкету!\n\n"
        "Твои данные будут сохранены в DUO и использованы "
        "для работы анкеты и знакомств. Часть сведений, "
        "включая фото, город и описание, будет видна другим "
        "пользователям.\n\n"
        "Продолжая, ты подтверждаешь, что тебе уже исполнилось 18 лет.",
        reply_markup=keyboard([
            ["✅ Согласен, продолжить"],
            ["❌ Отмена"]
        ])
    )

async def profile_command(update, context):
    profile = get_profile(update.effective_user.id)

    if not profile:
        await update.message.reply_text(
            "У тебя пока нет анкеты. Нажми «❤️ Создать анкету»."
        )
        return

    text = (
        f"👤 <b>{html.escape(profile['name'])}</b>, "
        f"{profile['age']}\n"
        f"⚧ Пол: {html.escape(profile['gender'])}\n"
        f"📍 Город: {html.escape(profile['city'])}\n"
        f"🔎 Ищет: {html.escape(profile['seeking'])}\n"
        f"❤️ Цель: {html.escape(profile['purpose'])}\n\n"
        f"📝 О себе:\n{html.escape(profile['about'])}"
    )

    if profile["photo"]:
        await update.message.reply_photo(
            photo=profile["photo"],
            caption=text,
            parse_mode="HTML"
        )
    else:
        await update.message.reply_text(text, parse_mode="HTML")

async def finish_profile(update, context):
    data = context.user_data
    save_profile(update.effective_user.id, data)
    context.user_data.clear()

    await update.message.reply_text(
        "🎉 Твоя анкета DUO создана!\n\n"
        "Теперь ты можешь открыть «👤 Мой профиль».\n"
        "Поиск анкет и симпатии добавим следующим этапом.",
        reply_markup=keyboard(MENU)
    )

async def handle_photo(update, context):
    if context.user_data.get("step") != "photo":
        return

    photo = update.message.photo[-1]
    context.user_data["photo"] = photo.file_id
    context.user_data["step"] = "about"

    await update.message.reply_text(
        "📝 Расскажи немного о себе.\n"
        "Что любишь, чем увлекаешься, кого хотел(а) бы встретить?"
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    step = context.user_data.get("step")

    if text == "❌ Отмена" or text == "/cancel":
        context.user_data.clear()
        await update.message.reply_text(
            "Регистрация отменена.",
            reply_markup=keyboard(MENU)
        )
        return

    if step == "consent":
        if text != "✅ Согласен, продолжить":
            await update.message.reply_text(
                "Чтобы продолжить, нажми «✅ Согласен, продолжить»."
            )
            return

        context.user_data["step"] = "name"
        await update.message.reply_text("Как тебя зовут?")
        return

    if step == "name":
        if len(text) < 2 or len(text) > 40:
            await update.message.reply_text("Введи имя от 2 до 40 символов.")
            return

        context.user_data["name"] = text
        context.user_data["step"] = "age"
        await update.message.reply_text("Сколько тебе лет? (18+)")
        return

    if step == "age":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await update.message.reply_text(
                "Регистрация доступна только с 18 лет. "
                "Введи возраст от 18 до 100."
            )
            return

        context.user_data["age"] = int(text)
        context.user_data["step"] = "gender"
        await update.message.reply_text(
            "Укажи свой пол:",
            reply_markup=keyboard([["Мужской", "Женский"], ["❌ Отмена"]])
        )
        return

    if step == "gender":
        if text not in ["Мужской", "Женский"]:
            await update.message.reply_text("Выбери вариант на клавиатуре.")
            return

        context.user_data["gender"] = text
        context.user_data["step"] = "city"
        await update.message.reply_text("В каком ты городе?")
        return

    if step == "city":
        if len(text) < 2 or len(text) > 60:
            await update.message.reply_text("Укажи название города.")
            return

        context.user_data["city"] = text
        context.user_data["step"] = "seeking"
        await update.message.reply_text(
            "Кого ты хочешь найти?",
            reply_markup=keyboard([
                ["Мужчину", "Женщину"],
                ["Не имеет значения"],
                ["❌ Отмена"]
            ])
        )
        return

    if step == "seeking":
        if text not in ["Мужчину", "Женщину", "Не имеет значения"]:
            await update.message.reply_text("Выбери вариант на клавиатуре.")
            return

        context.user_data["seeking"] = text
        context.user_data["step"] = "purpose"
        await update.message.reply_text(
            "Какова цель знакомства?",
            reply_markup=keyboard([
                ["❤️ Серьёзные отношения"],
                ["😊 Общение и дружба"],
                ["💬 Лёгкое общение"],
                ["🤝 Пока не определился(ась)"],
                ["❌ Отмена"]
            ])
        )
        return

    if step == "purpose":
        choices = [
            "❤️ Серьёзные отношения",
            "😊 Общение и дружба",
            "💬 Лёгкое общение",
            "🤝 Пока не определился(ась)"
        ]
        if text not in choices:
            await update.message.reply_text("Выбери вариант на клавиатуре.")
            return

        context.user_data["purpose"] = text
        context.user_data["step"] = "photo"
        await update.message.reply_text(
            "📸 Отправь свою фотографию.\n"
            "Она будет отображаться в анкете.\n\n"
            "Если пока не хочешь добавлять фото, нажми «Пропустить».",
            reply_markup=keyboard([["Пропустить"], ["❌ Отмена"]])
        )
        return

    if step == "photo":
        if text != "Пропустить":
            await update.message.reply_text(
                "Отправь фотографию как фото или нажми «Пропустить»."
            )
            return

        context.user_data["photo"] = None
        context.user_data["step"] = "about"
        await update.message.reply_text("📝 Напиши немного о себе.")
        return

    if step == "about":
        if len(text) > 500:
            await update.message.reply_text(
                "Слишком длинный текст. Максимум 500 символов."
            )
            return

        context.user_data["about"] = text
        await finish_profile(update, context)
        return

    if text == "❤️ Создать анкету":
        await begin_registration(update, context)
    elif text == "👤 Мой профиль":
        await profile_command(update, context)
    elif text == "🔎 Смотреть анкеты":
        await update.message.reply_text(
            "🔎 Поиск анкет добавим следующим этапом."
        )
    elif text == "💌 Мои симпатии":
        await update.message.reply_text(
            "💌 Симпатии добавим следующим этапом."
        )
    elif text == "ℹ️ Помощь":
        await update.message.reply_text(
            "DUO — знакомства, дружба и общение ❤️\n"
            "Сервис предназначен для пользователей от 18 лет.\n"
            "Для отмены регистрации отправь /cancel."
        )
    else:
        await update.message.reply_text(
            "Выбери действие в меню или отправь /start."
        )

async def help_command(update, context):
    await update.message.reply_text(
        "DUO — знакомства, дружба и общение ❤️\n"
        "Создать анкету — через меню.\n"
        "Мой профиль — посмотреть свою анкету.\n"
        "/cancel — отменить регистрацию."
    )

def main():
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise RuntimeError("Не задан BOT_TOKEN")

    init_db()

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("cancel", handle_text))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    app.run_polling()

if __name__ == "__main__":
    main()
    
