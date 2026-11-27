
import logging

from telegram import (
    Update,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    ContextTypes,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

import database as db

logger = logging.getLogger(__name__)

# Причины жалобы
REPORT_REASONS = [
    "Оскорбления или агрессия",
    "Фейковая анкета",
    "Спам или реклама",
    "Неприемлемые фотографии",
    "Подозрительное поведение",
    "Другая причина",
]


def report_keyboard(target_id):
    buttons = [
        [InlineKeyboardButton(
            reason,
            callback_data=f"report:reason:{target_id}:{i}",
        )]
        for i, reason in enumerate(REPORT_REASONS)
    ]

    buttons.append([
        InlineKeyboardButton(
            "❌ Отмена",
            callback_data="report:cancel",
        )
    ])

    return InlineKeyboardMarkup(buttons)


def register_report_handlers(app):
    app.add_handler(
        CallbackQueryHandler(
            report_callback,
            pattern=r"^report:",
        )
    )


async def report_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "report:cancel":
        context.user_data.pop("report_target", None)
        context.user_data.pop("report_reason", None)

        await query.edit_message_text("Жалоба отменена.")
        return

    parts = data.split(":")

    if len(parts) != 4 or parts[1] != "reason":
        return

    target_id = int(parts[2])
    reason_index = int(parts[3])

    if not 0 <= reason_index < len(REPORT_REASONS):
        return

    if target_id == query.from_user.id:
        await query.edit_message_text(
            "Нельзя пожаловаться на собственную анкету."
        )
        return

    context.user_data["report_target"] = target_id
    context.user_data["report_reason"] = REPORT_REASONS[reason_index]
    context.user_data["report_waiting_details"] = True

    await query.edit_message_text(
        "⚠️ Причина: "
        + REPORT_REASONS[reason_index]
        + "\n\nНапиши подробности жалобы одним сообщением "
        "(или отправь «Пропустить»)."
    )


async def handle_report_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("report_waiting_details"):
        return False

    details = update.message.text.strip()

    if details == "❌ Отмена":
        context.user_data.pop("report_target", None)
        context.user_data.pop("report_reason", None)
        context.user_data.pop("report_waiting_details", None)

        await update.message.reply_text("Жалоба отменена.")
        return True

    if details == "Пропустить":
        details = ""

    if len(details) > 1000:
        await update.message.reply_text(
            "Слишком длинное сообщение. Максимум 1000 символов."
        )
        return True

    reporter_id = update.effective_user.id
    target_id = context.user_data.get("report_target")
    reason = context.user_data.get("report_reason")

    if not target_id or not reason:
        context.user_data.pop("report_waiting_details", None)
        await update.message.reply_text(
            "Не удалось оформить жалобу. Попробуй ещё раз."
        )
        return True

    try:
        db.save_report(
            reporter_id=reporter_id,
            target_id=target_id,
            reason=reason,
            details=details,
        )
    except Exception:
        logger.exception("Не удалось сохранить жалобу")
        await update.message.reply_text(
            "Не удалось сохранить жалобу. Попробуй позже."
        )
        return True

    context.user_data.pop("report_target", None)
    context.user_data.pop("report_reason", None)
    context.user_data.pop("report_waiting_details", None)

    await update.message.reply_text(
        "✅ Жалоба отправлена. Спасибо, что помогаешь "
        "делать DUO безопаснее!"
    )
    return True
  
