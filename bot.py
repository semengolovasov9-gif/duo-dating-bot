
import os
import html
import sqlite3
import logging

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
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


def connect():
    db = sqlite3.connect(DB_NAME)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect() as db:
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

        db.execute("""
            CREATE TABLE IF NOT EXISTS likes (
                user_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, target_id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS skips (
                user_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, target_id)
            )
        """)


def get_profile(user_id):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (user_id,)
        ).fetchone()
        return dict(row) if row else None


def save_profile(user_id, data):
    with connect() as db:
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


def get_candidates(user_id):
    me = get_profile(user_id)
    if not me:
        return []

    with connect() as db:
        rows = db.execute("""
            SELECT p.*
            FROM profiles p
            WHERE p.user_id != ?
              AND p.age >= 18
              AND (
                p.user_id NOT IN (
                    SELECT target_id FROM likes WHERE user_id = ?
                )
              )
              AND (
                p.user_id NOT IN (
                    SELECT target_id FROM skips WHERE user_id = ?
                )
              )
            ORDER BY p.user_id DESC
        """, (user_id, user_id, user_id)).fetchall()

    candidates = []
    for row in rows:
        person = dict(row)

        if me["seeking"] != "Не имеет значения":
            expected_gender = (
                "Мужской" if me["seeking"] == "Мужчину"
                else "Женский"
            )
            if person["gender"] != expected_gender:
                continue

        if person["seeking"] != "Не имеет значения":
            expected_gender = (
                "Мужской" if person["seeking"] == "Мужчину"
                else "Женский"
            )
            if me["gender"] != expected_gender:
                continue

        candidates.append(person)

    return candidates


async def show_candidate(update, context, edit=False):
    user_id = update.effective_user.id
    candidates = get_candidates(user_id)

    if not candidates:
        message = (
            "Пока новых анкет нет ❤️\n\n"
            "Пригласи друзей в DUO, чтобы знакомиться!"
        )
        if edit:
            await update.edit_message_text(message)
        else:
            await update.message.reply_text(message)
        return

    index = context.user_data.get("candidate_index", 0)

    if index >= len(candidates):
        context.user_data["candidate_index"] = 0
        index = 0

    person = candidates[index]
    context.user_data["candidate_id"] = person["user_id"]

    text = (
        f"👤 <b>{html.escape(person['name'])}</b>, "
        f"{person['age']}\n"
        f"📍 {html.escape(person['city'])}\n"
        f"❤️ {html.escape(person['purpose'])}\n\n"
        f"📝 {html.escape(person['about'])}"
    )

    buttons = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "❤️ Нравится",
                callback_data=f"like:{person['user_id']}"
            ),
            InlineKeyboardButton(
                "⏭ Дальше",
                callback_data=f"skip:{person['user_id']}"
            )
        ]
    ])

    if edit:
        try:
            await update.edit_message_text(
                text,
                reply_markup=buttons,
                parse_mode="HTML"
            )
        except Exception:
            await update.message.reply_text(
                text,
                reply_markup=buttons,
                parse_mode="HTML"
            )
        return

    if person["photo"]:
        await update.message.reply_photo(
            photo=person["photo"],
            caption=text,
            reply_markup=buttons,
            parse_mode="HTML"
        )
    else:
        await update.message.reply_text(
            text,
            reply_markup=buttons,
            parse_mode="HTML"
        )


async def handle_vote(update, context):
    query = update.callback_query
    await query.answer()

    action, target = query.data.split(":")
    target_id = int(target)
    user_id = query.from_user.id

    if user_id == target_id:
        await query.answer("Нельзя выбрать себя!", show_alert=True)
        return

    if not get_profile(user_id):
        await query.message.reply_text(
            "Сначала создай свою анкету через меню."
        )
        return

    target_profile = get_profile(target_id)
    if not target_profile:
        await query.message.reply_text("Эта анкета больше недоступна.")
        return

    with connect() as db:
        if action == "like":
            db.execute(
                "INSERT OR IGNORE INTO likes (user_id, target_id) VALUES (?, ?)",
                (user_id, target_id)
            )

            mutual = db.execute(
                "SELECT 1 FROM likes WHERE user_id = ? AND target_id = ?",
                (target_id, user_id)
            ).fetchone()

            if mutual:
                await query.message.reply_text(
                    "💕 У вас взаимная симпатия!\n"
                    "Вы понравились друг другу!"
                )
                try:
                    await context.bot.send_message(
                        chat_id=target_id,
                        text=(
                            "💕 У тебя новая взаимная симпатия в DUO!\n"
                            "Вы понравились друг другу."
                        )
                    )
                except Exception:
                    pass
            else:
                try:
                    await context.bot.send_message(
                        chat_id=target_id,
                        text="❤️ Кто-то поставил тебе лайк в DUO!"
                    )
                except Exception:
                    pass

        elif action == "skip":
            db.execute(
                "INSERT OR IGNORE INTO skips (user_id, target_id) VALUES (?, ?)",
                (user_id, target_id)
            )

    context.user_data["candidate_index"] = (
        context.user_data.get("candidate_index", 0) + 1
    )

    await show_candidate(update, context, edit=True)


async def show_likes(update, context):
    user_id = update.effective_user.id

    with connect() as db:
        rows = db.execute("""
            SELECT p.*
            FROM likes l
            JOIN profiles p ON p.user_id = l.user_id
            WHERE l.target_id = ?
            ORDER BY l.created_at DESC
        """, (user_id,)).fetchall()

    if not rows:
        await update.message.reply_text(
            "💌 Пока симпатий нет. Всё впереди!"
        )
        return

    await update.message.reply_text(
        f"💌 Тебе поставили лайк: {len(rows)}"
    )

    for row in rows:
        person = dict(row)
        text = (
            f"👤 {html.escape(person['name'])}, "
            f"{person['age']}\n"
            f"📍 {html.escape(person['city'])}"
        )

        mutual = False
        with connect() as db:
            mutual = db.execute(
                "SELECT 1 FROM likes WHERE user_id = ? AND target_id = ?",
                (user_id, person["user_id"])
            ).fetchone() is not None

        if mutual:
            text += "\n💕 Взаимная симпатия"

        if person["photo"]:
            await update.message.reply_photo(
                photo=person["photo"],
                caption=text
            )
        else:
            await update.message.reply_text(text)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()

    await update.message.reply_text(
        "❤️ Добро пожаловать в DUO!\n\n"
        "Знакомься, общайся и находи близких по духу людей!\n"
        "Сервис предназначен для пользователей от 18 лет.",
        reply_markup=ReplyKeyboardMarkup(
            MENU, resize_keyboard=True
        )
    )

    if not get_profile(update.effective_user.id):
        await begin_registration(update, context)


async def begin_registration(update, context):
    context.user_data.clear()
    context.user_data["step"] = "consent"

    await update.effective_message.reply_text(
        "❤️ Давай создадим твою анкету!\n\n"
        "Продолжая, ты подтверждаешь, что тебе уже исполнилось 18 лет.\n"
        "Информация из анкеты будет видна другим участникам DUO.",
        reply_markup=ReplyKeyboardMarkup(
            [["✅ Согласен, продолжить"], ["❌ Отмена"]],
            resize_keyboard=True
        )
    )


async def profile_command(update, context):
    profile = get_profile(update.effective_user.id)

    if not profile:
        await update.message.reply_text(
            "У тебя пока нет анкеты. Создай её через меню."
        )
        return

    text = (
        f"👤 <b>{html.escape(profile['name'])}</b>, "
        f"{profile['age']}\n"
        f"Пол: {html.escape(profile['gender'])}\n"
        f"📍 {html.escape(profile['city'])}\n"
        f"Ищет: {html.escape(profile['seeking'])}\n"
        f"❤️ {html.escape(profile['purpose'])}\n\n"
        f"📝 {html.escape(profile['about'])}"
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
    save_profile(update.effective_user.id, context.user_data)
    context.user_data.clear()

    await update.message.reply_text(
        "🎉 Твоя анкета DUO создана!",
        reply_markup=ReplyKeyboardMarkup(
            MENU, resize_keyboard=True
        )
    )


async def handle_photo(update, context):
    if context.user_data.get("step") != "photo":
        return

    context.user_data["photo"] = update.message.photo[-1].file_id
    context.user_data["step"] = "about"

    await update.message.reply_text(
        "📝 Расскажи немного о себе. Максимум 500 символов."
    )


async def handle_text(update, context):
    text = update.message.text.strip()
    step = context.user_data.get("step")

    if text in ["❌ Отмена", "/cancel"]:
        context.user_data.clear()
        await update.message.reply_text(
            "Регистрация отменена.",
            reply_markup=ReplyKeyboardMarkup(
                MENU, resize_keyboard=True
            )
        )
        return

    if step == "consent":
        if text != "✅ Согласен, продолжить":
            return
        context.user_data["step"] = "name"
        await update.message.reply_text("Как тебя зовут?")
        return

    if step == "name":
        if len(text) < 2 or len(text) > 40:
            await update.message.reply_text("Имя должно быть от 2 до 40 символов.")
            return
        context.user_data["name"] = text
        context.user_data["step"] = "age"
        await update.message.reply_text("Сколько тебе лет? (18+)")
        return

    if step == "age":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await update.message.reply_text("Регистрация доступна только с 18 лет.")
            return
        context.user_data["age"] = int(text)
        context.user_data["step"] = "gender"
        await update.message.reply_text(
            "Укажи свой пол:",
            reply_markup=ReplyKeyboardMarkup(
                [["Мужской", "Женский"], ["❌ Отмена"]],
                resize_keyboard=True
            )
        )
        return

    if step == "gender":
        if text not in ["Мужской", "Женский"]:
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
            reply_markup=ReplyKeyboardMarkup(
                [["Мужчину", "Женщину"], ["Не имеет значения"], ["❌ Отмена"]],
                resize_keyboard=True
            )
        )
        return

    if step == "seeking":
        if text not in ["Мужчину", "Женщину", "Не имеет значения"]:
            return
        context.user_data["seeking"] = text
        context.user_data["step"] = "purpose"
        await update.message.reply_text(
            "Цель знакомства?",
            reply_markup=ReplyKeyboardMarkup(
                [
                    ["❤️ Серьёзные отношения"],
                    ["😊 Общение и дружба"],
                    ["💬 Лёгкое общение"],
                    ["🤝 Пока не определился(ась)"],
                    ["❌ Отмена"]
                ],
                resize_keyboard=True
            )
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
            return
        context.user_data["purpose"] = text
        context.user_data["step"] = "photo"
        await update.message.reply_text(
            "📸 Отправь фотографию или нажми «Пропустить».",
            reply_markup=ReplyKeyboardMarkup(
                [["Пропустить"], ["❌ Отмена"]],
                resize_keyboard=True
            )
        )
        return

    if step == "photo":
        if text != "Пропустить":
            await update.message.reply_text(
                "Отправь фото или нажми «Пропустить»."
            )
            return
        context.user_data["photo"] = None
        context.user_data["step"] = "about"
        await update.message.reply_text("📝 Напиши немного о себе.")
        return

    if step == "about":
        if len(text) > 500:
            await update.message.reply_text("Максимум 500 символов.")
            return
        context.user_data["about"] = text
        await finish_profile(update, context)
        return

    if text == "❤️ Создать анкету":
        await begin_registration(update, context)
    elif text == "👤 Мой профиль":
        await profile_command(update, context)
    elif text == "🔎 Смотреть анкеты":
        context.user_data["candidate_index"] = 0
        await show_candidate(update, context)
    elif text == "💌 Мои симпатии":
        await show_likes(update, context)
    elif text == "ℹ️ Помощь":
        await update.message.reply_text(
            "DUO — знакомства, дружба и общение ❤️\n"
            "Сервис предназначен для пользователей от 18 лет."
        )


async def help_command(update, context):
    await update.message.reply_text(
        "DUO — знакомства, дружба и общение ❤️"
    )


async def cancel_command(update, context):
    context.user_data.clear()
    await update.message.reply_text(
        "Действие отменено.",
        reply_markup=ReplyKeyboardMarkup(
            MENU, resize_keyboard=True
        )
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
    app.add_handler(CommandHandler("cancel", cancel_command))
    app.add_handler(CallbackQueryHandler(handle_vote))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        handle_text
    ))

    app.run_polling()


if __name__ == "__main__":
    main()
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
    
