import csv
import io
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CommandHandler

import database as db

COMMUNITY_ID = os.getenv("DUO_COMMUNITY_ID", "@ghfjjgjkf").strip()
COMMUNITY_URL = "https://t.me/ghfjjgjkf"
CLOSE_AT = datetime(2026, 12, 31, 12, 0, tzinfo=ZoneInfo("Europe/Moscow"))
PRIZE_TEXT = "5 000 ₽"


def is_open():
    return datetime.now(ZoneInfo("Europe/Moscow")) < CLOSE_AT


async def is_community_member(bot, user_id):
    member = await bot.get_chat_member(chat_id=COMMUNITY_ID, user_id=user_id)
    if member.status in ("creator", "administrator", "member"):
        return True
    return member.status == "restricted" and bool(getattr(member, "is_member", False))


async def show_giveaway(update, context):
    message = update.effective_message
    user = update.effective_user
    if not user or not message:
        return
    if not is_open():
        await message.reply_text("🎁 Регистрация в розыгрыше завершена. Итоги объявим в прямом эфире Instagram.")
        return
    if not db.get_profile(user.id):
        await message.reply_text(
            "Чтобы участвовать в розыгрыше 5 000 ₽, сначала создай анкету DUO ❤️. "
            "После этого вступи в сообщество и снова открой раздел розыгрыша."
        )
        return
    try:
        joined = await is_community_member(context.bot, user.id)
    except Exception:
        await message.reply_text(
            "Не удалось проверить подписку на сообщество. Попробуй позже. "
            "Если ошибка повторяется, сообщи администратору DUO."
        )
        return
    if not joined:
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("💜 Вступить в сообщество DUO", url=COMMUNITY_URL)],
            [InlineKeyboardButton("🔄 Проверить подписку", callback_data="giveaway:join")],
        ])
        await message.reply_text(
            "Остался один шаг! Вступи в сообщество DUO, затем нажми «Проверить подписку».",
            reply_markup=keyboard,
        )
        return
    await register_participant(message, context.bot, user.id)


async def register_participant(message, bot, user_id):
    if not is_open():
        await message.reply_text("Регистрация в розыгрыше уже завершена.")
        return
    if not db.get_profile(user_id):
        await message.reply_text("Сначала создай анкету DUO ❤️.")
        return
    try:
        joined = await is_community_member(bot, user_id)
    except Exception:
        await message.reply_text("Сейчас не получилось проверить подписку. Попробуй ещё раз позже.")
        return
    if not joined:
        await message.reply_text(
            "Подписка пока не подтверждена. Вступи в сообщество и нажми «Проверить подписку».",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("💜 Вступить в сообщество DUO", url=COMMUNITY_URL)],
                [InlineKeyboardButton("🔄 Проверить подписку", callback_data="giveaway:join")],
            ]),
        )
        return
    created = db.add_giveaway_entry(user_id)
    count = db.count_giveaway_entries()
    if created:
        await message.reply_text(
            f"🎉 Ты участвуешь в розыгрыше {PRIZE_TEXT}!\n\n"
            f"Твой номер участника закреплён за Telegram ID. Повторная регистрация невозможна.\n"
            f"👥 Сейчас участников: {count}\n\n"
            "🏆 Победителя объявим 31 декабря 2026 года в 12:00 МСК "
            "в прямом эфире Instagram DUO. Удачи! 💜"
        )
    else:
        await message.reply_text(
            f"💜 Ты уже зарегистрирован(а) в розыгрыше!\n"
            f"👥 Сейчас участников: {count}\n"
            "Повторно регистрироваться не нужно."
        )


async def giveaway_callback(update, context):
    query = update.callback_query
    await query.answer()
    await register_participant(query.message, context.bot, query.from_user.id)


async def giveaway_stats(update, context):
    admin_value = os.getenv("ADMIN_ID", "").strip()
    if not admin_value.isdigit() or update.effective_user.id != int(admin_value):
        await update.effective_message.reply_text("Команда доступна только администратору.")
        return
    count = db.count_giveaway_entries()
    await update.effective_message.reply_text(
        f"🎁 Розыгрыш DUO — {PRIZE_TEXT}\n"
        f"Зарегистрировано участников: {count}\n"
        f"Статус: {'идёт регистрация' if is_open() else 'регистрация закрыта'}\n"
        "Срок: до 31.12.2026, 12:00 МСК."
    )


def register_giveaway_handlers(app):
    app.add_handler(CommandHandler("giveaway_stats", giveaway_stats))
