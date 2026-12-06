import os
import logging

from telegram import BotCommand
from telegram.ext import Application

import database
from handlers import register_handlers
from payments import register_payment_handlers
from vip_access import register_vip_expiry_job, notify_admin
import listing_flow

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)
# Telegram HTTP request URLs can contain the bot token; keep client logs quiet.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

TOKEN = os.getenv("BOT_TOKEN")


async def post_init(application):
    # Keep the Telegram command list synchronized with supported commands.
    await application.bot.set_my_commands([
        BotCommand("start", "Открыть главное меню"),
        BotCommand("profile", "Моя анкета"),
        BotCommand("search", "Смотреть анкеты"),
        BotCommand("likes", "Мои симпатии"),
        BotCommand("matches", "Взаимные симпатии"),
        BotCommand("premium", "Подписка VIP Lounge"),
        BotCommand("terms", "Условия подписки"),
        BotCommand("paysupport", "Поддержка по оплате"),
        BotCommand("listing", "Подать анкету на публикацию"),
        BotCommand("channelid", "Получить ID чата или канала"),
        BotCommand("giveaway_stats", "Статистика розыгрыша DUO (админ)"),
    ])


async def error_handler(update, context):
    error = context.error
    if error:
        logger.error(
            "Unhandled Telegram update error",
            exc_info=(type(error), error, error.__traceback__),
        )
    else:
        logger.error("Unhandled Telegram update error without exception details")
    try:
        user = update.effective_user if update else None
        user_label = str(user.id) if user else "unknown"
        await notify_admin(
            context.bot,
            "⚠️ Ошибка в работе бота. "
            f"Пользователь: {user_label}. "
            f"Тип: {type(error).__name__ if error else 'unknown'}. "
            f"Подробности: {str(error)[:700] if error else 'нет данных'}"
        )
    except Exception:
        logger.exception("Could not forward unhandled error to admin")


def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в переменных Railway")
    database.init_db()
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    register_handlers(app)
    register_payment_handlers(app)
    register_vip_expiry_job(app)
    if app.job_queue:
        app.job_queue.run_repeating(listing_flow.expire_publications, interval=3600, first=60, name="listing-expiry")
    app.add_error_handler(error_handler)
    logger.info("DUO ❤️ bot is starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
