
import os
import logging

from telegram.ext import Application

import database
from handlers import register_handlers
from payments import register_payment_handlers


logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)

TOKEN = os.getenv("BOT_TOKEN")


def main():
    if not TOKEN:
        raise RuntimeError(
            "Не задан BOT_TOKEN в переменных Railway"
        )

    database.init_db()

    app = Application.builder().token(TOKEN).build()

    register_handlers(app)
    register_payment_handlers(app)

    logger.info("DUO ❤️ bot is starting...")

    app.run_polling()


if __name__ == "__main__":
    main()
    
