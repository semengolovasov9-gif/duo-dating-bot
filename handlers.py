
import html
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

import database as db

logger = logging.getLogger(__name__)

# Состояния регистрации
NAME, AGE, CITY, GENDER, SEEKING, PURPOSE, PHOTO, ABOUT = range(8)

# Состояния редактирования
EDIT_VALUE = "edit_value"


# ---------------- КЛАВИАТУРЫ ----------------

def main_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["❤️ Смотреть анкеты", "👤 Моя анкета"],
            ["💌 Мои симпатии", "💕 Взаимные симпатии"],
            ["ℹ️ Помощь"],
        ],
        resize_keyboard=True,
    )


def cancel_keyboard():
    return ReplyKeyboardMarkup(
        [["❌ Отмена"]],
        resize_keyboard=True,
    )


def gender_keyboard():
    return ReplyKeyboardMarkup(
        [["М", "Ж"], ["❌ Отмена"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def seeking_keyboard():
    return ReplyKeyboardMarkup(
        [["М", "Ж", "Все"], ["❌ Отмена"]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def purpose_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["❤️ Серьёзные отношения"],
            ["😊 Общение", "🤝 Дружба"],
            ["💬 Пока не определился"],
            ["❌ Отмена"],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def photo_keyboard():
    return ReplyKeyboardMarkup(
        [["⏭ Пропустить"], ["❌ Отмена"]],
        resize_keyboard=True,
    )


def edit_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["✏️ Имя", "🎂 Возраст"],
            ["👤 Пол", "📍 Город"],
            ["💕 Кого ищу", "❤️ Цель знакомства"],
            ["📸 Фото", "📝 О себе"],
            ["🔙 Главное меню"],
        ],
        resize_keyboard=True,
    )


def age_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["18–25", "26–35"],
            ["36–45", "46–60"],
            ["61–100", "✏️ Свой диапазон"],
            ["🔙 Главное меню"],
        ],
        resize_keyboard=True,
    )


# ---------------- ОБЩИЕ ФУНКЦИИ ----------------

def clean(value):
    return html.escape(str(value or ""))


def gender_name(value):
    return {
        "М": "Мужчина",
        "Ж": "Женщина",
    }.get(value, "Не указан")


def seeking_name(value):
    return {
        "М": "Мужчин",
        "Ж": "Женщин",
        "Все": "Всех",
    }.get(value, "Не указано")


def profile_text(profile):
    return (
        f"👤 <b>{clean(profile['name'])}, "
        f"{profile['age']}</b>\n"
        f"📍 {clean(profile['city'])}\n"
        f"Пол: {gender_name(profile['gender'])}\n"
        f"💕 Ищет: {seeking_name(profile['seeking'])}\n"
        f"❤️ Цель: {clean(profile['purpose'])}\n\n"
        f"📝 <b>О себе:</b>\n"
        f"{clean(profile['about']) or 'Пока ничего не рассказал(а).'}"
    )


async def remember_user(update):
    user = update.effective_user
    if user:
        db.save_username(user.id, user.username or "")


async def send_profile(message, profile, keyboard=None):
    text = profile_text(profile)

    if profile.get("photo"):
        await message.reply_photo(
            photo=profile["photo"],
            caption=f"👤 {clean(profile['name'])}, {profile['age']}",
        )
        await message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboard,
        )
    else:
        await message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboard,
        )


async def show_own_profile(update, profile):
    message = update.effective_message
    await send_profile(message, profile)
    await message.reply_text(
        "Что хочешь изменить?",
        reply_markup=edit_keyboard(),
    )


async def cancel(update, context):
    context.user_data.clear()
    await update.message.reply_text(
        "Действие отменено. ❤️",
        reply_markup=main_keyboard(),
    )


def is_compatible(user_profile, candidate):
    if user_profile["seeking"] != "Все":
        if candidate["gender"] != user_profile["seeking"]:
            return False

    if candidate["seeking"] != "Все":
        if user_profile["gender"] != candidate["seeking"]:
            return False

    return True


# ---------------- РЕГИСТРАЦИЯ ----------------

async def start_registration(update, context):
    context.user_data.clear()
    context.user_data["registration"] = NAME

    await update.effective_message.reply_text(
        "❤️ <b>Создадим твою анкету DUO!</b>\n\n"
        "Как тебя зовут?",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await remember_user(update)
    profile = db.get_profile(update.effective_user.id)

    if not profile:
        await update.message.reply_text(
            "❤️ Добро пожаловать в DUO!\n\n"
            "Здесь начинаются новые знакомства, приятное "
            "общение и, возможно, большая любовь.\n\n"
            "💕 Найди человека по душе.\n"
            "😊 Общайся и знакомься.\n"
            "🤝 Находи друзей.\n"
            "❤️ Создавай взаимные симпатии.\n\n"
            "Готов начать?",
            reply_markup=ReplyKeyboardMarkup(
                [["❤️ Начать знакомства"]],
                resize_keyboard=True,
            ),
        )
    else:
        await update.message.reply_text(
            "❤️ С возвращением в DUO!\n"
            "Твои новые знакомства начинаются здесь.",
            reply_markup=main_keyboard(),
        )


async def registration_text(update, context):
    state = context.user_data.get("registration")
    value = update.message.text.strip()

    if value == "❌ Отмена":
        await cancel(update, context)
        return

    if state == NAME:
        if len(value) < 2 or len(value) > 40:
            await update.message.reply_text(
                "Имя должно содержать от 2 до 40 символов."
            )
            return

        context.user_data["name"] = value
        context.user_data["registration"] = AGE
        await update.message.reply_text(
            "🎂 Сколько тебе лет? Введи число.",
            reply_markup=cancel_keyboard(),
        )

    elif state == AGE:
        if not value.isdigit() or not 18 <= int(value) <= 100:
            await update.message.reply_text(
                "Укажи возраст от 18 до 100 лет."
            )
            return

        context.user_data["age"] = int(value)
        context.user_data["registration"] = CITY
        await update.message.reply_text(
            "📍 В каком городе ты живёшь?"
        )

    elif state == CITY:
        if len(value) < 2 or len(value) > 60:
            await update.message.reply_text(
                "Напиши название города."
            )
            return

        context.user_data["city"] = value
        context.user_data["registration"] = GENDER
        await update.message.reply_text(
            "👤 Укажи свой пол:",
            reply_markup=gender_keyboard(),
        )

    elif state == GENDER:
        if value not in ("М", "Ж"):
            await update.message.reply_text(
                "Выбери М или Ж кнопкой ниже.",
                reply_markup=gender_keyboard(),
            )
            return

        context.user_data["gender"] = value
        context.user_data["registration"] = SEEKING
        await update.message.reply_text(
            "💕 Кого ты хочешь найти?",
            reply_markup=seeking_keyboard(),
        )

    elif state == SEEKING:
        if value not in ("М", "Ж", "Все"):
            await update.message.reply_text(
                "Выбери один из вариантов.",
                reply_markup=seeking_keyboard(),
            )
            return

        context.user_data["seeking"] = value
        context.user_data["registration"] = PURPOSE
        await update.message.reply_text(
            "❤️ Какая цель знакомства?",
            reply_markup=purpose_keyboard(),
        )

    elif state == PURPOSE:
        allowed = [
            "❤️ Серьёзные отношения",
            "😊 Общение",
            "🤝 Дружба",
            "💬 Пока не определился",
        ]

        if value not in allowed:
            await update.message.reply_text(
                "Выбери цель кнопкой ниже.",
                reply_markup=purpose_keyboard(),
            )
            return

        context.user_data["purpose"] = value
        context.user_data["registration"] = PHOTO
        await update.message.reply_text(
            "📸 Отправь свою фотографию или пропусти этот шаг.",
            reply_markup=photo_keyboard(),
        )

    elif state == PHOTO:
        if value != "⏭ Пропустить":
            await update.message.reply_text(
                "Отправь фотографию или нажми «Пропустить»."
            )
            return

        context.user_data["photo"] = ""
        context.user_data["registration"] = ABOUT
        await update.message.reply_text(
            "📝 Расскажи немного о себе. "
            "Можно написать до 500 символов."
        )

    elif state == ABOUT:
        if len(value) > 500:
            await update.message.reply_text(
                "Описание слишком длинное. Максимум 500 символов."
            )
            return

        context.user_data["about"] = value
        await finish_registration(update, context)


async def registration_photo(update, context):
    if context.user_data.get("registration") == PHOTO:
        photo = update.message.photo[-1].file_id
        context.user_data["photo"] = photo
        context.user_data["registration"] = ABOUT

        await update.message.reply_text(
            "✅ Фото добавлено!\n\n"
            "📝 Теперь расскажи немного о себе. "
            "Можно написать до 500 символов.",
            reply_markup=cancel_keyboard(),
        )
        return True

    return False


async def finish_registration(update, context):
    user_id = update.effective_user.id

    db.save_profile(
        user_id=user_id,
        name=context.user_data["name"],
        age=context.user_data["age"],
        gender=context.user_data["gender"],
        city=context.user_data["city"],
        seeking=context.user_data["seeking"],
        purpose=context.user_data["purpose"],
        photo=context.user_data.get("photo", ""),
        about=context.user_data.get("about", ""),
    )

    profile = db.get_profile(user_id)
    context.user_data.clear()

    await update.message.reply_text(
        "🎉 <b>Твоя анкета готова!</b>\n\n"
        "Добро пожаловать в DUO ❤️",
        parse_mode="HTML",
        reply_markup=main_keyboard(),
    )

    await send_profile(update.message, profile)


# ---------------- МОЯ АНКЕТА И РЕДАКТИРОВАНИЕ ----------------

async def profile_command(update, context):
    await remember_user(update)
    profile = db.get_profile(update.effective_user.id)

    if not profile:
        await start_registration(update, context)
        return

    await show_own_profile(update, profile)


async def ask_edit(update, context, field, prompt):
    context.user_data["edit_field"] = field
    context.user_data["state"] = EDIT_VALUE

    keyboard = cancel_keyboard()

    if field == "gender":
        keyboard = gender_keyboard()
    elif field == "seeking":
        keyboard = seeking_keyboard()
    elif field == "purpose":
        keyboard = purpose_keyboard()
    elif field == "photo":
        keyboard = ReplyKeyboardMarkup(
            [["🗑 Удалить фото"], ["❌ Отмена"]],
            resize_keyboard=True,
        )

    await update.message.reply_text(
        prompt,
        reply_markup=keyboard,
    )


async def edit_text(update, context):
    field = context.user_data.get("edit_field")
    value = update.message.text.strip()

    if value == "❌ Отмена":
        context.user_data.pop("edit_field", None)
        context.user_data.pop("state", None)
        await update.message.reply_text(
            "Изменение отменено.",
            reply_markup=edit_keyboard(),
        )
        return

    if field == "age":
        if not value.isdigit() or not 18 <= int(value) <= 100:
            await update.message.reply_text(
                "Возраст должен быть от 18 до 100."
            )
            return
        value = int(value)

    elif field == "gender":
        if value not in ("М", "Ж"):
            await update.message.reply_text("Выбери М или Ж.")
            return

    elif field == "seeking":
        if value not in ("М", "Ж", "Все"):
            await update.message.reply_text("Выбери М, Ж или Все.")
            return

    elif field == "purpose":
        allowed = [
            "❤️ Серьёзные отношения",
            "😊 Общение",
            "🤝 Дружба",
            "💬 Пока не определился",
        ]
        if value not in allowed:
            await update.message.reply_text("Выбери цель кнопкой.")
            return

    elif field == "photo":
        if value != "🗑 Удалить фото":
            await update.message.reply_text(
                "Отправь фотографию или нажми «Удалить фото»."
            )
            return
        value = ""

    elif field == "name":
        if not 2 <= len(value) <= 40:
            await update.message.reply_text(
                "Имя должно содержать от 2 до 40 символов."
            )
            return

    elif field == "city":
        if not 2 <= len(value) <= 60:
            await update.message.reply_text("Проверь название города.")
            return

    elif field == "about":
        if len(value) > 500:
            await update.message.reply_text(
                "Максимум 500 символов."
            )
            return

    db.update_profile_field(update.effective_user.id, field, value)
    context.user_data.pop("edit_field", None)
    context.user_data.pop("state", None)

    await update.message.reply_text(
        "✅ Анкета обновлена!",
        reply_markup=edit_keyboard(),
    )


async def edit_photo(update, context):
    if (
        context.user_data.get("state") == EDIT_VALUE
        and context.user_data.get("edit_field") == "photo"
    ):
        photo = update.message.photo[-1].file_id
        db.update_profile_field(
            update.effective_user.id,
            "photo",
            photo,
        )
        context.user_data.pop("edit_field", None)
        context.user_data.pop("state", None)

        await update.message.reply_text(
            "✅ Фотография обновлена!",
            reply_markup=edit_keyboard(),
        )
        return True

    return False


# ---------------- ПОИСК АНКЕТ ----------------

async def search_command(update, context):
    await remember_user(update)
    profile = db.get_profile(update.effective_user.id)

    if not profile:
        await start_registration(update, context)
        return

    context.user_data["searching"] = True

    await update.message.reply_text(
        "🎂 Выбери возраст людей, анкеты которых хочешь смотреть:",
        reply_markup=age_keyboard(),
    )


async def show_candidate(message, user_id, context):
    profile = db.get_profile(user_id)

    if not profile:
        await message.reply_text(
            "Сначала создай анкету.",
            reply_markup=main_keyboard(),
        )
        return

    min_age = context.user_data.get("min_age", 18)
    max_age = context.user_data.get("max_age", 100)

    candidates = db.get_candidates(user_id, min_age, max_age)

    candidate = None

    for item in candidates:
        if is_compatible(profile, item):
            candidate = item
            break

    if not candidate:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔄 Посмотреть снова",
                    callback_data="search:again",
                )
            ],
            [
                InlineKeyboardButton(
                    "🎂 Изменить возраст",
                    callback_data="search:range",
                )
            ],
        ])

        await message.reply_text(
            "💕 Пока анкеты закончились!\n\n"
            "Ты просмотрел все подходящие анкеты. "
            "Попробуй посмотреть пропущенные анкеты снова "
            "или измени возрастной диапазон.",
            reply_markup=keyboard,
        )
        return

    context.user_data["current_candidate"] = candidate["user_id"]

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "❤️ Нравится",
                callback_data=f"vote:like:{candidate['user_id']}",
            ),
            InlineKeyboardButton(
                "➡️ Далее",
                callback_data=f"vote:skip:{candidate['user_id']}",
            ),
        ]
    ])

    await send_profile(message, candidate, keyboard)


async def choose_age(update, context):
    value = update.message.text.strip()

    ranges = {
        "18–25": (18, 25),
        "26–35": (26, 35),
        "36–45": (36, 45),
        "46–60": (46, 60),
        "61–100": (61, 100),
    }

    if value in ranges:
        context.user_data["min_age"], context.user_data["max_age"] = ranges[value]
        context.user_data.pop("searching", None)
        db.reset_skips(update.effective_user.id)

        await update.message.reply_text(
            f"🔎 Ищем анкеты в возрасте {ranges[value][0]}–"
            f"{ranges[value][1]} лет.",
            reply_markup=main_keyboard(),
        )
        await show_candidate(
            update.message,
            update.effective_user.id,
            context,
        )

    elif value == "✏️ Свой диапазон":
        context.user_data["custom_age"] = "min"
        await update.message.reply_text(
            "Введи минимальный возраст от 18 до 100.",
            reply_markup=cancel_keyboard(),
        )

    else:
        await update.message.reply_text(
            "Выбери диапазон кнопкой."
        )


async def custom_age_text(update, context):
    value = update.message.text.strip()
    if not value.isdigit():
        await update.message.reply_text("Введи возраст числом.")
        return

    age = int(value)
    if not 18 <= age <= 100:
        await update.message.reply_text("Возраст должен быть от 18 до 100.")
        return

    if context.user_data.get("custom_age") == "min":
        context.user_data["custom_min"] = age
        context.user_data["custom_age"] = "max"
        await update.message.reply_text(
            "Теперь введи максимальный возраст."
        )
        return

    minimum = context.user_data.get("custom_min", 18)
    if age < minimum:
        await update.message.reply_text(
            "Максимальный возраст не может быть меньше минимального."
        )
        return

    context.user_data["min_age"] = minimum
    context.user_data["max_age"] = age
    context.user_data.pop("custom_age", None)
    context.user_data.pop("searching", None)
    db.reset_skips(update.effective_user.id)

    await update.message.reply_text(
        f"🔎 Ищем анкеты от {minimum} до {age} лет.",
        reply_markup=main_keyboard(),
    )
    await show_candidate(
        update.message,
        update.effective_user.id,
        context,
    )


      
# ---------------- СИМПАТИИ ----------------

async def likes_command(update, context):
    await remember_user(update)
    profiles = db.get_likes(update.effective_user.id)

    if not profiles:
        await update.message.reply_text(
            "💌 Пока никто не поставил тебе лайк.\n"
            "Не переживай — новые знакомства впереди!",
            reply_markup=main_keyboard(),
        )
        return

    await update.message.reply_text(
        f"💌 Тебе поставили лайк: {len(profiles)}"
    )

    for profile in profiles:
        await send_profile(update.message, profile)


async def matches_command(update, context):
    await remember_user(update)
    profiles = db.get_matches(update.effective_user.id)

    if not profiles:
        await update.message.reply_text(
            "💕 Пока взаимных симпатий нет.\n"
            "Продолжай знакомиться!",
            reply_markup=main_keyboard(),
        )
        return

    await update.message.reply_text(
        f"💕 У тебя взаимных симпатий: {len(profiles)}"
    )

    for profile in profiles:
        await send_profile(update.message, profile)

        username = db.get_username(profile["user_id"])

        if username:
            url = f"https://t.me/{username}"
            label = "💬 Написать в Telegram"
        else:
            url = f"tg://user?id={profile['user_id']}"
            label = "👤 Открыть профиль в Telegram"

        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton(label, url=url)
        ]])

        await update.message.reply_text(
            "💕 Вы понравились друг другу!",
            reply_markup=keyboard,
        )


# ---------------- ПОМОЩЬ ----------------

async def help_command(update, context):
    await update.message.reply_text(
        "ℹ️ <b>DUO — знакомства без границ!</b>\n\n"
        "❤️ Создавай свою анкету.\n"
        "🔎 Смотри анкеты других пользователей.\n"
        "💕 Ставь лайки и находи взаимную симпатию.\n"
        "💬 Общайся с теми, кому понравился.\n\n"
        "🔞 DUO предназначен только для пользователей "
        "от 18 лет.\n\n"
        "Не отправляй незнакомым людям деньги и "
        "личные данные.",
        parse_mode="HTML",
        reply_markup=main_keyboard(),
    )


# ---------------- ОБРАБОТКА КНОПОК ----------------

async def callback_handler(update, context):
    query = update.callback_query
    await query.answer()
    await remember_user(update)

    data = query.data
    user_id = query.from_user.id

    if data == "search:range":
        await query.message.reply_text(
            "🎂 Выбери возрастной диапазон:",
            reply_markup=age_keyboard(),
        )
        return

    if data == "search:again":
        db.reset_skips(user_id)
        await query.message.reply_text(
            "🔄 Показываем пропущенные анкеты снова!"
        )
        await show_candidate(query.message, user_id, context)
        return

    if data.startswith("vote:"):
        parts = data.split(":")
        if len(parts) != 3 or not parts[2].isdigit():
            return

        action = parts[1]
        target_id = int(parts[2])

        if target_id == user_id:
            return

        target = db.get_profile(target_id)
        if not target:
            await query.message.reply_text(
                "Эта анкета больше недоступна."
            )
            return

        if action == "like":
            db.add_like(user_id, target_id)

            if db.is_mutual_like(user_id, target_id):
                own_profile = db.get_profile(user_id)

                await query.message.reply_text(
                    "💕 <b>У вас взаимная симпатия!</b>\n\n"
                    "Вы понравились друг другу. "
                    "Самое время начать общение! ❤️",
                    parse_mode="HTML",
                )

                # Уведомляем второго участника
                try:
                    await context.bot.send_message(
                        chat_id=target_id,
                        text=(
                            "💕 <b>У вас взаимная симпатия!</b>\n\n"
                            f"Вы понравились друг другу с "
                            f"{clean(own_profile['name'])}! ❤️"
                        ),
                        parse_mode="HTML",
                    )

                    username = db.get_username(user_id)
                    if username:
                        url = f"https://t.me/{username}"
                        label = "💬 Написать в Telegram"
                    else:
                        url = f"tg://user?id={user_id}"
                        label = "👤 Открыть профиль в Telegram"

                    await context.bot.send_message(
                        chat_id=target_id,
                        text="Вот анкета человека:",
                    )
                    await send_profile(
                        _BotMessageProxy(context.bot, target_id),
                        own_profile,
                    )
                    await context.bot.send_message(
                        chat_id=target_id,
                        text="Можешь начать общение:",
                        reply_markup=InlineKeyboardMarkup([[
                            InlineKeyboardButton(label, url=url)
                        ]]),
                    )

                except Exception:
                    logger.exception(
                        "Не удалось уведомить пользователя %s",
                        target_id,
                    )

                username = db.get_username(target_id)
                if username:
                    url = f"https://t.me/{username}"
                    label = "💬 Написать в Telegram"
                else:
                    url = f"tg://user?id={target_id}"
                    label = "👤 Открыть профиль в Telegram"

                await query.message.reply_text(
                    "Анкета человека, которому ты понравился:",
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton(label, url=url)
                    ]]),
                )
                await send_profile(query.message, target)

            else:
                await query.message.reply_text(
                    "❤️ Лайк отправлен! Если симпатия взаимная, "
                    "мы сообщим тебе."
                )

        elif action == "skip":
            db.add_skip(user_id, target_id)
            await query.message.reply_text("➡️ Анкета пропущена.")

        await show_candidate(query.message, user_id, context)
        return


# ---------------- ОСНОВНАЯ ОБРАБОТКА ТЕКСТА ----------------

async def handle_text(update, context):
    await remember_user(update)

    value = update.message.text.strip()
    user_id = update.effective_user.id

    if value == "❌ Отмена":
        await cancel(update, context)
        return

    if context.user_data.get("registration") is not None:
        await registration_text(update, context)
        return

    if context.user_data.get("state") == EDIT_VALUE:
        await edit_text(update, context)
        return

    if context.user_data.get("custom_age"):
        await custom_age_text(update, context)
        return

    if context.user_data.get("searching"):
        await choose_age(update, context)
        return

    if value == "❤️ Начать знакомства":
        await start_registration(update, context)
        return

    if value == "❤️ Смотреть анкеты":
        await search_command(update, context)
        return

    if value == "👤 Моя анкета":
        await profile_command(update, context)
        return

    if value == "💌 Мои симпатии":
        await likes_command(update, context)
        return

    if value == "💕 Взаимные симпатии":
        await matches_command(update, context)
        return

    if value == "ℹ️ Помощь":
        await help_command(update, context)
        return

    if value == "🔙 Главное меню":
        context.user_data.clear()
        await update.message.reply_text(
            "🏠 Главное меню DUO ❤️",
            reply_markup=main_keyboard(),
        )
        return

    edit_fields = {
        "✏️ Имя": ("name", "Введи новое имя:"),
        "🎂 Возраст": ("age", "Введи новый возраст от 18 до 100:"),
        "👤 Пол": ("gender", "Выбери пол:"),
        "📍 Город": ("city", "Введи новый город:"),
        "💕 Кого ищу": ("seeking", "Кого ты хочешь найти?"),
        "❤️ Цель знакомства": ("purpose", "Выбери цель знакомства:"),
        "📸 Фото": ("photo", "Отправь новое фото или удали старое:"),
        "📝 О себе": ("about", "Напиши новое описание о себе:"),
    }

    if value in edit_fields:
        profile = db.get_profile(user_id)
        if not profile:
            await start_registration(update, context)
            return

        field, prompt = edit_fields[value]
        await ask_edit(update, context, field, prompt)
        return

    await update.message.reply_text(
        "Выбери действие в меню DUO ❤️",
        reply_markup=main_keyboard(),
    )


# ---------------- ОБРАБОТКА ФОТО ----------------

async def handle_photo(update, context):
    await remember_user(update)

    if await registration_photo(update, context):
        return

    if await edit_photo(update, context):
        return

    await update.message.reply_text(
        "Чтобы изменить фотографию, открой «Моя анкета» "
        "и выбери «📸 Фото»."
    )


# ---------------- ПОДКЛЮЧЕНИЕ ОБРАБОТЧИКОВ ----------------


def register_handlers(app: Application):
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CommandHandler("likes", likes_command))
    app.add_handler(CommandHandler("matches", matches_command))
    app.add_handler(CommandHandler("help", help_command))

    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_text,
        )
    )


class _BotMessageProxy:
    def __init__(self, bot, chat_id):
        self.bot = bot
        self.chat_id = chat_id

    async def reply_text(self, text, **kwargs):
        return await self.bot.send_message(
            chat_id=self.chat_id,
            text=text,
            **kwargs,
        )

    async def reply_photo(self, photo, **kwargs):
        return await self.bot.send_photo(
            chat_id=self.chat_id,
            photo=photo,
            **kwargs,
        )
        
