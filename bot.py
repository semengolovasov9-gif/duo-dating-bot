import os
import html
import sqlite3
import logging

from telegram import (
    Update,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN")
DB = "duo.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ==========================================
# БАЗА ДАННЫХ
# ==========================================

def db():
    return sqlite3.connect(DB)


def init_db():
    with db() as conn:
        cur = conn.cursor()

        cur.execute("""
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

        cur.execute("""
            CREATE TABLE IF NOT EXISTS likes (
                user_id INTEGER,
                liked_id INTEGER,
                PRIMARY KEY (user_id, liked_id)
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS skips (
                user_id INTEGER,
                skipped_id INTEGER,
                PRIMARY KEY (user_id, skipped_id)
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS telegram_users (
                user_id INTEGER PRIMARY KEY,
                username TEXT
            )
        """)

        conn.commit()


def save_username(user):
    if not user:
        return

    with db() as conn:
        conn.execute("""
            INSERT INTO telegram_users (user_id, username)
            VALUES (?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET username = excluded.username
        """, (user.id, user.username))
        conn.commit()


def get_username(user_id):
    with db() as conn:
        row = conn.execute(
            "SELECT username FROM telegram_users WHERE user_id = ?",
            (user_id,),
        ).fetchone()

    return row[0] if row and row[0] else None


def get_profile(user_id):
    with db() as conn:
        return conn.execute("""
            SELECT user_id, name, age, gender, city,
                   seeking, purpose, photo, about
            FROM profiles
            WHERE user_id = ?
        """, (user_id,)).fetchone()


def save_profile(
    user_id,
    name,
    age,
    gender,
    city,
    seeking,
    purpose,
    photo,
    about,
):
    with db() as conn:
        conn.execute("""
            INSERT INTO profiles (
                user_id, name, age, gender, city,
                seeking, purpose, photo, about
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                name = excluded.name,
                age = excluded.age,
                gender = excluded.gender,
                city = excluded.city,
                seeking = excluded.seeking,
                purpose = excluded.purpose,
                photo = excluded.photo,
                about = excluded.about
        """, (
            user_id,
            name,
            age,
            gender,
            city,
            seeking,
            purpose,
            photo,
            about,
        ))
        conn.commit()


def normalize_gender(value):
    value = value.strip().lower()

    if value in ("м", "мужчина", "муж"):
        return "М"

    if value in ("ж", "женщина", "жен"):
        return "Ж"

    return None


def normalize_seeking(value):
    value = value.strip().lower()

    if value in ("м", "мужчина", "муж"):
        return "М"

    if value in ("ж", "женщина", "жен"):
        return "Ж"

    if value in ("все", "всё"):
        return "Все"

    return None


def gender_name(value):
    if value == "М":
        return "Мужчина"

    if value == "Ж":
        return "Женщина"

    return "Не указано"


# ==========================================
# КЛАВИАТУРЫ
# ==========================================

def main_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🔎 Смотреть анкеты",
                callback_data="menu:search",
            )
        ],
        [
            InlineKeyboardButton(
                "👤 Моя анкета",
                callback_data="menu:profile",
            )
        ],
        [
            InlineKeyboardButton(
                "❤️ Мои симпатии",
                callback_data="menu:likes",
            ),
            InlineKeyboardButton(
                "💕 Взаимные симпатии",
                callback_data="menu:matches",
            )
        ],
        [
            InlineKeyboardButton(
                "ℹ️ Помощь",
                callback_data="menu:help",
            )
        ],
    ])


def cancel_keyboard():
    return ReplyKeyboardMarkup(
        [["❌ Отмена"]],
        resize_keyboard=True,
    )


def gender_keyboard():
    return ReplyKeyboardMarkup(
        [["М", "Ж"], ["❌ Отмена"]],
        resize_keyboard=True,
    )


def seeking_keyboard():
    return ReplyKeyboardMarkup(
        [["М", "Ж", "Все"], ["❌ Отмена"]],
        resize_keyboard=True,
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
    )


def photo_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["⏭ Пропустить фото"],
            ["❌ Отмена"],
        ],
        resize_keyboard=True,
    )


def edit_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Имя", callback_data="edit:name"),
            InlineKeyboardButton("Возраст", callback_data="edit:age"),
        ],
        [
            InlineKeyboardButton("Пол", callback_data="edit:gender"),
            InlineKeyboardButton("Город", callback_data="edit:city"),
        ],
        [
            InlineKeyboardButton("Кого ищу", callback_data="edit:seeking"),
            InlineKeyboardButton("Цель", callback_data="edit:purpose"),
        ],
        [
            InlineKeyboardButton("Фото", callback_data="edit:photo"),
            InlineKeyboardButton("О себе", callback_data="edit:about"),
        ],
        [
            InlineKeyboardButton("✅ Готово", callback_data="edit:done"),
        ],
    ])


def age_range_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("18–25", callback_data="range:18:25"),
            InlineKeyboardButton("26–35", callback_data="range:26:35"),
        ],
        [
            InlineKeyboardButton("36–45", callback_data="range:36:45"),
            InlineKeyboardButton("46–60", callback_data="range:46:60"),
        ],
        [
            InlineKeyboardButton("61–100", callback_data="range:61:100"),
        ],
        [
            InlineKeyboardButton(
                "✏️ Свой диапазон",
                callback_data="range:custom",
            )
        ],
    ])


# ==========================================
# ОТОБРАЖЕНИЕ АНКЕТ
# ==========================================

def profile_text(profile):
    if not profile:
        return "Анкета не найдена."

    (
        user_id,
        name,
        age,
        gender,
        city,
        seeking,
        purpose,
        photo,
        about,
    ) = profile

    return (
        f"👤 <b>{html.escape(name)}</b>, {age}\n"
        f"⚧ Пол: {gender_name(gender)}\n"
        f"📍 Город: {html.escape(city)}\n"
        f"🔎 Кого ищет: {html.escape(seeking)}\n"
        f"🎯 Цель: {html.escape(purpose)}\n\n"
        f"💬 О себе:\n"
        f"{html.escape(about or 'Не указано')}"
    )


def get_mutual_link(user_id):
    username = get_username(user_id)

    if username:
        return f"https://t.me/{username}"

    return f"tg://user?id={user_id}"


# ==========================================
# УДАЛЕНИЕ СООБЩЕНИЙ РЕГИСТРАЦИИ
# ==========================================

async def track_prompt(message, context):
    context.user_data.setdefault(
        "registration_messages",
        [],
    )
    context.user_data["registration_messages"].append(
        message.message_id
    )
    return message


async def ask_registration(
    message,
    context,
    text,
    reply_markup=None,
):
    sent = await message.reply_text(
        text,
        reply_markup=reply_markup or cancel_keyboard(),
    )
    await track_prompt(sent, context)


async def clean_registration(context, chat_id, message_ids):
    for message_id in set(message_ids):
        try:
            await context.bot.delete_message(
                chat_id=chat_id,
                message_id=message_id,
            )
        except Exception:
            logger.debug(
                "Не удалось удалить сообщение %s",
                message_id,
            )


# ==========================================
# ВЗАИМНАЯ СИМПАТИЯ
# ==========================================

def is_mutual(first_id, second_id):
    with db() as conn:
        row = conn.execute("""
            SELECT 1
            FROM likes
            WHERE user_id = ? AND liked_id = ?
        """, (second_id, first_id)).fetchone()

    return row is not None


def can_see(viewer, candidate):
    viewer_seeking = viewer[5]
    candidate_gender = candidate[3]
    candidate_seeking = candidate[5]
    viewer_gender = viewer[3]

    if viewer_seeking != "Все" and viewer_seeking != candidate_gender:
        return False

    if candidate_seeking != "Все" and candidate_seeking != viewer_gender:
        return False

    return True
    # ==========================================
# РЕГИСТРАЦИЯ
# ==========================================

async def start_registration(update, context):
    context.user_data.clear()

    context.user_data["step"] = "name"
    context.user_data["registration_messages"] = [
        update.message.message_id
    ]

    await ask_registration(
        update.message,
        context,
        "❤️ Добро пожаловать в DUO!\n\n"
        "Создадим твою анкету.\n"
        "Как тебя зовут?",
    )


async def finish_registration(update, context):
    user_id = update.effective_user.id

    save_profile(
        user_id=user_id,
        name=context.user_data["name"],
        age=context.user_data["age"],
        gender=context.user_data["gender"],
        city=context.user_data["city"],
        seeking=context.user_data["seeking"],
        purpose=context.user_data["purpose"],
        photo=context.user_data.get("photo"),
        about=context.user_data["about"],
    )

    messages = context.user_data.get(
        "registration_messages",
        [],
    )

    messages.append(update.message.message_id)

    await clean_registration(
        context,
        update.effective_chat.id,
        messages,
    )

    context.user_data.clear()

    await update.message.reply_text(
        "🎉 Анкета создана!\n\n"
        "Добро пожаловать в DUO ❤️",
        reply_markup=ReplyKeyboardRemove(),
    )

    await update.message.reply_text(
        "Теперь можно знакомиться!",
        reply_markup=main_keyboard(),
    )


# ==========================================
# ВЫБОР ВОЗРАСТА
# ==========================================

async def start_age_selection(message, user_id, context):
    profile = get_profile(user_id)

    if not profile:
        await message.reply_text(
            "Сначала создай анкету командой /start."
        )
        return

    await message.reply_text(
        "🔎 Выбери возраст людей, анкеты которых хочешь смотреть:",
        reply_markup=age_range_keyboard(),
    )


async def accept_age_range(message, context, min_age, max_age):
    user_id = message.chat_id

    context.user_data["age_min"] = min_age
    context.user_data["age_max"] = max_age
    context.user_data.pop("step", None)

    with db() as conn:
        conn.execute(
            "DELETE FROM skips WHERE user_id = ?",
            (user_id,),
        )
        conn.commit()

    await message.reply_text(
        f"✅ Ищем анкеты от {min_age} до {max_age} лет."
    )

    await show_candidate(message, user_id, context)


# ==========================================
# ПОИСК АНКЕТ
# ==========================================

async def show_candidate(message, user_id, context):
    # Всегда проверяем реальный ID владельца чата.
    user_id = message.chat_id
    viewer = get_profile(user_id)

    if not viewer:
        await message.reply_text(
            "Анкета не найдена. Напиши /start для регистрации."
        )
        return

    min_age = context.user_data.get("age_min", 18)
    max_age = context.user_data.get("age_max", 100)

    with db() as conn:
        candidates = conn.execute("""
            SELECT user_id, name, age, gender, city,
                   seeking, purpose, photo, about
            FROM profiles
            WHERE user_id != ?
              AND age BETWEEN ? AND ?
              AND user_id NOT IN (
                  SELECT liked_id
                  FROM likes
                  WHERE user_id = ?
              )
              AND user_id NOT IN (
                  SELECT skipped_id
                  FROM skips
                  WHERE user_id = ?
              )
            ORDER BY RANDOM()
        """, (
            user_id,
            min_age,
            max_age,
            user_id,
            user_id,
        )).fetchall()

    candidate = None

    for row in candidates:
        if can_see(viewer, row):
            candidate = row
            break

    if not candidate:
        await message.reply_text(
            "💕 Анкеты в этом диапазоне закончились.\n\n"
            "Можешь посмотреть пропущенные анкеты "
            "или выбрать другой возраст.",
            reply_markup=InlineKeyboardMarkup([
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
            ]),
        )
        return

    candidate_id = candidate[0]

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "❤️ Нравится",
                callback_data=f"vote:like:{candidate_id}",
            ),
            InlineKeyboardButton(
                "➡️ Пропустить",
                callback_data=f"vote:skip:{candidate_id}",
            ),
        ]
    ])

    if candidate[7]:
        await message.reply_photo(
            photo=candidate[7],
            caption="📸 Фото анкеты",
        )

    await message.reply_text(
        profile_text(candidate),
        parse_mode="HTML",
        reply_markup=keyboard,
    )


# ==========================================
# ПОКАЗ СВОЕЙ АНКЕТЫ
# ==========================================

async def send_own_profile(message, profile):
    if profile[7]:
        await message.reply_photo(
            photo=profile[7],
            caption="📸 Твоё фото",
        )

    await message.reply_text(
        profile_text(profile),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✏️ Редактировать анкету",
                    callback_data="edit:menu",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏠 Главное меню",
                    callback_data="menu:home",
                )
            ],
        ]),
    )


# ==========================================
# РЕДАКТИРОВАНИЕ АНКЕТЫ
# ==========================================

async def show_edit_menu(message, user_id):
    profile = get_profile(user_id)

    if not profile:
        await message.reply_text(
            "Анкета не найдена. Напиши /start."
        )
        return

    await message.reply_text(
        "✏️ Что хочешь изменить?",
        reply_markup=edit_keyboard(),
    )


async def ask_edit_value(query, context, field):
    context.user_data["edit_field"] = field
    context.user_data["step"] = "edit_value"

    prompts = {
        "name": "Введи новое имя:",
        "age": "Введи новый возраст от 18 до 100:",
        "gender": "Выбери пол:",
        "city": "Введи новый город:",
        "seeking": "Кого хочешь искать?",
        "purpose": "Выбери цель знакомства:",
        "photo": "Отправь новое фото или нажми «🗑 Удалить фото».",
        "about": "Напиши новую информацию о себе:",
    }

    keyboards = {
        "gender": ReplyKeyboardMarkup(
            [["М", "Ж"], ["❌ Отмена"]],
            resize_keyboard=True,
        ),
        "seeking": ReplyKeyboardMarkup(
            [["М", "Ж", "Все"], ["❌ Отмена"]],
            resize_keyboard=True,
        ),
        "purpose": ReplyKeyboardMarkup(
            [
                ["❤️ Серьёзные отношения"],
                ["😊 Общение", "🤝 Дружба"],
                ["💬 Пока не определился"],
                ["❌ Отмена"],
            ],
            resize_keyboard=True,
        ),
        "photo": ReplyKeyboardMarkup(
            [
                ["🗑 Удалить фото"],
                ["❌ Отмена"],
            ],
            resize_keyboard=True,
        ),
    }

    await query.message.reply_text(
        prompts[field],
        reply_markup=keyboards.get(field, cancel_keyboard()),
    )


async def save_edited_field(update, context, value):
    user_id = update.effective_user.id
    field = context.user_data.get("edit_field")

    profile = get_profile(user_id)

    if not profile or not field:
        context.user_data.clear()

        await update.message.reply_text(
            "Не удалось изменить анкету.",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    values = list(profile)

    if field == "name":
        if len(value.strip()) < 2:
            await update.message.reply_text("Имя слишком короткое.")
            return

        values[1] = value.strip()[:50]

    elif field == "age":
        if not value.isdigit() or not 18 <= int(value) <= 100:
            await update.message.reply_text(
                "Возраст должен быть от 18 до 100."
            )
            return

        values[2] = int(value)

    elif field == "gender":
        gender = normalize_gender(value)

        if not gender:
            await update.message.reply_text("Выбери М или Ж.")
            return

        values[3] = gender

    elif field == "city":
        if len(value.strip()) < 2:
            await update.message.reply_text("Укажи город.")
            return

        values[4] = value.strip()[:60]

    elif field == "seeking":
        seeking = normalize_seeking(value)

        if not seeking:
            await update.message.reply_text("Выбери М, Ж или Все.")
            return

        values[5] = seeking

    elif field == "purpose":
        allowed = [
            "❤️ Серьёзные отношения",
            "😊 Общение",
            "🤝 Дружба",
            "💬 Пока не определился",
        ]

        if value not in allowed:
            await update.message.reply_text(
                "Выбери один из предложенных вариантов."
            )
            return

        values[6] = value

    elif field == "photo":
        if value == "🗑 Удалить фото":
            values[7] = None
        else:
            await update.message.reply_text(
                "Отправь фотографию или выбери удаление."
            )
            return

    elif field == "about":
        values[8] = value.strip()[:500]

    save_profile(*values)

    context.user_data.pop("step", None)
    context.user_data.pop("edit_field", None)

    await update.message.reply_text(
        "✅ Анкета обновлена!",
        reply_markup=ReplyKeyboardRemove(),
    )

    await send_own_profile(
        update.message,
        get_profile(user_id),
    )


# ==========================================
# ОБРАБОТКА ФОТО
# ==========================================

async def handle_photo(update, context):
    save_username(update.effective_user)

    photo_id = update.message.photo[-1].file_id
    step = context.user_data.get("step")

    if step in (
        "name", "age", "gender", "city",
        "seeking", "purpose", "about",
    ):
        await update.message.reply_text(
            "Сейчас нужно ответить текстом."
        )
        return

    if step == "photo":
        context.user_data["photo"] = photo_id
        context.user_data["registration_messages"].append(
            update.message.message_id
        )

        context.user_data["step"] = "about"

        await ask_registration(
            update.message,
            context,
            "💬 Расскажи немного о себе:",
        )
        return

    if step == "edit_value" and context.user_data.get("edit_field") == "photo":
        profile = get_profile(update.effective_user.id)

        if profile:
            values = list(profile)
            values[7] = photo_id
            save_profile(*values)

        context.user_data.pop("step", None)
        context.user_data.pop("edit_field", None)

        await update.message.reply_text(
            "✅ Фото обновлено!",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    await update.message.reply_text(
        "Сейчас фото не требуется."
        )
    # ==========================================
# КОМАНДЫ
# ==========================================

async def start(update, context):
    save_username(update.effective_user)

    profile = get_profile(update.effective_user.id)

    if profile:
        await update.message.reply_text(
            "❤️ С возвращением в DUO!",
            reply_markup=main_keyboard(),
        )
    else:
        await start_registration(update, context)


async def profile_command(update, context):
    save_username(update.effective_user)

    profile = get_profile(update.effective_user.id)

    if not profile:
        await update.message.reply_text(
            "Сначала создай анкету командой /start."
        )
        return

    await send_own_profile(update.message, profile)


async def search_command(update, context):
    save_username(update.effective_user)

    await start_age_selection(
        update.message,
        update.effective_user.id,
        context,
    )


async def likes_command(update, context):
    user_id = update.effective_user.id
    save_username(update.effective_user)

    with db() as conn:
        rows = conn.execute("""
            SELECT p.user_id, p.name, p.age, p.city
            FROM likes l
            JOIN profiles p ON p.user_id = l.user_id
            WHERE l.liked_id = ?
            ORDER BY p.name
        """, (user_id,)).fetchall()

    if not rows:
        await update.effective_message.reply_text(
            "❤️ Пока никто не поставил тебе лайк."
        )
        return

    await update.effective_message.reply_text(
        "❤️ Люди, которым понравилась твоя анкета:"
    )

    for target_id, name, age, city in rows:
        mutual = is_mutual(user_id, target_id)

        buttons = []

        if mutual:
            buttons.append([
                InlineKeyboardButton(
                    "💬 Открыть Telegram",
                    url=get_mutual_link(target_id),
                )
            ])

        await update.effective_message.reply_text(
            f"👤 {html.escape(name)}, {age}\n"
            f"📍 {html.escape(city)}\n"
            + (
                "💕 Взаимная симпатия!"
                if mutual else "❤️ Поставил(а) тебе лайк."
            ),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(buttons) if buttons else None,
        )


async def matches_command(update, context):
    user_id = update.effective_user.id
    save_username(update.effective_user)

    with db() as conn:
        rows = conn.execute("""
            SELECT p.user_id, p.name, p.age, p.city,
                   p.photo, p.about, p.gender, p.seeking, p.purpose
            FROM likes l1
            JOIN likes l2
              ON l1.liked_id = l2.user_id
             AND l2.liked_id = l1.user_id
            JOIN profiles p ON p.user_id = l1.liked_id
            WHERE l1.user_id = ?
        """, (user_id,)).fetchall()

    if not rows:
        await update.effective_message.reply_text(
            "💕 Взаимных симпатий пока нет.\n"
            "Продолжай смотреть анкеты!"
        )
        return

    await update.effective_message.reply_text(
        "💕 Ваши взаимные симпатии:"
    )

    for row in rows:
        target_id = row[0]
        profile = get_profile(target_id)

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "💬 Открыть Telegram",
                    url=get_mutual_link(target_id),
                )
            ]
        ])

        if profile and profile[7]:
            await update.effective_message.reply_photo(
                photo=profile[7],
                caption="💕 Ваша взаимная симпатия",
            )

        await update.effective_message.reply_text(
            profile_text(profile),
            parse_mode="HTML",
            reply_markup=keyboard,
        )


async def help_command(update, context):
    await update.effective_message.reply_text(
        "ℹ️ DUO — бот для знакомств 18+.\n\n"
        "/start — начать или открыть меню\n"
        "/profile — моя анкета\n"
        "/search — смотреть анкеты\n"
        "/likes — мои симпатии\n"
        "/matches — взаимные симпатии\n"
        "/help — помощь\n\n"
        "❤️ Знакомься, общайся и находи близких по духу людей!"
    )


# ==========================================
# ОБРАБОТКА ТЕКСТОВЫХ СООБЩЕНИЙ
# ==========================================

async def handle_text(update, context):
    save_username(update.effective_user)

    text = update.message.text.strip()
    user_id = update.effective_user.id
    step = context.user_data.get("step")

    # Запоминаем сообщения пользователя во время регистрации.
    if step and step != "edit_value":
        context.user_data.setdefault(
            "registration_messages",
            [],
        )
        context.user_data["registration_messages"].append(
            update.message.message_id
        )

    if text == "❌ Отмена":
        context.user_data.clear()

        await update.message.reply_text(
            "Действие отменено.",
            reply_markup=ReplyKeyboardRemove(),
        )

        await update.message.reply_text(
            "Главное меню DUO:",
            reply_markup=main_keyboard(),
        )
        return

    # Регистрация: имя
    if step == "name":
        if len(text) < 2:
            await update.message.reply_text("Введи имя подлиннее.")
            return

        context.user_data["name"] = text[:50]
        context.user_data["step"] = "age"

        await ask_registration(
            update.message,
            context,
            "Сколько тебе лет? Введи число от 18 до 100:",
        )
        return

    # Регистрация: возраст
    if step == "age":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await update.message.reply_text(
                "Возраст должен быть числом от 18 до 100."
            )
            return

        context.user_data["age"] = int(text)
        context.user_data["step"] = "gender"

        await ask_registration(
            update.message,
            context,
            "Выбери свой пол:",
            ReplyKeyboardMarkup(
                [["М", "Ж"], ["❌ Отмена"]],
                resize_keyboard=True,
            ),
        )
        return

    # Регистрация: пол
    if step == "gender":
        gender = normalize_gender(text)

        if not gender:
            await update.message.reply_text("Выбери М или Ж.")
            return

        context.user_data["gender"] = gender
        context.user_data["step"] = "city"

        await ask_registration(
            update.message,
            context,
            "В каком городе ты живёшь?",
        )
        return

    # Регистрация: город
    if step == "city":
        if len(text) < 2:
            await update.message.reply_text("Укажи название города.")
            return

        context.user_data["city"] = text[:60]
        context.user_data["step"] = "seeking"

        await ask_registration(
            update.message,
            context,
            "Кого хочешь найти?",
            seeking_keyboard(),
        )
        return

    # Регистрация: кого ищет
    if step == "seeking":
        seeking = normalize_seeking(text)

        if not seeking:
            await update.message.reply_text("Выбери М, Ж или Все.")
            return

        context.user_data["seeking"] = seeking
        context.user_data["step"] = "purpose"

        await ask_registration(
            update.message,
            context,
            "Какая цель знакомства?",
            purpose_keyboard(),
        )
        return

    # Регистрация: цель
    if step == "purpose":
        allowed = [
            "❤️ Серьёзные отношения",
            "😊 Общение",
            "🤝 Дружба",
            "💬 Пока не определился",
        ]

        if text not in allowed:
            await update.message.reply_text(
                "Выбери один из предложенных вариантов."
            )
            return

        context.user_data["purpose"] = text
        context.user_data["step"] = "photo"

        await ask_registration(
            update.message,
            context,
            "📸 Отправь своё фото или нажми «⏭ Пропустить фото».",
            photo_keyboard(),
        )
        return

    # Регистрация: пропуск фото
    if step == "photo":
        if text == "⏭ Пропустить фото":
            context.user_data["photo"] = None
            context.user_data["step"] = "about"

            await ask_registration(
                update.message,
                context,
                "💬 Расскажи немного о себе:",
            )
        else:
            await update.message.reply_text(
                "Отправь фотографию или нажми «⏭ Пропустить фото»."
            )
        return

    # Регистрация: описание
    if step == "about":
        if len(text) < 2:
            await update.message.reply_text(
                "Напиши хотя бы пару слов о себе."
            )
            return

        context.user_data["about"] = text[:500]
        await finish_registration(update, context)
        return

    # Пользовательский возрастной диапазон
    if step == "custom_min":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await update.message.reply_text(
                "Введи число от 18 до 100."
            )
            return

        context.user_data["custom_min"] = int(text)
        context.user_data["step"] = "custom_max"

        await update.message.reply_text(
            "Теперь введи максимальный возраст:",
            reply_markup=cancel_keyboard(),
        )
        return

    if step == "custom_max":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await update.message.reply_text(
                "Введи число от 18 до 100."
            )
            return

        min_age = context.user_data.get("custom_min")
        max_age = int(text)

        if max_age < min_age:
            await update.message.reply_text(
                "Максимальный возраст меньше минимального. "
                "Введи другой возраст."
            )
            return

        await accept_age_range(
            update.message,
            context,
            min_age,
            max_age,
        )
        return

    # Редактирование анкеты
    if step == "edit_value":
        await save_edited_field(update, context, text)
        return

    # Главное меню через текстовые команды
    if text == "🔎 Смотреть анкеты":
        await start_age_selection(
            update.message,
            user_id,
            context,
        )
        return

    if text == "👤 Моя анкета":
        await profile_command(update, context)
        return

    if text == "❤️ Мои симпатии":
        await likes_command(update, context)
        return

    if text == "💕 Взаимные симпатии":
        await matches_command(update, context)
        return

    if text == "ℹ️ Помощь":
        await help_command(update, context)
        return

    await update.message.reply_text(
        "Выбери действие в меню DUO.",
        reply_markup=main_keyboard(),
    )


# ==========================================
# ОБРАБОТКА КНОПОК
# ==========================================

async def callback_handler(update, context):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    save_username(query.from_user)

    data = query.data

    # Главное меню
    if data == "menu:home":
        await query.message.reply_text(
            "Главное меню DUO:",
            reply_markup=main_keyboard(),
        )
        return

    if data == "menu:search":
        await start_age_selection(
            query.message,
            user_id,
            context,
        )
        return

    if data == "menu:profile":
        profile = get_profile(user_id)

        if not profile:
            await query.message.reply_text(
                "Сначала создай анкету командой /start."
            )
            return

        await send_own_profile(query.message, profile)
        return

    if data == "menu:likes":
        await likes_command(update, context)
        return

    if data == "menu:matches":
        await matches_command(update, context)
        return

    if data == "menu:help":
        await help_command(update, context)
        return

    # Редактирование
    if data == "edit:menu":
        await show_edit_menu(query.message, user_id)
        return

    if data.startswith("edit:"):
        field = data.split(":", 1)[1]

        if field == "done":
            context.user_data.pop("step", None)
            context.user_data.pop("edit_field", None)

            await query.message.reply_text(
                "✅ Редактирование завершено.",
                reply_markup=ReplyKeyboardRemove(),
            )

            await query.message.reply_text(
                "Главное меню:",
                reply_markup=main_keyboard(),
            )
            return

        if field in (
            "name", "age", "gender", "city",
            "seeking", "purpose", "photo", "about",
        ):
            await ask_edit_value(query, context, field)
        return

    # Выбор возрастного диапазона
    if data.startswith("range:"):
        parts = data.split(":")

        if parts[1] == "custom":
            context.user_data["step"] = "custom_min"

            await query.message.reply_text(
                "Введи минимальный возраст от 18 до 100:",
                reply_markup=cancel_keyboard(),
            )
            return

        min_age = int(parts[1])
        max_age = int(parts[2])

        await accept_age_range(
            query.message,
            context,
            min_age,
            max_age,
        )
        return

    if data == "search:range":
        await query.message.reply_text(
            "Выбери возраст:",
            reply_markup=age_range_keyboard(),
        )
        return

    if data == "search:again":
        with db() as conn:
            conn.execute(
                "DELETE FROM skips WHERE user_id = ?",
                (user_id,),
            )
            conn.commit()

        await show_candidate(
            query.message,
            user_id,
            context,
        )
        return

    # Показ конкретной анкеты
    if data.startswith("show:"):
        target_id = int(data.split(":")[1])
        profile = get_profile(target_id)

        if not profile:
            await query.message.reply_text(
                "Эта анкета больше недоступна."
            )
            return

        if profile[7]:
            await query.message.reply_photo(
                photo=profile[7],
                caption="📸 Фото анкеты",
            )

        keyboard = None

        if is_mutual(user_id, target_id):
            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "💬 Открыть Telegram",
                        url=get_mutual_link(target_id),
                    )
                ]
            ])

        await query.message.reply_text(
            profile_text(profile),
            parse_mode="HTML",
            reply_markup=keyboard,
        )
        return

    # Лайк или пропуск
    if data.startswith("vote:"):
        parts = data.split(":")
        action = parts[1]
        target_id = int(parts[2])

        if target_id == user_id:
            return

        target_profile = get_profile(target_id)

        if not target_profile:
            await query.message.reply_text(
                "Анкета больше недоступна."
            )
            return

        if action == "skip":
            with db() as conn:
                conn.execute("""
                    INSERT OR IGNORE INTO skips (
                        user_id, skipped_id
                    )
                    VALUES (?, ?)
                """, (user_id, target_id))
                conn.commit()

            await show_candidate(
                query.message,
                user_id,
                context,
            )
            return

        if action == "like":
            with db() as conn:
                conn.execute("""
                    INSERT OR IGNORE INTO likes (
                        user_id, liked_id
                    )
                    VALUES (?, ?)
                """, (user_id, target_id))
                conn.commit()

            if is_mutual(user_id, target_id):
                my_profile = get_profile(user_id)

                # Уведомление первому участнику.
                my_keyboard = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "💬 Открыть Telegram",
                            url=get_mutual_link(target_id),
                        )
                    ]
                ])

                await query.message.reply_text(
                    "💕 <b>У вас взаимная симпатия!</b>\n\n"
                    "Вы понравились друг другу ❤️",
                    parse_mode="HTML",
                    reply_markup=my_keyboard,
                )

                if target_profile[7]:
                    await query.message.reply_photo(
                        photo=target_profile[7],
                        caption="📸 Фото вашей симпатии",
                    )

                await query.message.reply_text(
                    profile_text(target_profile),
                    parse_mode="HTML",
                )

                # Уведомление второму участнику.
                try:
                    target_keyboard = InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton(
                                "💬 Открыть Telegram",
                                url=get_mutual_link(user_id),
                            )
                        ]
                    ])

                    await context.bot.send_message(
                        chat_id=target_id,
                        text=(
                            "💕 <b>У вас взаимная симпатия!</b>\n\n"
                            "Человек, которому ты понравился, "
                            "тоже поставил тебе лайк ❤️\n\n"
                            + profile_text(my_profile)
                        ),
                        parse_mode="HTML",
                        reply_markup=target_keyboard,
                    )

                    if my_profile[7]:
                        await context.bot.send_photo(
                            chat_id=target_id,
                            photo=my_profile[7],
                            caption="📸 Фото вашей симпатии",
                        )

                except Exception:
                    logger.exception(
                        "Ошибка уведомления о взаимной симпатии"
                    )

            else:
                await query.message.reply_text(
                    "❤️ Лайк отправлен!"
                )

            await show_candidate(
                query.message,
                user_id,
                context,
            )
            return


# ==========================================
# ЗАПУСК
# ==========================================

def main():
    if not TOKEN:
        raise RuntimeError(
            "Не найдена переменная BOT_TOKEN. "
            "Добавь её в Variables в Railway."
        )

    init_db()

    app = Application.builder().token(TOKEN).build()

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

    logger.info("DUO bot started")

    app.run_polling()


if __name__ == "__main__":
    main()
