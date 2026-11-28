
from telegram import (
    Update,
    LabeledPrice,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)

from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import database as db


# Настройки DUO Premium
PREMIUM_PRICE_STARS = 100
PREMIUM_DAYS = 30


async def premium_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user_id = update.effective_user.id

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "👑 Купить DUO Premium",
                callback_data="buy_premium"
            )
        ]
    ])

    if db.is_premium(user_id):
        expiry = db.get_premium_expiry(user_id)

        await update.message.reply_text(
            "❤️ У тебя уже активен DUO Premium!\n\n"
            f"Дата окончания: {expiry}",
            reply_markup=keyboard,
        )
        return

    await update.message.reply_text(
        "👑 DUO Premium\n\n"
        f"Стоимость: {PREMIUM_PRICE_STARS} ⭐\n"
        f"Срок действия: {PREMIUM_DAYS} дней\n\n"
        "Возможности Premium:\n"
        "❤️ Дополнительные возможности знакомств\n"
        "🔎 Расширенный поиск\n"
        "🔞 Доступ к режиму знакомств 18+ "
        "при активном Premium у обоих пользователей\n\n"
        "Режим 18+ доступен только совершеннолетним.\n"
        "Оплата производится через Telegram Stars.",
        reply_markup=keyboard,
    )


async def buy_premium(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id

    if db.is_premium(user_id):
        expiry = db.get_premium_expiry(user_id)

        await query.message.reply_text(
            "❤️ У тебя уже активен DUO Premium!\n"
            f"Дата окончания: {expiry}"
        )
        return

    await context.bot.send_invoice(
        chat_id=user_id,
        title="DUO Premium",
        description="Подписка DUO Premium на 30 дней",
        payload=f"duo_premium_30d:{user_id}",
        provider_token="",
        currency="XTR",
        prices=[
            LabeledPrice(
                label="DUO Premium — 30 дней",
                amount=PREMIUM_PRICE_STARS,
            )
        ],
        start_parameter="duo-premium",
    )


async def precheckout_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.pre_checkout_query

    expected_payload = (
        f"duo_premium_30d:{query.from_user.id}"
    )

    if (
        query.invoice_payload != expected_payload
        or query.currency != "XTR"
        or query.total_amount != PREMIUM_PRICE_STARS
    ):
        await query.answer(
            ok=False,
            error_message=(
                "Не удалось проверить счёт. "
                "Попробуй оформить оплату заново."
            ),
        )
        return

    await query.answer(ok=True)


async def successful_payment_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    payment = update.message.successful_payment
    user_id = update.effective_user.id

    expected_payload = (
        f"duo_premium_30d:{user_id}"
    )

    if (
        payment.invoice_payload != expected_payload
        or payment.currency != "XTR"
        or payment.total_amount != PREMIUM_PRICE_STARS
    ):
        await update.message.reply_text(
            "Не удалось подтвердить параметры платежа.\n"
            "Обратись в поддержку: /paysupport"
        )
        return

    activated = db.activate_premium(
        user_id=user_id,
        telegram_charge_id=payment.telegram_payment_charge_id,
        amount=payment.total_amount,
        currency=payment.currency,
    )

    if activated:
        expiry = db.get_premium_expiry(user_id)

        await update.message.reply_text(
            "🎉 Оплата прошла успешно!\n\n"
            "👑 DUO Premium активирован на 30 дней.\n"
            f"Дата окончания: {expiry}\n\n"
            "Спасибо, что поддерживаешь DUO! ❤️"
        )
    else:
        await update.message.reply_text(
            "Этот платёж уже был обработан.\n"
            "Если Premium не появился, напиши в поддержку: "
            "/paysupport"
        )


async def terms_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    await update.message.reply_text(
        "📜 Условия DUO Premium\n\n"
        "1. Premium действует 30 дней с момента активации.\n"
        "2. Стоимость указывается в Telegram Stars "
        "перед оплатой.\n"
        "3. Режим 18+ доступен только совершеннолетним "
        "пользователям с активным Premium у обеих сторон.\n"
        "4. Запрещены принуждение, шантаж и публикация "
        "интимных материалов без согласия.\n"
        "5. Для вопросов по оплате используй /paysupport.\n"
    )


async def paysupport_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    await update.message.reply_text(
        "💬 Поддержка DUO Premium\n\n"
        "Если возникла проблема с оплатой или подпиской, "
        "опиши её в сообщении администратору DUO."
    )


def register_payment_handlers(app: Application):
    app.add_handler(
        CommandHandler("premium", premium_command)
    )

    app.add_handler(
        CommandHandler("terms", terms_command)
    )

    app.add_handler(
        CommandHandler("paysupport", paysupport_command)
    )

    app.add_handler(
        CallbackQueryHandler(
            buy_premium,
            pattern="^buy_premium$",
        )
    )

    app.add_handler(
        PreCheckoutQueryHandler(precheckout_handler)
    )

    app.add_handler(
        MessageHandler(
            filters.SUCCESSFUL_PAYMENT,
            successful_payment_handler,
        )
    )
