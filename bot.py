
import os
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

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
log = logging.getLogger(__name__)

TOKEN = os.getenv("BOT_TOKEN")
DB = "duo.db"

MENU = ReplyKeyboardMarkup(
    [
        ["👤 Моя анкета", "🔎 Смотреть анкеты"],
        ["❤️ Мои симпатии", "💕 Взаимные симпатии"],
        ["ℹ️ Помощь"],
    ],
    resize_keyboard=True,
)


def connect():
    return sqlite3.connect(DB)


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
                liker_id INTEGER,
                liked_id INTEGER,
                UNIQUE(liker_id, liked_id)
            )
        """)


def get_profile(user_id):
    with connect() as db:
        return db.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()


def save_profile(user_id, data):
    with connect() as db:
        db.execute("""
            INSERT OR REPLACE INTO profiles
            (user_id, name, age, gender, city, seeking, purpose, photo, about)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, *data))


def main_menu_text():
    return "Выбери действие в меню 👇"


async def show_menu(update):
    await update.message.reply_text(main_menu_text(), reply_markup=MENU)


async def start_registration(update, context):
    context.user_data["registration"] = {}
    context.user_data["step"] = "consent"
    keyboard = ReplyKeyboardMarkup(
        [["Мне есть 18 лет — продолжить"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await update.message.reply_text(
        "❤️ Добро пожаловать в DUO!\n\n"
        "Перед регистрацией подтверди, что тебе уже исполнилось 18 лет.",
        reply_markup=keyboard,
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if get_profile(user_id):
        await update.message.reply_text(
            "❤️ С возвращением в DUO!",
            reply_markup=MENU,
        )
    else:
        await start_registration(update, context)


async def profile_command(update, context):
    profile = get_profile(update.effective_user.id)
    if not profile:
        await start_registration(update, context)
        return
    await send_profile(update, profile)


async def send_profile(update, profile):
    _, name, age, gender, city, seeking, purpose, photo, about = profile
    caption = (
        f"👤 {name}, {age}\n"
        f"Пол: {gender}\n"
        f"Город: {city}\n"
        f"Кого ищет: {seeking}\n"
        f"Цель: {purpose}\n\n"
        f"О себе: {about or 'Пока не указано'}"
    )
    if photo:
        await update.message.reply_photo(
            photo=photo,
            caption=caption,
            reply_markup=MENU,
        )
    else:
        await update.message.reply_text(caption, reply_markup=MENU)


async def registration_message(update, context):
    step = context.user_data.get("step")
    if not step:
        return False

    text = (update.message.text or "").strip()
    data = context.user_data.setdefault("registration", {})

    if step == "consent":
        if text != "Мне есть 18 лет — продолжить":
            await update.message.reply_text(
                "Регистрация доступна только с 18 лет."
            )
            return True
        context.user_data["step"] = "name"
        await update.message.reply_text("Как тебя зовут?")
        return True

    if step == "name":
        if len(text) < 2 or len(text) > 40:
            await update.message.reply_text("Введи имя от 2 до 40 символов.")
            return True
        data["name"] = text
        context.user_data["step"] = "age"
        await update.message.reply_text("Сколько тебе лет?")
        return True

    if step == "age":
        try:
            age = int(text)
        except ValueError:
            await update.message.reply_text("Введи возраст числом.")
            return True
        if age < 18 or age > 100:
            await update.message.reply_text(
                "В DUO регистрация доступна с 18 до 100 лет."
            )
            return True
        data["age"] = age
        context.user_data["step"] = "gender"
        await update.message.reply_text(
            "Укажи свой пол:\nМужчина или Женщина"
        )
        return True

    if step == "gender":
        value = text.lower()
        if value not in ("мужчина", "женщина"):
            await update.message.reply_text(
                "Напиши «Мужчина» или «Женщина»."
            )
            return True
        data["gender"] = "Мужчина" if value == "мужчина" else "Женщина"
        context.user_data["step"] = "city"
        await update.message.reply_text("В каком ты городе?")
        return True

    if step == "city":
        if len(text) < 2 or len(text) > 60:
            await update.message.reply_text("Укажи название города.")
            return True
        data["city"] = text
        context.user_data["step"] = "seeking"
        await update.message.reply_text(
            "Кого хочешь найти?\nМужчин, Женщин или Всех"
        )
        return True

    if step == "seeking":
        value = text.lower()
        choices = {
            "мужчин": "Мужчин",
            "женщин": "Женщин",
            "всех": "Всех",
        }
        if value not in choices:
            await update.message.reply_text(
                "Выбери: Мужчин, Женщин или Всех."
            )
            return True
        data["seeking"] = choices[value]
        context.user_data["step"] = "purpose"
        await update.message.reply_text(
            "Какая цель знакомства?\n"
            "Дружба, Общение или Серьёзные отношения"
        )
        return True

    if step == "purpose":
        choices = {
            "дружба": "Дружба",
            "общение": "Общение",
            "серьёзные отношения": "Серьёзные отношения",
        }
        value = text.lower()
        if value not in choices:
            await update.message.reply_text(
                "Выбери: Дружба, Общение или Серьёзные отношения."
            )
            return True
        data["purpose"] = choices[value]
        context.user_data["step"] = "photo"
        await update.message.reply_text(
            "Пришли свою фотографию 📸\n"
            "Или напиши «Пропустить»."
        )
        return True

    if step == "photo":
        if text.lower() not in ("пропустить", "пропуск"):
            await update.message.reply_text(
                "Пришли фотографию или напиши «Пропустить»."
            )
            return True
        data["photo"] = None
        context.user_data["step"] = "about"
        await update.message.reply_text("Расскажи немного о себе.")
        return True

    if step == "about":
        data["about"] = text[:500]
        await finish_registration(update, context)
        return True

    return False


async def registration_photo(update, context):
    if context.user_data.get("step") == "photo":
        photo = update.message.photo[-1].file_id
        context.user_data["registration"]["photo"] = photo
        context.user_data["step"] = "about"
        await update.message.reply_text("Отлично! Теперь расскажи немного о себе.")
        return True
    return False


async def finish_registration(update, context):
    data = context.user_data["registration"]
    values = [
        data["name"],
        data["age"],
        data["gender"],
        data["city"],
        data["seeking"],
        data["purpose"],
        data.get("photo"),
        data["about"],
    ]
    save_profile(update.effective_user.id, values)
    context.user_data.pop("step", None)
    context.user_data.pop("registration", None)
    await update.message.reply_text(
        "🎉 Твоя анкета создана!\n\nДобро пожаловать в DUO ❤️",
        reply_markup=MENU,
    )


def candidates_for(user_id):
    me = get_profile(user_id)
    if not me:
        return []
    seeking = me[6]
    with connect() as db:
        rows = db.execute("""
            SELECT * FROM profiles
            WHERE user_id != ?
            AND user_id NOT IN (
                SELECT liked_id FROM likes WHERE liker_id = ?
            )
        """, (user_id, user_id)).fetchall()

    result = []
    for row in rows:
        gender = row[3]
        if seeking == "Всех" or gender == seeking[:-1] + "а":
            result.append(row)
        elif seeking == "Мужчин" and gender == "Мужчина":
            result.append(row)
        elif seeking == "Женщин" and gender == "Женщина":
            result.append(row)
    return result


async def show_candidate(update, context, edit=False):
    user_id = update.effective_user.id
    candidates = candidates_for(user_id)
    index = context.user_data.get("candidate_index", 0)

    if index >= len(candidates):
        message = "Пока больше нет подходящих анкет. Загляни позже ❤️"
        if edit and update.callback_query:
            await update.callback_query.edit_message_text(message)
        else:
            await update.message.reply_text(message, reply_markup=MENU)
        return

    candidate = candidates[index]
    _, name, age, gender, city, seeking, purpose, photo, about = candidate
    caption = (
        f"❤️ {name}, {age}\n"
        f"📍 {city}\n"
        f"🎯 {purpose}\n\n"
        f"{about or 'О себе пока ничего не указано'}"
    )
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("❤️ Нравится", callback_data=f"like:{candidate[0]}"),
        InlineKeyboardButton("⏭ Дальше", callback_data=f"skip:{candidate[0]}"),
    ]])

    if edit and update.callback_query:
        try:
            await update.callback_query.edit_message_caption(
                caption=caption,
                reply_markup=keyboard,
            )
        except Exception:
            try:
                await update.callback_query.edit_message_text(
                    caption,
                    reply_markup=keyboard,
                )
            except Exception:
                if photo:
                    await update.callback_query.message.reply_photo(
                        photo=photo, caption=caption, reply_markup=keyboard
                    )
                else:
                    await update.callback_query.message.reply_text(
                        caption, reply_markup=keyboard
                    )
    else:
        if photo:
            await update.message.reply_photo(
                photo=photo, caption=caption, reply_markup=keyboard
            )
        else:
            await update.message.reply_text(caption, reply_markup=keyboard)


async def search_command(update, context):
    if not get_profile(update.effective_user.id):
        await start_registration(update, context)
        return
    context.user_data["candidate_index"] = 0
    await show_candidate(update, context)


async def vote_callback(update, context):
    query = update.callback_query
    await query.answer()
    action, target = query.data.split(":")
    target_id = int(target)
    user_id = query.from_user.id

    if action == "like":
        with connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO likes (liker_id, liked_id) VALUES (?, ?)",
                (user_id, target_id),
            )
            mutual = db.execute(
                "SELECT 1 FROM likes WHERE liker_id = ? AND liked_id = ?",
                (target_id, user_id),
            ).fetchone()

        if mutual:
            await query.message.reply_text(
                "💕 Это взаимная симпатия! Вы понравились друг другу."
            )
            try:
                await context.bot.send_message(
                    target_id,
                    "💕 У вас взаимная симпатия в DUO! Загляни в свои симпатии.",
                )
            except Exception:
                pass
        else:
            try:
                await context.bot.send_message(
                    target_id,
                    "❤️ Кому-то понравилась твоя анкета в DUO!",
                )
            except Exception:
                pass

    context.user_data["candidate_index"] = (
        context.user_data.get("candidate_index", 0) + 1
    )
    await show_candidate(update, context, edit=True)


async def likes_command(update, context):
    user_id = update.effective_user.id
    with connect() as db:
        rows = db.execute("""
            SELECT profiles.name, profiles.age, profiles.city, likes.liker_id
            FROM likes
            JOIN profiles ON profiles.user_id = likes.liker_id
            WHERE likes.liked_id = ?
        """, (user_id,)).fetchall()

    if not rows:
        await update.message.reply_text(
            "Пока никто не поставил тебе лайк ❤️",
            reply_markup=MENU,
        )
        return

    text = "❤️ Тебе поставили лайк:\n\n"
    for name, age, city, liker_id in rows:
        text += f"• {name}, {age} — {city}\n"
    await update.message.reply_text(text, reply_markup=MENU)


async def matches_command(update, context):
    user_id = update.effective_user.id
    with connect() as db:
        rows = db.execute("""
            SELECT profiles.name, profiles.age, profiles.city
            FROM likes AS a
            JOIN likes AS b
              ON a.liker_id = b.liked_id AND a.liked_id = b.liker_id
            JOIN profiles ON profiles.user_id = a.liked_id
            WHERE a.liker_id = ?
        """, (user_id,)).fetchall()

    if not rows:
        await update.message.reply_text(
            "Пока взаимных симпатий нет. Не сдавайся! ❤️",
            reply_markup=MENU,
        )
        return

    text = "💕 Ваши взаимные симпатии:\n\n"
    for name, age, city in rows:
        text += f"• {name}, {age} — {city}\n"
    await update.message.reply_text(text, reply_markup=MENU)


async def help_command(update, context):
    await update.message.reply_text(
        "ℹ️ DUO — знакомства для пользователей от 18 лет.\n\n"
        "Создай анкету, смотри анкеты других пользователей, "
        "ставь лайки и находи взаимные симпатии ❤️",
        reply_markup=MENU,
    )


async def handle_text(update, context):
    if await registration_message(update, context):
        return

    text = update.message.text
    if text == "👤 Моя анкета":
        await profile_command(update, context)
    elif text == "🔎 Смотреть анкеты":
        await search_command(update, context)
    elif text == "❤️ Мои симпатии":
        await likes_command(update, context)
    elif text == "💕 Взаимные симпатии":
        await matches_command(update, context)
    elif text == "ℹ️ Помощь":
        await help_command(update, context)
    else:
        await update.message.reply_text(
            "Выбери действие в меню 👇",
            reply_markup=MENU,
        )


async def handle_photo(update, context):
    if await registration_photo(update, context):
        return
    await update.message.reply_text(
        "Чтобы изменить анкету, воспользуйся командой /profile."
    )


def main():
    if not TOKEN:
        raise RuntimeError("Не задана переменная BOT_TOKEN")

    init_db()
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CommandHandler("likes", likes_command))
    app.add_handler(CommandHandler("matches", matches_command))
    app.add_handler(CommandHandler("help", help_command))

    app.add_handler(CallbackQueryHandler(vote_callback, pattern=r"^(like|skip):"))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    log.info("DUO bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
er_data.clear()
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
    
