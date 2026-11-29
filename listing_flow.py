import os
import html
import logging
from datetime import datetime, timedelta, timezone

from telegram import (
    Update, LabeledPrice, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
)
from telegram.error import TelegramError
from telegram.ext import ContextTypes

import database as db

logger = logging.getLogger(__name__)

ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
CHANNEL_ID = os.getenv("LISTING_CHANNEL_ID", "").strip()
PRICES = {7: 60, 14: 90, 30: 120}
PAYLOAD_PREFIX = "duo_listing"

FORM_STEPS = ("name", "age", "city", "gender", "seeking", "purpose", "photo", "about", "contact_ok")


def ensure_tables():
    with db.connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS listing_drafts (
            user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, age INTEGER NOT NULL,
            city TEXT NOT NULL, gender TEXT NOT NULL, seeking TEXT NOT NULL,
            purpose TEXT NOT NULL, photo TEXT DEFAULT '', about TEXT NOT NULL,
            contact_ok INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS listing_orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            days INTEGER NOT NULL, amount INTEGER NOT NULL, currency TEXT DEFAULT 'XTR',
            telegram_charge_id TEXT UNIQUE, name TEXT NOT NULL, age INTEGER NOT NULL,
            city TEXT NOT NULL, gender TEXT NOT NULL, seeking TEXT NOT NULL,
            purpose TEXT NOT NULL, photo TEXT DEFAULT '', about TEXT NOT NULL,
            contact_ok INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'invoice_pending',
            channel_message_id INTEGER, created_at TEXT NOT NULL, expires_at TEXT,
            rejection_reason TEXT DEFAULT ''
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listing_orders_status ON listing_orders(status)")


def main_keyboard():
    return ReplyKeyboardMarkup([["📝 Подать анкету", "🔙 Главное меню"], ["❌ Отмена"]], resize_keyboard=True)


def cancel_listing(update, context):
    for key in ("listing_form_state", "listing_draft"):
        context.user_data.pop(key, None)


async def start_listing(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cancel_listing(update, context)
    context.user_data["listing_form_state"] = "name"
    await update.effective_message.reply_text(
        "📝 <b>Подача анкеты в VIP Lounge</b>\n\n"
        "Публикация доступна только совершеннолетним (18+). "
        "Сначала заполним анкету, затем выберешь срок размещения и оплатишь Stars. "
        "После оплаты анкета уйдёт администратору на проверку.\n\n"
        "Какое имя или псевдоним указать?",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup([["❌ Отмена"]], resize_keyboard=True),
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    state = context.user_data.get("listing_form_state")
    if not state:
        return False
    text = (update.effective_message.text or "").strip()
    if text == "❌ Отмена":
        cancel_listing(update, context)
        await update.effective_message.reply_text("Подача анкеты отменена.", reply_markup=ReplyKeyboardMarkup([["🔙 Главное меню"]], resize_keyboard=True))
        return True

    if state == "name":
        if not 2 <= len(text) <= 40:
            await update.effective_message.reply_text("Имя/псевдоним — от 2 до 40 символов.")
            return True
        context.user_data["listing_draft"] = {"name": text}
        context.user_data["listing_form_state"] = "age"
        await update.effective_message.reply_text("Сколько тебе лет? Введи число (18–100).")
    elif state == "age":
        if not text.isdigit() or not 18 <= int(text) <= 100:
            await update.effective_message.reply_text("Анкеты принимаются только от 18 лет. Укажи возраст от 18 до 100.")
            return True
        context.user_data["listing_draft"]["age"] = int(text)
        context.user_data["listing_form_state"] = "city"
        await update.effective_message.reply_text("В каком городе живёшь?")
    elif state == "city":
        if not 2 <= len(text) <= 60:
            await update.effective_message.reply_text("Укажи город (2–60 символов).")
            return True
        context.user_data["listing_draft"]["city"] = text
        context.user_data["listing_form_state"] = "gender"
        await update.effective_message.reply_text("Твой пол? Напиши М или Ж.", reply_markup=ReplyKeyboardMarkup([["М", "Ж"], ["❌ Отмена"]], resize_keyboard=True))
    elif state == "gender":
        if text not in ("М", "Ж"):
            await update.effective_message.reply_text("Выбери М или Ж.")
            return True
        context.user_data["listing_draft"]["gender"] = text
        context.user_data["listing_form_state"] = "seeking"
        await update.effective_message.reply_text("Кого ищешь? М, Ж или Все.", reply_markup=ReplyKeyboardMarkup([["М", "Ж", "Все"], ["❌ Отмена"]], resize_keyboard=True))
    elif state == "seeking":
        if text not in ("М", "Ж", "Все"):
            await update.effective_message.reply_text("Выбери М, Ж или Все.")
            return True
        context.user_data["listing_draft"]["seeking"] = text
        context.user_data["listing_form_state"] = "purpose"
        await update.effective_message.reply_text("Цель знакомства?", reply_markup=ReplyKeyboardMarkup([["❤️ Серьёзные отношения"], ["😊 Общение", "🤝 Дружба"], ["💬 Пока не определился"], ["❌ Отмена"]], resize_keyboard=True))
    elif state == "purpose":
        allowed = ("❤️ Серьёзные отношения", "😊 Общение", "🤝 Дружба", "💬 Пока не определился")
        if text not in allowed:
            await update.effective_message.reply_text("Выбери цель кнопкой.")
            return True
        context.user_data["listing_draft"]["purpose"] = text
        context.user_data["listing_form_state"] = "photo"
        await update.effective_message.reply_text("Отправь фото для анкеты или нажми «⏭ Пропустить».", reply_markup=ReplyKeyboardMarkup([["⏭ Пропустить"], ["❌ Отмена"]], resize_keyboard=True))
    elif state == "photo":
        if text != "⏭ Пропустить":
            await update.effective_message.reply_text("Отправь фото или нажми «⏭ Пропустить».")
            return True
        context.user_data["listing_draft"]["photo"] = ""
        context.user_data["listing_form_state"] = "about"
        await update.effective_message.reply_text("Напиши коротко о себе (до 500 символов).")
    elif state == "about":
        if len(text) > 500:
            await update.effective_message.reply_text("Описание максимум 500 символов.")
            return True
        context.user_data["listing_draft"]["about"] = text
        context.user_data["listing_form_state"] = "contact_ok"
        await update.effective_message.reply_text(
            "Разрешаешь добавить в публикацию кнопку, открывающую твой Telegram-профиль, чтобы заинтересованные могли написать тебе?\n\n"
            "Это добровольно. Если нет, в публикации не будет прямой ссылки на тебя.",
            reply_markup=ReplyKeyboardMarkup([["✅ Да, разрешаю"], ["❌ Нет"], ["❌ Отмена"]], resize_keyboard=True),
        )
    elif state == "contact_ok":
        if text not in ("✅ Да, разрешаю", "❌ Нет"):
            await update.effective_message.reply_text("Выбери «Да, разрешаю» или «Нет».")
            return True
        draft = context.user_data["listing_draft"]
        draft["contact_ok"] = 1 if text == "✅ Да, разрешаю" else 0
        save_draft(update.effective_user.id, draft)
        context.user_data.pop("listing_form_state", None)
        context.user_data.pop("listing_draft", None)
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("7 дней — 60 ⭐", callback_data="listing:package:7")],
            [InlineKeyboardButton("14 дней — 90 ⭐", callback_data="listing:package:14")],
            [InlineKeyboardButton("30 дней — 120 ⭐", callback_data="listing:package:30")],
        ])
        await update.effective_message.reply_text(
            "📋 Анкета заполнена и сохранена.\n\nВыбери срок публикации. После оплаты она поступит модератору, и только после одобрения появится в канале.",
            reply_markup=keyboard,
        )
    return True


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if context.user_data.get("listing_form_state") != "photo":
        return False
    draft = context.user_data.get("listing_draft")
    if not draft:
        return False
    draft["photo"] = update.effective_message.photo[-1].file_id
    context.user_data["listing_form_state"] = "about"
    await update.effective_message.reply_text("📸 Фото сохранено. Теперь напиши коротко о себе (до 500 символов).")
    return True


def save_draft(user_id, draft):
    now = datetime.now(timezone.utc).isoformat()
    with db.connect() as conn:
        conn.execute("""INSERT INTO listing_drafts(user_id,name,age,city,gender,seeking,purpose,photo,about,contact_ok,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            name=excluded.name,age=excluded.age,city=excluded.city,gender=excluded.gender,
            seeking=excluded.seeking,purpose=excluded.purpose,photo=excluded.photo,about=excluded.about,
            contact_ok=excluded.contact_ok,updated_at=excluded.updated_at""",
            (user_id,draft["name"],draft["age"],draft["city"],draft["gender"],draft["seeking"],draft["purpose"],draft.get("photo",""),draft["about"],draft.get("contact_ok",0),now))


async def package_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        days = int(query.data.rsplit(":", 1)[-1])
    except (TypeError, ValueError):
        return
    if days not in PRICES:
        await query.message.reply_text("Этот срок публикации недоступен.")
        return
    with db.connect() as conn:
        draft = conn.execute("SELECT * FROM listing_drafts WHERE user_id=?", (query.from_user.id,)).fetchone()
        if not draft:
            await query.message.reply_text("Анкета не найдена. Заполни её заново через «📝 Подать анкету».")
            return
        amount = PRICES[days]
        created = datetime.now(timezone.utc).isoformat()
        cursor = conn.execute("""INSERT INTO listing_orders(user_id,days,amount,name,age,city,gender,seeking,purpose,photo,about,contact_ok,status,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (query.from_user.id,days,amount,draft["name"],draft["age"],draft["city"],draft["gender"],draft["seeking"],draft["purpose"],draft["photo"],draft["about"],draft["contact_ok"],"invoice_pending",created))
        order_id = cursor.lastrowid
    payload = f"{PAYLOAD_PREFIX}:{query.from_user.id}:{order_id}:{days}"
    try:
        await context.bot.send_invoice(
            chat_id=query.from_user.id,
            title=f"Анкета VIP Lounge — {days} дней",
            description=f"Размещение анкеты в канале на {days} дней. После оплаты — модерация.",
            payload=payload,
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f"Публикация {days} дней", amount=amount)],
            start_parameter="duo-listing",
        )
    except TelegramError:
        logger.exception("Could not send listing invoice user=%s", query.from_user.id)
        with db.connect() as conn:
            conn.execute("UPDATE listing_orders SET status='invoice_error' WHERE order_id=?", (order_id,))
        await query.message.reply_text("Не получилось создать счёт. Попробуй ещё раз позже.")
        return


def validate_precheckout(query) -> tuple[bool, str]:
    payload = (query.invoice_payload or "").split(":")
    if len(payload) != 4 or payload[0] != PAYLOAD_PREFIX:
        return False, "Некорректный счёт."
    try:
        user_id, order_id, days = map(int, payload[1:])
    except ValueError:
        return False, "Некорректный счёт."
    if user_id != query.from_user.id:
        return False, "Счёт создан для другого пользователя."
    if days not in PRICES:
        return False, "Срок публикации не найден."
    with db.connect() as conn:
        order = conn.execute("SELECT status,amount,user_id,days FROM listing_orders WHERE order_id=?", (order_id,)).fetchone()
    if not order or order["user_id"] != user_id or order["days"] != days or order["amount"] != PRICES[days] or order["status"] != "invoice_pending" or query.currency != "XTR" or query.total_amount != PRICES[days]:
        return False, "Счёт устарел или не совпадает. Создай его заново."
    return True, ""


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    message = update.effective_message
    user = update.effective_user
    payment = message.successful_payment if message else None
    if not payment or not user or not payment.invoice_payload.startswith(PAYLOAD_PREFIX + ":"):
        return False
    payload = payment.invoice_payload.split(":")
    try:
        paid_user, order_id, days = map(int, payload[1:])
    except ValueError:
        await message.reply_text("Платёж получен, но данные заказа не распознаны. Напиши администратору /paysupport.")
        return True
    if paid_user != user.id or days not in PRICES or payment.currency != "XTR" or payment.total_amount != PRICES[days]:
        await message.reply_text("Платёж получен, но не удалось проверить заказ. Напиши /paysupport, повторно не оплачивай.")
        return True
    with db.connect() as conn:
        cursor = conn.execute("""UPDATE listing_orders SET status='paid_pending_review',telegram_charge_id=?
            WHERE order_id=? AND user_id=? AND status='invoice_pending' AND telegram_charge_id IS NULL""",
            (payment.telegram_payment_charge_id,order_id,user.id))
        changed = cursor.rowcount
        order = conn.execute("SELECT * FROM listing_orders WHERE order_id=?", (order_id,)).fetchone()
    if not changed:
        await message.reply_text("Этот платёж уже обработан или заказ не найден. Если анкета не отправлена на проверку, напиши /paysupport.")
        return True
    await message.reply_text("✅ Оплата получена! Анкета отправлена администратору на модерацию. После одобрения она появится в канале.")
    await notify_admin_order(context.bot, dict(order))
    return True


def format_order(order):
    sex = {"М": "Мужчина", "Ж": "Женщина"}.get(order["gender"], order["gender"])
    looking = {"М": "Мужчин", "Ж": "Женщин", "Все": "Всех"}.get(order["seeking"], order["seeking"])
    about = html.escape(order["about"] or "—")
    return (
        f"📝 <b>Анкета на модерацию #{order['order_id']}</b>\n"
        f"👤 <b>{html.escape(order['name'])}, {order['age']}</b>\n"
        f"📍 {html.escape(order['city'])}\n"
        f"Пол: {sex} · Ищет: {looking}\n"
        f"❤️ Цель: {html.escape(order['purpose'])}\n\n"
        f"О себе:\n{about}\n\n"
        f"📦 Публикация: {order['days']} дней · {order['amount']} ⭐\n"
        f"Контакт в публикации разрешён: {'Да' if order['contact_ok'] else 'Нет'}"
    )


async def notify_admin_order(bot, order):
    if not ADMIN_ID:
        logger.error("ADMIN_ID is not set; order %s awaiting moderation", order["order_id"])
        return
    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Одобрить и опубликовать", callback_data=f"listing:approve:{order['order_id']}")],
        [InlineKeyboardButton("❌ Отклонить и вернуть Stars", callback_data=f"listing:reject:{order['order_id']}")],
    ])
    text = format_order(order)
    try:
        if order.get("photo"):
            await bot.send_photo(ADMIN_ID, order["photo"], caption=text[:1020], parse_mode="HTML", reply_markup=buttons)
        else:
            await bot.send_message(ADMIN_ID, text[:4000], parse_mode="HTML", reply_markup=buttons)
    except TelegramError:
        logger.exception("Failed to deliver moderation card for listing order=%s", order["order_id"])


async def moderation_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.from_user.id != ADMIN_ID:
        await query.message.reply_text("Доступ к модерации закрыт.")
        return
    _, action, order_id_text = query.data.split(":")
    try:
        order_id = int(order_id_text)
    except ValueError:
        return
    with db.connect() as conn:
        order = conn.execute("SELECT * FROM listing_orders WHERE order_id=?", (order_id,)).fetchone()
    if not order or order["status"] != "paid_pending_review":
        await query.message.reply_text("Заказ не найден или уже обработан.")
        return
    order = dict(order)
    if action == "approve":
        if not CHANNEL_ID:
            await query.message.reply_text("Не задан LISTING_CHANNEL_ID в Railway. Публикация не выполнена.")
            return
        with db.connect() as conn:
            claimed = conn.execute("UPDATE listing_orders SET status='publishing' WHERE order_id=? AND status='paid_pending_review'", (order_id,)).rowcount
        if not claimed:
            await query.message.reply_text("Эта анкета уже обрабатывается.")
            return
        expiry = datetime.now(timezone.utc) + timedelta(days=order["days"])
        caption = (
            f"❤️ <b>{html.escape(order['name'])}, {order['age']}</b>\n"
            f"📍 {html.escape(order['city'])}\n"
            f"Пол: { {'М':'Мужчина','Ж':'Женщина'}.get(order['gender'],order['gender']) }\n"
            f"Ищет: { {'М':'Мужчин','Ж':'Женщин','Все':'Всех'}.get(order['seeking'],order['seeking']) }\n"
            f"Цель: {html.escape(order['purpose'])}\n\n"
            f"📝 {html.escape(order['about'] or '—')}\n\n"
            f"💎 VIP Lounge · Анкета #{order_id}"
        )
        contact_markup = None
        if order["contact_ok"]:
            contact_markup = InlineKeyboardMarkup([[InlineKeyboardButton("💌 Написать", url=f"tg://user?id={order['user_id']}")]])
        try:
            if order["photo"]:
                post = await context.bot.send_photo(CHANNEL_ID, order["photo"], caption=caption[:1020], parse_mode="HTML", reply_markup=contact_markup)
            else:
                post = await context.bot.send_message(CHANNEL_ID, caption if len(caption) < 4000 else caption[:3990], parse_mode="HTML", reply_markup=contact_markup)
        except TelegramError:
            logger.exception("Failed channel publication order=%s", order_id)
            with db.connect() as conn:
                conn.execute("UPDATE listing_orders SET status='paid_pending_review' WHERE order_id=? AND status='publishing'", (order_id,))
            await query.message.reply_text("Не удалось опубликовать. Проверь ID канала и права бота; заказ возвращён в очередь модерации.")
            return
        with db.connect() as conn:
            conn.execute("UPDATE listing_orders SET status='published',channel_message_id=?,expires_at=? WHERE order_id=? AND status='paid_pending_review'",
                (post.message_id,expiry.isoformat(),order_id))
        await query.message.reply_text(f"Анкета #{order_id} опубликована до {expiry.date().isoformat()}.")
        try:
            await context.bot.send_message(order["user_id"], "🎉 Твоя анкета одобрена и опубликована в канале VIP Lounge!")
        except TelegramError:
            pass
    elif action == "reject":
        with db.connect() as conn:
            conn.execute("UPDATE listing_orders SET status='rejected' WHERE order_id=? AND status='paid_pending_review'", (order_id,))
        refund_ok = False
        try:
            if order["telegram_charge_id"]:
                await context.bot.refund_star_payment(order["user_id"], order["telegram_charge_id"])
                refund_ok = True
        except TelegramError:
            logger.exception("Stars refund failed for listing order %s", order_id)
        note = "Stars возвращены автоматически." if refund_ok else "Не удалось выполнить автоматический возврат; проверь платёж вручную."
        await query.message.reply_text(f"Анкета #{order_id} отклонена. {note}")
        try:
            await context.bot.send_message(order["user_id"], f"Анкета не прошла модерацию. {note} Если возврат не пришёл, напиши /paysupport.")
        except TelegramError:
            pass
    else:
        await query.message.reply_text("Неизвестное действие.")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except TelegramError:
        pass


async def expire_publications(context: ContextTypes.DEFAULT_TYPE):
    if not CHANNEL_ID:
        return
    now = datetime.now(timezone.utc).isoformat()
    with db.connect() as conn:
        rows = conn.execute("SELECT order_id,channel_message_id FROM listing_orders WHERE status='published' AND expires_at<=? AND channel_message_id IS NOT NULL", (now,)).fetchall()
    for row in rows:
        try:
            await context.bot.delete_message(CHANNEL_ID, row["channel_message_id"])
        except TelegramError:
            logger.exception("Failed to delete expired listing post order=%s; will retry next run", row["order_id"])
            continue
        with db.connect() as conn:
            conn.execute("UPDATE listing_orders SET status='expired' WHERE order_id=? AND status='published'", (row["order_id"],))


def register_listing_callbacks(app):
    from telegram.ext import CallbackQueryHandler
    app.add_handler(CallbackQueryHandler(package_callback, pattern=r"\Alisting:package:(7|14|30)\Z"), group=-1)
    app.add_handler(CallbackQueryHandler(moderation_callback, pattern=r"\Alisting:(approve|reject):\d+\Z"), group=-1)
