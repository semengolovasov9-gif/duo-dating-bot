
import html
import logging
import os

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
import listing_flow
import giveaway
from payments import premium_command as vip_premium_command
from reports import (
    register_report_handlers,
    handle_report_details,
)

logger = logging.getLogger(__name__)

# Состояния регистрации
NAME, AGE, CITY, GENDER, SEEKING, PURPOSE, PHOTO, ABOUT = range(8)

# Состояния редактирования
EDIT_VALUE = "edit_value"


# ---------------- КЛАВИАТУРЫ ----------------

def main_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["👤 Моя анкета", "💘 Смотреть анкеты"],
            ["❤️ Мои симпатии", "💕 Взаимные симпатии"],
            ["💎 DUO PREMIUM — 10 ⭐"],
            ["🔗 VIP Lounge | Анкеты"],
            ["📝 Платная публикация анкеты"],
            (["🎁 Розыгрыш 5 000 ₽"] if giveaway.is_open() else []),
            ["🛟 Поддержка", "ℹ️ Помощь"],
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
            ["🗑 Удалить анкету"],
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


def clear_workflow_state(context, include_report=True):
    keys = [
        "registration", "name", "age", "city", "gender", "seeking",
        "purpose", "photo", "about", "state", "edit_field",
        "searching", "search_active", "custom_age", "custom_min", "min_age", "max_age",
        "current_candidate", "listing_form_state", "listing_draft",
        "support_active",
    ]
    if include_report:
        keys.extend(["report_target", "report_reason", "report_waiting_details"])
    for key in keys:
        context.user_data.pop(key, None)


async def cancel(update, context):
    clear_workflow_state(context)
    await update.effective_message.reply_text(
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
    clear_workflow_state(context)
    context.user_data["registration"] = NAME

    await update.effective_message.reply_text(
        "❤️ <b>Создадим твою анкету DUO!</b>\n\n"
        "Как тебя зовут?",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Hide the user's /start command from the chat when Telegram permits deletion.
    try:
        await update.effective_message.delete()
    except Exception:
        logger.debug("Could not delete /start message in chat %s", update.effective_chat.id)
    clear_workflow_state(context)
    await remember_user(update)
    profile = db.get_profile(update.effective_user.id)

    if not profile:
        await update.message.reply_text(
            "💜 <b>DUO</b> <i>— знакомства со смыслом</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "✨ Добро пожаловать в пространство новых чувств!\n\n"
            "💞 Находи людей, близких по духу\n"
            "🌙 Общайся, знакомься и встречайся\n"
            "💗 Создавай взаимные симпатии\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🔮 <b>Твоя история может начаться здесь.</b>\n"
            "🔞 Только для пользователей 18+",
            parse_mode="HTML",
            reply_markup=ReplyKeyboardMarkup(
                [["💜 Начать знакомства"], ["📝 Подать анкету"]],
                resize_keyboard=True,
                one_time_keyboard=True,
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
    clear_workflow_state(context)

    await update.message.reply_text(
        "🎉 <b>Твоя анкета готова!</b>\n\n"
        "Добро пожаловать в DUO ❤️",
        parse_mode="HTML",
        reply_markup=main_keyboard(),
    )

    await send_profile(update.message, profile)


# ---------------- МОЯ АНКЕТА И РЕДАКТИРОВАНИЕ ----------------

async def profile_command(update, context):
    clear_workflow_state(context)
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
    clear_workflow_state(context)
    await remember_user(update)
    profile = db.get_profile(update.effective_user.id)

    if not profile:
        await start_registration(update, context)
        return

    context.user_data["searching"] = True

    await update.message.reply_text(
        "🎂 Введи возрастной диапазон, в котором хочешь искать анкеты.\n\n"
        "Напиши двумя числами через дефис, например: 18-29 или 25-40.\n"
        "Минимальный возраст — 18, максимальный — 100.",
        reply_markup=cancel_keyboard(),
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

    candidates = db.get_candidates(user_id, min_age, max_age, city=profile["city"], purpose=profile["purpose"])

    candidate = None

    for item in candidates:
        if is_compatible(profile, item):
            candidate = item
            break

    if not candidate:
        context.user_data.pop("current_candidate", None)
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
        ],
        [
            InlineKeyboardButton(
                "🚩 Пожаловаться",
                callback_data=f"report:start:{candidate['user_id']}",
            )
        ],
    ])

    await send_profile(message, candidate, keyboard)


async def choose_age(update, context):
    value = update.message.text.strip()
    import re

    match = re.fullmatch(r"\s*(\d{1,3})\s*-\s*(\d{1,3})\s*", value)
    if not match:
        await update.message.reply_text(
            "❗ Неверный формат. Введи диапазон через дефис, например 18-29."
        )
        return

    minimum, maximum = map(int, match.groups())
    if not (18 <= minimum <= 100 and 18 <= maximum <= 100):
        await update.message.reply_text(
            "Возраст должен быть от 18 до 100. Пример диапазона: 18-29."
        )
        return
    if minimum > maximum:
        await update.message.reply_text(
            "❗ Первый возраст должен быть меньше или равен второму. Например: 18-29."
        )
        return

    context.user_data["min_age"] = minimum
    context.user_data["max_age"] = maximum
    context.user_data.pop("searching", None)
    context.user_data["search_active"] = True
    db.reset_skips(update.effective_user.id)

    await update.message.reply_text(
        f"🔎 Ищем анкеты в возрасте {minimum}-{maximum} лет.",
        reply_markup=main_keyboard(),
    )
    await show_candidate(update.message, update.effective_user.id, context)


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
    context.user_data["search_active"] = True
    db.reset_skips(update.effective_user.id)

    await update.message.reply_text(
        f"🔎 Ищем анкеты в возрасте {minimum}–{age} лет.",
        reply_markup=main_keyboard(),
    )
    await show_candidate(update.message, update.effective_user.id, context)


# ---------------- ЛАЙКИ, ВЗАИМНОСТЬ И CALLBACK ----------------

async def likes_command(update, context):
    clear_workflow_state(context)
    await remember_user(update)
    user_id = update.effective_user.id
    profiles = db.get_likes(user_id)
    if not profiles:
        await update.effective_message.reply_text(
            "Пока никто не поставил тебе лайк. ❤️", reply_markup=main_keyboard()
        )
        return
    await update.effective_message.reply_text(f"💌 Тебе поставили лайк: {len(profiles)}")
    for profile in profiles:
        username = db.get_username(profile["user_id"])
        url = f"https://t.me/{username}" if username else f"tg://user?id={profile['user_id']}"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 Открыть Telegram", url=url)]])
        await send_profile(update.effective_message, profile, kb)


async def matches_command(update, context):
    clear_workflow_state(context)
    await remember_user(update)
    profiles = db.get_matches(update.effective_user.id)
    if not profiles:
        await update.effective_message.reply_text(
            "Пока взаимных симпатий нет. Продолжай смотреть анкеты! ❤️",
            reply_markup=main_keyboard(),
        )
        return
    await update.effective_message.reply_text(f"💕 Взаимные симпатии: {len(profiles)}")
    for profile in profiles:
        username = db.get_username(profile["user_id"])
        url = f"https://t.me/{username}" if username else f"tg://user?id={profile['user_id']}"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("💬 Написать", url=url)]])
        await send_profile(update.effective_message, profile, kb)


async def start_support(update, context):
    clear_workflow_state(context)
    context.user_data["support_active"] = True
    await update.effective_message.reply_text(
        "🛟 Опиши, пожалуйста, свой вопрос или проблему.\n\n"
        "Можешь отправить текст или фото — сообщение поступит в службу поддержки DUO.\n\n"
        "После отправки мы подтвердим, что обращение принято. Пожалуйста, ожидай ответа здесь, в чате с ботом.\n\n"
        "Чтобы завершить обращение, нажми «❌ Завершить обращение».",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ Завершить обращение"]],
            resize_keyboard=True,
        ),
    )


async def forward_support_message(update, context):
    message = update.effective_message
    user = update.effective_user
    if not message or not user or not context.user_data.get("support_active"):
        return False

    if message.text and message.text.strip() == "❌ Завершить обращение":
        context.user_data.pop("support_active", None)
        await message.reply_text(
            "Обращение завершено. Если понадобится помощь — мы рядом ❤️",
            reply_markup=main_keyboard(),
        )
        return True

    admin_value = os.getenv("ADMIN_ID", "").strip()
    if not admin_value.isdigit():
        await message.reply_text("Поддержка временно недоступна. Попробуй немного позже.")
        logger.error("ADMIN_ID is not configured; support message was not forwarded")
        return True

    username = f"@{user.username}" if user.username else "не указан"
    label = (
        "🛟 <b>Новое обращение в поддержку DUO</b>\n"
        f"Пользователь: {html.escape(user.full_name or 'Без имени')}\n"
        f"Username: {html.escape(username)}\n"
        f"Telegram ID: <code>{user.id}</code>\n\n"
        "Ответь командой: <code>/reply ID текст</code>"
    )
    try:
        await context.bot.send_message(
            chat_id=int(admin_value), text=label, parse_mode="HTML"
        )
        if message.text:
            await context.bot.send_message(
                chat_id=int(admin_value),
                text=f"Сообщение пользователя {user.id}:\n{message.text[:3500]}",
            )
        else:
            await context.bot.copy_message(
                chat_id=int(admin_value),
                from_chat_id=message.chat_id,
                message_id=message.message_id,
            )
        await message.reply_text(
            "✅ Ваше обращение принято и передано администратору DUO.\n\n"
            "Пожалуйста, ожидайте ответа. Как только обращение будет рассмотрено, "
            "мы сообщим вам здесь, в чате с ботом. ❤️"
        )
    except Exception:
        logger.exception("Could not forward support message for user %s", user.id)
        await message.reply_text("Не удалось передать сообщение. Попробуй ещё раз позже.")
    return True


async def support_media_handler(update, context):
    # Channel posts and anonymous-admin messages may have no effective user.
    if not update.effective_user or not update.effective_message:
        return
    await forward_support_message(update, context)


async def support_reply_command(update, context):
    admin_value = os.getenv("ADMIN_ID", "").strip()
    if not admin_value.isdigit() or update.effective_user.id != int(admin_value):
        await update.effective_message.reply_text("Команда доступна только администратору.")
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.effective_message.reply_text(
            "Формат: /reply TELEGRAM_ID текст ответа"
        )
        return
    target_id = int(context.args[0])
    answer = " ".join(context.args[1:]).strip()
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"🛟 <b>Ответ поддержки DUO</b>\n\n{html.escape(answer)}",
            parse_mode="HTML",
        )
        await update.effective_message.reply_text("✅ Ответ отправлен пользователю.")
    except Exception:
        logger.exception("Could not send support reply to user %s", target_id)
        await update.effective_message.reply_text(
            "Не удалось отправить ответ. Проверь Telegram ID пользователя."
        )


async def help_command(update, context):
    clear_workflow_state(context)
    help_keyboard = ReplyKeyboardMarkup(
        [["🛟 Написать в поддержку"], ["🔙 Главное меню"]],
        resize_keyboard=True,
    )
    await update.effective_message.reply_text(
        "❤️ DUO — знакомства и общение.\n"
        "👤 Создавай анкету, выбирай возраст, ставь лайки и находи взаимность.\n\n"
        "💎 <b>DUO PREMIUM — 10 ⭐ / 30 дней</b>\n"
        "Открывает доступ в закрытую группу VIP Lounge для общения, знакомств и флирта 18+.\n\n"
        "📢 <b>VIP Lounge | Анкеты</b> — отдельный канал с анкетами участников. "
        "Публикация анкеты оплачивается отдельно.\n\n"
        "🛟 Есть вопрос или проблема? Нажми «Написать в поддержку» и отправь сообщение. "
        "Бот передаст его администратору, а ответ придёт сюда.\n\n"
        "🔞 Только для пользователей 18+.",
        parse_mode="HTML",
        reply_markup=help_keyboard,
    )


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return
    await query.answer()
    data = query.data or ""

    if data == "giveaway:join":
        await giveaway.giveaway_callback(update, context)
        return
    if data == "profile:delete_cancel":
        await query.edit_message_text("Удаление отменено.")
        await query.message.reply_text("Главное меню DUO ❤️", reply_markup=main_keyboard())
        return
    if data == "profile:delete_confirm":
        db.delete_profile(query.from_user.id)
        clear_workflow_state(context)
        await query.edit_message_text("Анкета удалена. Твои данные профиля больше не участвуют в поиске.")
        await query.message.reply_text("Чтобы начать заново, нажми 💜 Начать знакомства.", reply_markup=ReplyKeyboardMarkup([["💜 Начать знакомства"]], resize_keyboard=True))
        return
    if data == "search:again":
        if not context.user_data.get("search_active"):
            await query.message.reply_text("Этот поиск уже завершён. Открой «Смотреть анкеты» из меню.")
            return
        db.reset_skips(query.from_user.id)
        await show_candidate(query.message, query.from_user.id, context)
        return
    if data == "search:range":
        if not context.user_data.get("search_active"):
            await query.message.reply_text("Этот поиск уже завершён. Открой «Смотреть анкеты» из меню.")
            return
        context.user_data["searching"] = True
        await query.message.reply_text(
            "Введи новый возрастной диапазон через дефис, например 18-29.",
            reply_markup=cancel_keyboard(),
        )
        return

    parts = data.split(":")
    if len(parts) != 3 or parts[0] != "vote" or not parts[2].isdecimal():
        return
    action, target_id = parts[1], int(parts[2])
    user_id = query.from_user.id
    if action not in ("like", "skip") or target_id == user_id:
        return
    if (
        not context.user_data.get("search_active")
        or context.user_data.get("current_candidate") != target_id
    ):
        await query.message.reply_text("Эта кнопка устарела. Открой актуальные анкеты через меню.")
        return
    target = db.get_profile(target_id)
    if not target:
        await query.message.reply_text("Эта анкета больше недоступна.")
        return

    if action == "like":
        db.add_like(user_id, target_id)
        if db.is_mutual_like(user_id, target_id):
            username = db.get_username(target_id)
            url = f"https://t.me/{username}" if username else f"tg://user?id={target_id}"
            label = "💬 Написать в Telegram" if username else "👤 Открыть профиль в Telegram"
            await query.message.reply_text(
                "💕 Это взаимно! Вот анкета человека:",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(label, url=url)]]),
            )
            await send_profile(query.message, target)
        else:
            await query.message.reply_text("❤️ Лайк отправлен! Если симпатия взаимная, сообщим.")
    else:
        db.add_skip(user_id, target_id)
        await query.message.reply_text("➡️ Анкета пропущена.")
    await show_candidate(query.message, user_id, context)


# ---------------- ОСНОВНАЯ ОБРАБОТКА ТЕКСТА ----------------

async def handle_text(update, context):
    # Ignore non-user updates (e.g. channel posts) before touching user_data/user.id.
    if not update.effective_user or not update.effective_message or not update.effective_message.text:
        return

    await remember_user(update)

    value = update.effective_message.text.strip()
    user_id = update.effective_user.id

    navigation = {
        "💜 Начать знакомства": start_registration,
        "❤️ Смотреть анкеты": search_command,
        "💘 Смотреть анкеты": search_command,
        "👤 Моя анкета": profile_command,
        "❤️ Мои симпатии": likes_command,
        "💌 Мои симпатии": likes_command,
        "💕 Взаимные симпатии": matches_command,
        "ℹ️ Помощь": help_command,
        "📝 Подать анкету": listing_flow.start_listing,
        "📝 Платная публикация анкеты": listing_flow.start_listing,
    }
    if value == "🎁 Розыгрыш 5 000 ₽":
        clear_workflow_state(context)
        await giveaway.show_giveaway(update, context)
        return
    if value in ("🛟 Поддержка", "🛟 Написать в поддержку"):
        await start_support(update, context)
        return
    if value == "🔗 VIP Lounge | Анкеты":
        clear_workflow_state(context)
        from vip_access import resend_vip_invite
        try:
            sent = await resend_vip_invite(context.bot, user_id)
            if sent:
                await update.effective_message.reply_text("🔗 Ссылка на доступ отправлена в личные сообщения.")
        except Exception:
            logger.exception("Could not resend VIP invite from menu for user %s", user_id)
            await update.effective_message.reply_text("Не удалось выдать ссылку. Попробуй позже или напиши в поддержку.")
        return
    if value in ("💎 VIP Lounge", "💎 DUO PREMIUM — 10 ⭐"):
        clear_workflow_state(context)
        await vip_premium_command(update, context)
        return
    if value == "🔙 Главное меню":
        clear_workflow_state(context)
        await update.effective_message.reply_text(
            "🏠 Главное меню VIP Lounge ❤️",
            reply_markup=main_keyboard(),
        )
        return
    if value in navigation:
        # Remove the pressed welcome/menu button message to keep the chat clean.
        if value == "💜 Начать знакомства":
            try:
                await update.effective_message.delete()
            except Exception:
                logger.debug("Could not delete welcome button message for user %s", user_id)
        clear_workflow_state(context)
        await navigation[value](update, context)
        return
    if context.user_data.get("support_active"):
        if await forward_support_message(update, context):
            return

    if value == "❌ Отмена":
        await cancel(update, context)
        return

    if await listing_flow.handle_text(update, context):
        return

    if context.user_data.get("report_waiting_details"):
        handled = await handle_report_details(update, context)
        if handled:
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

    if value == "🗑 Удалить анкету":
        profile = db.get_profile(user_id)
        if not profile:
            await update.effective_message.reply_text("Анкета не найдена.", reply_markup=main_keyboard())
            return
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🗑 Да, удалить анкету", callback_data="profile:delete_confirm")],
            [InlineKeyboardButton("↩️ Отмена", callback_data="profile:delete_cancel")],
        ])
        await update.effective_message.reply_text(
            "⚠️ Удалить анкету? Она исчезнет из поиска, а лайки, пропуски и жалобы будут очищены. Оплаченные публикации в канале не затрагиваются.",
            reply_markup=keyboard,
        )
        return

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
    # Photo channel posts can lack effective_user and user_data.
    if not update.effective_user or not update.effective_message:
        return
    await remember_user(update)

    if await listing_flow.handle_photo(update, context):
        return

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
    app.add_handler(CommandHandler("listing", listing_flow.start_listing))
    app.add_handler(CommandHandler("reply", support_reply_command))
    giveaway.register_giveaway_handlers(app)
    app.add_handler(MessageHandler(
        filters.PHOTO | filters.Document.ALL | filters.VIDEO | filters.VOICE |
        filters.AUDIO | filters.VIDEO_NOTE | filters.ANIMATION,
        support_media_handler,
    ), group=-1)

    # Специализированные жалобы обрабатываются раньше общего callback-handler.
    register_report_handlers(app, group=-1)
    listing_flow.register_listing_callbacks(app)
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
