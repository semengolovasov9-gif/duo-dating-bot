import os
import logging

from telegram.ext import Application

import database
from handlers import register_handlers
from payments import register_payment_handlers
from vip_access import register_vip_expiry_job

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("BOT_TOKEN")


async def post_init(application):
    # Hide Telegram command list; DUO reply-keyboard menu remains available.
    await application.bot.set_my_commands([])


def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в переменных Railway")
    database.init_db()
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    register_handlers(app)
    register_payment_handlers(app)
    register_vip_expiry_job(app)
    logger.info("DUO ❤️ bot is starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
