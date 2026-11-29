import logging
import os

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CallbackQueryHandler

import database as db

logger = logging.getLogger(__name__)

REPORT_REASONS = [
    "Оскорбления или агрессия",
    "Фейковая анкета",
    "Спам или реклама",
    "Неприемлемые фотографии",
    "Подозрительное поведение",
    "Другая причина",
]


def report_keyboard(target_id: int):
    buttons = [
        [InlineKeyboardButton(reason, callback_data=f"report:reason:{target_id}:{i}")]
        for i, reason in enumerate(REPORT_REASONS)
    ]
    buttons.append([InlineKeyboardButton("❌ Отмена", callback_data="report:cancel")])
    return InlineKeyboardMarkup(buttons)


def report_details_keyboard():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("❌ Отмена", callback_data="report:cancel")
    ]])


async def report_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.from_user:
        return
    await query.answer()
    data = query.data or ""

    if data == "report:cancel":
        for key in ("report_target", "report_reason", "report_waiting_details"):
            context.user_data.pop(key, None)
        await query.edit_message_text("Жалоба отменена.")
        return

    parts = data.split(":")
    if len(parts) == 3 and parts[1] == "mark" and parts[2].isdigit():
        admin_value = os.getenv("ADMIN_ID", "").strip()
        admin = int(admin_value) if admin_value.isdigit() else 0
        if query.from_user.id != admin or not admin:
            await query.edit_message_text("Доступ закрыт.")
            return
        report_id = int(parts[2])
        db.update_report_status(report_id, "reviewed")
        await query.edit_message_text(f"Жалоба #{report_id} отмечена рассмотренной.")
        return

    if len(parts) == 3 and parts[1] == "start" and parts[2].isdigit():
        target_id = int(parts[2])
        if target_id == query.from_user.id:
            await query.edit_message_text("Нельзя пожаловаться на собственную анкету.")
            return
        if not db.get_profile(target_id):
            await query.edit_message_text("Эта анкета больше недоступна.")
            return
        await query.edit_message_text(
            "🚩 Выбери причину жалобы:",
            reply_markup=report_keyboard(target_id),
        )
        return

    if len(parts) != 4 or parts[1] != "reason" or not parts[2].isdigit() or not parts[3].isdigit():
        return

    target_id = int(parts[2])
    reason_index = int(parts[3])
    if not 0 <= reason_index < len(REPORT_REASONS):
        return
    if target_id == query.from_user.id:
        await query.edit_message_text("Нельзя пожаловаться на собственную анкету.")
        return
    if not db.get_profile(target_id):
        await query.edit_message_text("Эта анкета больше недоступна.")
        return

    context.user_data["report_target"] = target_id
    context.user_data["report_reason"] = REPORT_REASONS[reason_index]
    context.user_data["report_waiting_details"] = True
    await query.edit_message_text(
        "⚠️ Причина: " + REPORT_REASONS[reason_index]
        + "\n\nНапиши подробности одним сообщением (до 1000 символов) "
          "или отправь «Пропустить».",
        reply_markup=report_details_keyboard(),
    )


async def handle_report_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.effective_message:
        return False
    if not context.user_data or not context.user_data.get("report_waiting_details"):
        return False

    message = update.effective_message
    if not message or message.text is None:
        await message.reply_text("Пожалуйста, отправь текст или нажми «Пропустить».")
        return True

    details = message.text.strip()
    if details == "❌ Отмена":
        for key in ("report_target", "report_reason", "report_waiting_details"):
            context.user_data.pop(key, None)
        await message.reply_text("Жалоба отменена.")
        return True

    if details == "Пропустить":
        details = ""
    if len(details) > 1000:
        await message.reply_text("Слишком длинное сообщение. Максимум 1000 символов.")
        return True

    reporter_id = update.effective_user.id
    target_id = context.user_data.get("report_target")
    reason = context.user_data.get("report_reason")
    if not target_id or not reason or target_id == reporter_id:
        for key in ("report_target", "report_reason", "report_waiting_details"):
            context.user_data.pop(key, None)
        await message.reply_text("Не удалось оформить жалобу. Начни заново.")
        return True

    try:
        report_id = db.save_report(reporter_id=reporter_id, target_id=target_id, reason=reason, details=details)
    except Exception:
        logger.exception("Не удалось сохранить жалобу")
        await message.reply_text("Не удалось сохранить жалобу. Попробуй позже.")
        return True

    for key in ("report_target", "report_reason", "report_waiting_details"):
        context.user_data.pop(key, None)
    admin = int(os.getenv("ADMIN_ID", "0") or 0)
    delivered = False
    if admin:
        target = db.get_profile(target_id) or {}
        admin_text = (
            f"🚩 Жалоба DUO #{report_id}\n"
            f"От: {reporter_id}\nНа пользователя: {target_id}\n"
            f"Причина: {reason}\nПодробности: {details or '—'}"
        )
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Рассмотрено", callback_data=f"report:mark:{report_id}")]])
        try:
            await context.bot.send_message(admin, admin_text, reply_markup=markup)
            delivered = True
        except Exception:
            logger.exception("Не удалось уведомить администратора о жалобе #%s", report_id)
    response = "✅ Жалоба сохранена и отправлена администратору." if delivered else "⚠️ Жалоба сохранена, но не удалось уведомить администратора. Повторно отправлять не нужно."
    await message.reply_text(response + " Спасибо, что помогаешь делать DUO безопаснее!")
    return True


def register_report_handlers(app, group=-1):
    app.add_handler(CallbackQueryHandler(report_callback, pattern=r"^report:"), group=group)
