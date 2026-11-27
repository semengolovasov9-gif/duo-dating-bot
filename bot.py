
import os
import html
import sqlite3
import logging
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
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

# =========================
# НАСТРОЙКИ
# =========================

TOKEN = os.getenv("BOT_TOKEN")
DB = "duo.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

MENU = [
    ["❤️ Начать знакомства"],
    ["👤 Моя анкета", "🔎 Смотреть анкеты"],
    ["❤️ Мои симпатии", "💕 Взаимные симпатии"],
    ["ℹ️ Помощь"],
]

PURPOSES = [
    "❤️ Серьёзные отношения",
    "😊 Общение",
    "🤝 Дружба",
    "💬 Пока не определился",
]

EDIT_FIELDS = {
    "✏️ Имя": ("name", 1),
    "🎂 Возраст": ("age", 2),
    "⚧ Пол": ("gender", 3),
    "📍 Город": ("city", 4),
    "🔎 Кого ищу": ("seeking", 5),
    "🎯 Цель знакомства": ("purpose", 6),
    "📸 Фото": ("photo", 7),
    "📝 О себе": ("about", 8),
}

# =========================
# БАЗА ДАННЫХ
# =========================

def db():
    return sqlite3.connect(DB)


def init_db():
    con = db()
    cur = con.cursor()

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

    con.commit()
    con.close()


def get_profile(user_id):
    con = db()
    cur = con.cursor()
    cur.execute(
        "SELECT * FROM profiles WHERE user_id = ?",
        (user_id,),
    )
    result = cur.fetchone()
    con.close()
    return result


def save_profile(user_id, data):
    con = db()
    cur = con.cursor()
    cur.execute("""
        INSERT OR REPLACE INTO profiles
        (user_id, name, age, gender, city, seeking, purpose, photo, about)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (user_id, *data))
    con.commit()
    con.close()


def normalize_gender(value):
    value = str(value).strip().lower()
    if value in ("м", "мужчина", "мужской", "мужчин"):
        return "М"
    if value in ("ж", "женщина", "женский", "женщин"):
        return "Ж"
    return value


def normalize_seeking(value):
    value = str(value).strip().lower()
    if value in ("м", "мужчин", "мужчина"):
        return "М"
    if value in ("ж", "женщин", "женщина"):
        return "Ж"
    if value in ("все", "всех"):
        return "Все"
    return value


def gender_name(value):
    value = normalize_gender(value)
    return "Мужчина" if value == "М" else "Женщина" if value == "Ж" else str(value)


def get_likes(user_id):
    con = db()
    cur = con.cursor()
    cur.execute(
        "SELECT liked_id FROM likes WHERE user_id = ?",
        (user_id,),
    )
    result = [row[0] for row in cur.fetchall()]
    con.close()
    return result


# =========================
# КЛАВИАТУРЫ
# =========================

def menu_keyboard():
    return ReplyKeyboardMarkup(
        MENU,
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
    )


def seeking_keyboard():
    return ReplyKeyboardMarkup(
        [["М", "Ж", "Все"], ["❌ Отмена"]],
        resize_keyboard=True,
    )


def purpose_keyboard():
    return ReplyKeyboardMarkup(
        [[PURPOSES[0]], [PURPOSES[1], PURPOSES[2]], [PURPOSES[3]], ["❌ Отмена"]],
        resize_keyboard=True,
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
            ["⚧ Пол", "📍 Город"],
            ["🔎 Кого ищу", "🎯 Цель знакомства"],
            ["📸 Фото", "📝 О себе"],
            ["⬅️ Назад", "❌ Отмена"],
        ],
        resize_keyboard=True,
    )


def age_range_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["18–25", "26–35"],
            ["36–45", "46–60"],
            ["61–100"],
            ["✏️ Свой диапазон"],
            ["❌ Отмена"],
        ],
        resize_keyboard=True,
    )


# =========================
# ОТОБРАЖЕНИЕ АНКЕТ
# =========================

def profile_text(profile):
    name = html.escape(str(profile[1] or ""))
    age = html.escape(str(profile[2] or ""))
    gender = html.escape(gender_name(profile[3]))
    city = html.escape(str(profile[4] or ""))
    purpose = html.escape(str(profile[6] or ""))
    about = html.escape(str(profile[8] or ""))
    return (
        f"👤 <b>{name}, {age}</b>\n"
        f"⚧ Пол: {gender}\n"
        f"📍 Город: {city}\n"
        f"🎯 Цель: {purpose}\n\n"
        f"📝 <b>О себе:</b>\n{about or 'Пока ничего не указано.'}"
    )


async def send_own_profile(update, profile):
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(
            "✏️ Редактировать анкету",
            callback_data="edit:menu",
        )]
    ])

    if profile[7]:
        await update.message.reply_photo(
            photo=profile[7],
            caption="❤️ Твоя анкета в DUO",
        )

    await update.message.reply_text(
        profile_text(profile),
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def show_candidate(message, user_id, context):
    minimum = context.user_data.get("search_min_age", 18)
    maximum = context.user_data.get("search_max_age", 100)

    me = get_profile(user_id)
    if not me:
        await message.reply_text(
            "Сначала создай анкету через «❤️ Начать знакомства».",
            reply_markup=menu_keyboard(),
        )
        return

    con = db()
    cur = con.cursor()
    cur.execute("""
        SELECT p.* FROM profiles p
        WHERE p.user_id != ?
        AND p.age >= ? AND p.age <= ?
        AND p.user_id NOT IN (
            SELECT liked_id FROM likes WHERE user_id = ?
        )
        AND p.user_id NOT IN (
            SELECT skipped_id FROM skips WHERE user_id = ?
        )
        ORDER BY p.rowid DESC
    """, (user_id, minimum, maximum, user_id, user_id))

    candidates = cur.fetchall()
    con.close()

    my_seeking = normalize_seeking(me[5])
    filtered = []

    for person in candidates:
        their_gender = normalize_gender(person[3])
        if my_seeking != "Все" and their_gender != my_seeking:
            continue

        their_seeking = normalize_seeking(person[5])
        my_gender = normalize_gender(me[3])
        if their_seeking != "Все" and their_seeking != my_gender:
            continue

        filtered.append(person)

    if not filtered:
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "🔄 Посмотреть пропущенные снова",
                callback_data="search:again",
            )],
            [InlineKeyboardButton(
                "⚙️ Изменить возраст",
                callback_data="search:range",
            )],
        ])
        await message.reply_text(
            "🎉 Ты просмотрел все подходящие анкеты!\n\n"
            "Можешь посмотреть пропущенные анкеты ещё раз "
            "или выбрать другой возрастной диапазон.",
            reply_markup=keyboard,
        )
        return

    person = filtered[0]
    caption = profile_text(person)

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "❤️ Нравится",
                callback_data=f"vote:like:{person[0]}",
            ),
            InlineKeyboardButton(
                "➡️ Дальше",
                callback_data=f"vote:skip:{person[0]}",
            ),
        ]
    ])

    if person[7]:
        await message.reply_photo(
            photo=person[7],
            caption=caption,
            parse_mode="HTML",
            reply_markup=keyboard,
        )
    else:
        await message.reply_text(
            caption,
            parse_mode="HTML",
            reply_markup=keyboard,
        )


# =========================
# РЕГИСТРАЦИЯ
# =========================

async def start_registration(update, context):
    context.user_data.clear()
    context.user_data["step"] = "consent"
    await update.message.reply_text(
        "❤️ Давай создадим твою анкету DUO!\n\n"
        "Сервис предназначен только для пользователей от 18 лет.\n"
        "Подтверди, что тебе уже исполнилось 18 лет.",
        reply_markup=ReplyKeyboardMarkup(
            [["✅ Мне есть 18 лет"], ["❌ Отмена"]],
            resize_keyboard=True,
        ),
    )


async def finish_registration(update, context):
    data = context.user_data.get("reg_data", {})
    required = [
        "name", "age", "gender", "city",
        "seeking", "purpose", "photo", "about",
    ]

    if not all(key in data for key in required):
        await update.message.reply_text(
            "Не удалось завершить анкету. Начни регистрацию заново.",
            reply_markup=menu_keyboard(),
        )
        context.user_data.clear()
        return

    save_profile(
        update.effective_user.id,
        [
            data["name"],
            data["age"],
            data["gender"],
            data["city"],
            data["seeking"],
            data["purpose"],
            data["photo"],
            data["about"],
        ],
    )

    context.user_data.clear()
    await update.message.reply_text(
        "🎉 Твоя анкета DUO создана!\n"
        "Теперь можно смотреть анкеты и знакомиться.",
        reply_markup=menu_keyboard(),
    )


# =========================
# ВЫБОР ВОЗРАСТА ДЛЯ ПОИСКА
# =========================

async def start_age_selection(message, context):
    context.user_data["step"] = "age_range"
    await message.reply_text(
        "🎂 Выбери возраст людей, анкеты которых хочешь смотреть.\n"
        "Или нажми «✏️ Свой диапазон».",
        reply_markup=age_range_keyboard(),
    )


async def begin_custom_range(message, context):
    context.user_data["step"] = "range_min"
    await message.reply_text(
        "Введи минимальный возраст (от 18 до 100):",
        reply_markup=cancel_keyboard(),
    )


async def accept_age_range(message, context, minimum, maximum):
    if minimum < 18 or maximum > 100 or minimum > maximum:
        await message.reply_text(
            "Проверь диапазон. Минимальный возраст должен быть не меньше 18, "
            "максимальный — не больше 100, а минимум не должен превышать максимум."
        )
        return

    context.user_data["search_min_age"] = minimum
    context.user_data["search_max_age"] = maximum
    context.user_data.pop("step", None)

    # Новый диапазон — новый цикл просмотра пропущенных анкет.
    con = db()
    cur = con.cursor()
    cur.execute("DELETE FROM skips WHERE user_id = ?", (message.from_user.id,))
    con.commit()
    con.close()

    await message.reply_text(
        f"🔎 Ищем анкеты в возрасте от {minimum} до {maximum} лет.",
        reply_markup=menu_keyboard(),
    )
    await show_candidate(message, message.from_user.id, context)


# =========================
# РЕДАКТИРОВАНИЕ АНКЕТЫ
# =========================

async def show_edit_menu(message, context):
    context.user_data["step"] = "edit_menu"
    await message.reply_text(
        "✏️ Что хочешь изменить в своей анкете?",
        reply_markup=edit_keyboard(),
    )


async def ask_edit_value(message, context, field):
    context.user_data["edit_field"] = field
    context.user_data["step"] = "edit_value"

    prompts = {
        "name": ("Введи новое имя:", cancel_keyboard()),
        "age": ("Введи новый возраст от 18 до 100:", cancel_keyboard()),
        "gender": ("Выбери пол:", gender_keyboard()),
        "city": ("Введи новый город:", cancel_keyboard()),
        "seeking": ("Кого хочешь искать?", seeking_keyboard()),
        "purpose": ("Выбери цель знакомства:", purpose_keyboard()),
        "photo": ("Отправь новую фотографию или нажми «Удалить фото».", ReplyKeyboardMarkup(
            [["🗑 Удалить фото"], ["❌ Отмена"]],
            resize_keyboard=True,
        )),
        "about": ("Напиши новую информацию о себе:", cancel_keyboard()),
    }

    prompt, keyboard = prompts[field]
    await message.reply_text(prompt, reply_markup=keyboard)


async def save_edited_field(message, context):
    field = context.user_data.get("edit_field")
    profile = get_profile(message.from_user.id)

    if not profile or field not in dict(EDIT_FIELDS.values()):
        await message.reply_text("Не удалось найти анкету.", reply_markup=menu_keyboard())
        context.user_data.clear()
        return

    values = list(profile[1:])
    index = dict(EDIT_FIELDS.values())[field]

    value = message.text.strip() if message.text else ""

    if field == "name":
        if not value or len(value) > 50:
            await message.reply_text("Имя должно содержать от 1 до 50 символов.")
            return
        values[index - 1] = value

    elif field == "age":
        if not value.isdigit() or not 18 <= int(value) <= 100:
            await message.reply_text("Возраст должен быть числом от 18 до 100.")
            return
        values[index - 1] = int(value)

    elif field == "gender":
        if value not in ("М", "Ж"):
            await message.reply_text("Выбери М или Ж на панели.")
            return
        values[index - 1] = value

    elif field == "city":
        if not value or len(value) > 60:
            await message.reply_text("Укажи город (до 60 символов).")
            return
        values[index - 1] = value

    elif field == "seeking":
        if value not in ("М", "Ж", "Все"):
            await message.reply_text("Выбери М, Ж или Все на панели.")
            return
        values[index - 1] = value

    elif field == "purpose":
        if value not in PURPOSES:
            await message.reply_text("Выбери цель знакомства на панели.")
            return
        values[index - 1] = value

    elif field == "photo":
        if value == "🗑 Удалить фото":
            values[index - 1] = None
        else:
            await message.reply_text("Отправь фотографию или выбери удаление.")
            return

    elif field == "about":
        if len(value) > 500:
            await message.reply_text("Раздел «О себе» должен быть не длиннее 500 символов.")
            return
        values[index - 1] = value

    save_profile(message.from_user.id, values)
    context.user_data.pop("step", None)
    context.user_data.pop("edit_field", None)

    await message.reply_text(
        "✅ Изменения сохранены!",
        reply_markup=menu_keyboard(),
    )
    await message.reply_text(
        profile_text(get_profile(message.from_user.id)),
        parse_mode="HTML",
    )


# =========================
# КОМАНДЫ
# =========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    profile = get_profile(update.effective_user.id)

    if profile:
        await update.message.reply_text(
            "❤️ Добро пожаловать обратно в DUO!",
            reply_markup=menu_keyboard(),
        )
    else:
        await update.message.reply_text(
            "❤️ Добро пожаловать в DUO!\n"
            "Здесь можно найти общение, дружбу и серьёзные отношения.\n\n"
            "Сервис предназначен для пользователей от 18 лет.",
            reply_markup=menu_keyboard(),
        )


async def profile_command(update, context):
    profile = get_profile(update.effective_user.id)
    if not profile:
        await update.message.reply_text(
            "У тебя пока нет анкеты. Нажми «❤️ Начать знакомства».",
            reply_markup=menu_keyboard(),
        )
        return
    await send_own_profile(update, profile)


async def search_command(update, context):
    if not get_profile(update.effective_user.id):
        await update.message.reply_text(
            "Сначала создай анкету.",
            reply_markup=menu_keyboard(),
        )
        return
    await start_age_selection(update.message, context)


async def likes_command(update, context):
    con = db()
    cur = con.cursor()
    cur.execute("""
        SELECT p.* FROM likes l
        JOIN profiles p ON p.user_id = l.user_id
        WHERE l.liked_id = ?
    """, (update.effective_user.id,))
    people = cur.fetchall()
    con.close()

    if not people:
        await update.message.reply_text(
            "Пока никто не поставил тебе лайк ❤️",
            reply_markup=menu_keyboard(),
        )
        return

    await update.message.reply_text("❤️ Люди, которым понравилась твоя анкета:")
    for person in people:
        text = profile_text(person)
        if person[7]:
            await update.message.reply_photo(
                photo=person[7],
                caption=text,
                parse_mode="HTML",
            )
        else:
            await update.message.reply_text(text, parse_mode="HTML")


async def matches_command(update, context):
    con = db()
    cur = con.cursor()
    cur.execute("""
        SELECT p.* FROM likes a
        JOIN likes b
          ON a.liked_id = b.user_id
         AND b.liked_id = a.user_id
        JOIN profiles p ON p.user_id = a.liked_id
        WHERE a.user_id = ?
    """, (update.effective_user.id,))
    people = cur.fetchall()
    con.close()

    if not people:
        await update.message.reply_text(
            "💕 Взаимных симпатий пока нет. Продолжай знакомиться!",
            reply_markup=menu_keyboard(),
        )
        return

    await update.message.reply_text("💕 Ваши взаимные симпатии:")
    for person in people:
        text = profile_text(person)
        if person[7]:
            await update.message.reply_photo(
                photo=person[7],
                caption=text,
                parse_mode="HTML",
            )
        else:
            await update.message.reply_text(text, parse_mode="HTML")


async def help_command(update, context):
    await update.message.reply_text(
        "ℹ️ DUO — бот для знакомств пользователей от 18 лет.\n\n"
        "Создай анкету, выбери возраст и смотри анкеты других людей.\n"
        "Если симпатии взаимны, вы увидите друг друга в разделе "
        "«💕 Взаимные симпатии».",
        reply_markup=menu_keyboard(),
    )



# =========================
# ОБРАБОТКА ФОТО
# =========================

async def handle_photo(update, context):
    step = context.user_data.get("step")
    photo_id = update.message.photo[-1].file_id

    if step == "photo":
        context.user_data["reg_data"]["photo"] = photo_id
        context.user_data["step"] = "about"
        await update.message.reply_text(
            "📝 Напиши несколько слов о себе (до 500 символов):",
            reply_markup=cancel_keyboard(),
        )
        return

    if step == "edit_value" and context.user_data.get("edit_field") == "photo":
        profile = get_profile(update.effective_user.id)

        if not profile:
            await update.message.reply_text(
                "Анкета не найдена.",
                reply_markup=menu_keyboard(),
            )
            return

        values = list(profile[1:])
        values[6] = photo_id
        save_profile(update.effective_user.id, values)

        context.user_data.pop("step", None)
        context.user_data.pop("edit_field", None)

        await update.message.reply_text(
            "✅ Фотография обновлена!",
            reply_markup=menu_keyboard(),
        )
        return

    await update.message.reply_text(
        "Сейчас фотография не требуется. Используй кнопки меню.",
        reply_markup=menu_keyboard(),
    )


# =========================
# ОСНОВНАЯ ОБРАБОТКА ТЕКСТА
# =========================

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    text = (message.text or "").strip()
    user_id = update.effective_user.id
    step = context.user_data.get("step")

    if text == "❌ Отмена":
        context.user_data.clear()
        await message.reply_text(
            "Действие отменено.",
            reply_markup=menu_keyboard(),
        )
        return

    # Регистрация
    if step == "consent":
        if text != "✅ Мне есть 18 лет":
            await message.reply_text("Подтверди, что тебе есть 18 лет.")
            return

        context.user_data["reg_data"] = {}
        context.user_data["step"] = "name"
        await message.reply_text(
            "Как тебя зовут?",
            reply_markup=cancel_keyboard(),
        )
        return

    if step == "name":
        if not text or len(text) > 50:
            await message.reply_text(
                "Имя должно быть не длиннее 50 символов."
            )
            return

        context.user_data["reg_data"]["name"] = text
        context.user_data["step"] = "age"
        await message.reply_text(
            "Сколько тебе лет? Введи число от 18 до 100."
        )
        return

    if step == "age":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await message.reply_text(
                "Возраст должен быть числом от 18 до 100."
            )
            return

        context.user_data["reg_data"]["age"] = int(text)
        context.user_data["step"] = "gender"
        await message.reply_text(
            "Выбери свой пол:",
            reply_markup=gender_keyboard(),
        )
        return

    if step == "gender":
        if text not in ("М", "Ж"):
            await message.reply_text(
                "Выбери М или Ж на панели."
            )
            return

        context.user_data["reg_data"]["gender"] = text
        context.user_data["step"] = "city"
        await message.reply_text(
            "В каком городе ты живёшь?",
            reply_markup=cancel_keyboard(),
        )
        return

    if step == "city":
        if not text or len(text) > 60:
            await message.reply_text(
                "Название города должно быть до 60 символов."
            )
            return

        context.user_data["reg_data"]["city"] = text
        context.user_data["step"] = "seeking"
        await message.reply_text(
            "Кого ты хочешь искать?",
            reply_markup=seeking_keyboard(),
        )
        return

    if step == "seeking":
        if text not in ("М", "Ж", "Все"):
            await message.reply_text(
                "Выбери М, Ж или Все на панели."
            )
            return

        context.user_data["reg_data"]["seeking"] = text
        context.user_data["step"] = "purpose"
        await message.reply_text(
            "Какая цель знакомства?",
            reply_markup=purpose_keyboard(),
        )
        return

    if step == "purpose":
        if text not in PURPOSES:
            await message.reply_text(
                "Выбери один из вариантов на панели."
            )
            return

        context.user_data["reg_data"]["purpose"] = text
        context.user_data["step"] = "photo"
        context.user_data["reg_data"]["photo"] = None

        await message.reply_text(
            "📸 Отправь свою фотографию или нажми «⏭ Пропустить».",
            reply_markup=photo_keyboard(),
        )
        return

    if step == "photo":
        if text != "⏭ Пропустить":
            await message.reply_text(
                "Отправь фотографию или нажми «⏭ Пропустить»."
            )
            return

        context.user_data["reg_data"]["photo"] = None
        context.user_data["step"] = "about"

        await message.reply_text(
            "📝 Напиши несколько слов о себе (до 500 символов):",
            reply_markup=cancel_keyboard(),
        )
        return

    if step == "about":
        if len(text) > 500:
            await message.reply_text(
                "Текст должен быть не длиннее 500 символов."
            )
            return

        context.user_data["reg_data"]["about"] = text
        await finish_registration(update, context)
        return

    # Возрастной диапазон поиска
    if step == "age_range":
        ranges = {
            "18–25": (18, 25),
            "26–35": (26, 35),
            "36–45": (36, 45),
            "46–60": (46, 60),
            "61–100": (61, 100),
        }

        if text == "✏️ Свой диапазон":
            await begin_custom_range(message, context)
            return

        if text in ranges:
            await accept_age_range(
                message,
                context,
                *ranges[text],
            )
            return

        await message.reply_text(
            "Выбери диапазон на панели или свой диапазон."
        )
        return

    if step == "range_min":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await message.reply_text(
                "Введи число от 18 до 100."
            )
            return

        context.user_data["range_min"] = int(text)
        context.user_data["step"] = "range_max"

        await message.reply_text(
            "Теперь введи максимальный возраст от 18 до 100."
        )
        return

    if step == "range_max":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await message.reply_text(
                "Введи число от 18 до 100."
            )
            return

        minimum = context.user_data.get("range_min", 18)
        maximum = int(text)

        await accept_age_range(
            message,
            context,
            minimum,
            maximum,
        )
        return

    # Редактирование анкеты
    if step == "edit_menu":
        if text == "⬅️ Назад":
            context.user_data.clear()
            await message.reply_text(
                "Главное меню DUO.",
                reply_markup=menu_keyboard(),
            )
            return

        if text in EDIT_FIELDS:
            field = EDIT_FIELDS[text][0]
            await ask_edit_value(message, context, field)
            return

        await message.reply_text(
            "Выбери поле для изменения на панели."
        )
        return

    if step == "edit_value":
        await save_edited_field(message, context)
        return

    # Главное меню
    if text == "❤️ Начать знакомства":
        await start_registration(update, context)

    elif text == "👤 Моя анкета":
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
        await message.reply_text(
            "Выбери действие в меню DUO.",
            reply_markup=menu_keyboard(),
        )


# =========================
# INLINE-КНОПКИ
# =========================

async def callback_handler(update, context):
    query = update.callback_query
    await query.answer()

    data = query.data
    user_id = query.from_user.id

    # Редактирование анкеты
    if data == "edit:menu":
        if not get_profile(user_id):
            await query.message.reply_text(
                "Анкета не найдена.",
                reply_markup=menu_keyboard(),
            )
            return

        context.user_data["step"] = "edit_menu"

        await query.message.reply_text(
            "✏️ Что хочешь изменить в своей анкете?",
            reply_markup=edit_keyboard(),
        )
        return

    # Изменение возрастного диапазона
    if data == "search:range":
        await start_age_selection(query.message, context)
        return

    # Повторный просмотр пропущенных анкет
    if data == "search:again":
        con = db()
        cur = con.cursor()

        cur.execute(
            "DELETE FROM skips WHERE user_id = ?",
            (user_id,),
        )

        con.commit()
        con.close()

        await query.message.reply_text(
            "🔄 Показываю пропущенные анкеты ещё раз."
        )

        await show_candidate(
            query.message,
            user_id,
            context,
        )
        return

    # Лайк или пропуск анкеты
    if data.startswith("vote:"):
        parts = data.split(":")

        if len(parts) != 3:
            return

        action = parts[1]

        try:
            target_id = int(parts[2])
        except ValueError:
            return

        if target_id == user_id:
            return

        if action == "like":
            con = db()
            cur = con.cursor()

            cur.execute(
                """
                INSERT OR IGNORE INTO likes (user_id, liked_id)
                VALUES (?, ?)
                """,
                (user_id, target_id),
            )

            cur.execute(
                """
                SELECT 1 FROM likes
                WHERE user_id = ? AND liked_id = ?
                """,
                (target_id, user_id),
            )

            mutual = cur.fetchone() is not None

            con.commit()
            con.close()

            
if mutual:
    target_profile = get_profile(target_id)

    # Получаем Telegram username пользователя
    try:
        target_chat = await context.bot.get_chat(target_id)
        username = target_chat.username
    except Exception:
        username = None

    # Формируем ссылку на Telegram
    if username:
        telegram_url = f"https://t.me/{username}"
        button_text = "💬 Написать в Telegram"
    else:
        telegram_url = f"tg://user?id={target_id}"
        button_text = "👤 Открыть профиль в Telegram"

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                button_text,
                url=telegram_url,
            )
        ]
    ])

    if target_profile:
        await query.message.reply_text(
            "💕 <b>У вас взаимная симпатия!</b>\n\n"
            "Вы понравились друг другу ❤️\n"
            "Теперь можете познакомиться поближе!",
            parse_mode="HTML",
        )

        if target_profile[7]:
            await query.message.reply_photo(
                photo=target_profile[7],
                caption="💕 Ваш новый взаимный лайк!",
            )

        await query.message.reply_text(
            profile_text(target_profile),
            parse_mode="HTML",
            reply_markup=keyboard,
        )
    else:
        await query.message.reply_text(
            "💕 У вас взаимная симпатия!",
            reply_markup=keyboard,
        )

else:
    await query.message.reply_text(
        "❤️ Лайк отправлен!"
    )


        elif action == "skip":
            con = db()
            cur = con.cursor()

            cur.execute(
                """
                INSERT OR IGNORE INTO skips (user_id, skipped_id)
                VALUES (?, ?)
                """,
                (user_id, target_id),
            )

            con.commit()
            con.close()

        else:
            return

        await show_candidate(
            query.message,
            user_id,
            context,
        )


# =========================
# ЗАПУСК БОТА
# =========================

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

    app.add_handler(
        MessageHandler(
            filters.PHOTO,
            handle_photo,
        )
    )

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
