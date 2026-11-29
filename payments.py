
import logging

from telegram import (
    Update,
    LabeledPrice,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.error import TelegramError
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


logger = logging.getLogger(__name__)


# Настройки DUO Premium
# VIP Lounge: 300 Telegram Stars за 30 дней.
PREMIUM_PRICE_STARS = 300
PREMIUM_DAYS = 30

PREMIUM_PAYLOAD_PREFIX = "duo_premium_30d"


def make_premium_payload(user_id: int) -> str:
    return f"{PREMIUM_PAYLOAD_PREFIX}:{user_id}"


async def premium_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    user = update.effective_user

    if not user:
        return

    user_id = user.id

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "👑 Купить DUO Premium",
                callback_data="buy_premium",
            )
        ]
    ])

    if db.is_premium(user_id):
        expiry = db.get_premium_expiry(user_id)

        await update.effective_message.reply_text(
            "❤️ У тебя уже активен DUO Premium!\n\n"
            f"Дата окончания: {expiry}",
            reply_markup=keyboard,
        )
        return

    await update.effective_message.reply_text(
        "👑 DUO Premium\n\n"
        f"Стоимость: {PREMIUM_PRICE_STARS} ⭐\n"
        f"Срок действия: {PREMIUM_DAYS} дней\n\n"
        "Подписка даёт доступ в закрытую группу VIP Lounge на 30 дней.\n\n"
        "Оплата производится через Telegram Stars.\n"
        "Подписка не продлевается автоматически.",
        reply_markup=keyboard,
    )


async def buy_premium(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if not query:
        return

    await query.answer()

    user = query.from_user
    user_id = user.id

    logger.info(
        "DUO Premium: пользователь %s нажал кнопку покупки",
        user_id,
    )

    if db.is_premium(user_id):
        expiry = db.get_premium_expiry(user_id)

        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "❤️ У тебя уже активен DUO Premium!\n"
                f"Дата окончания: {expiry}"
            ),
        )
        return

    try:
        await context.bot.send_invoice(
            chat_id=user_id,
            title="DUO Premium",
            description=(
                f"Подписка DUO Premium на {PREMIUM_DAYS} дней"
            ),
            payload=make_premium_payload(user_id),
            provider_token="",
            currency="XTR",
            prices=[
                LabeledPrice(
                    label=f"DUO Premium — {PREMIUM_DAYS} дней",
                    amount=PREMIUM_PRICE_STARS,
                )
            ],
            start_parameter="duo-premium",
        )

        logger.info(
            "DUO Premium: счёт отправлен пользователю %s",
            user_id,
        )

    except TelegramError:
        logger.exception(
            "DUO Premium: Telegram не смог отправить счёт пользователю %s",
            user_id,
        )

        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "Не удалось открыть оплату DUO Premium.\n\n"
                "Попробуй ещё раз немного позже. "
                "Если проблема повторится, обратись в поддержку."
            ),
        )

    except Exception:
        logger.exception(
            "DUO Premium: непредвиденная ошибка при отправке счёта, user_id=%s",
            user_id,
        )

        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "Произошла техническая ошибка при создании счёта. "
                "Попробуй позже."
            ),
        )


async def precheckout_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.pre_checkout_query

    if not query:
        return

    expected_payload = make_premium_payload(
        query.from_user.id
    )

    if (
        query.invoice_payload != expected_payload
        or query.currency != "XTR"
        or query.total_amount != PREMIUM_PRICE_STARS
    ):
        logger.warning(
            "DUO Premium: проверка платежа не пройдена, user_id=%s",
            query.from_user.id,
        )

        await query.answer(
            ok=False,
            error_message=(
                "Не удалось проверить счёт. "
                "Оформи покупку заново."
            ),
        )
        return

    try:
        await query.answer(ok=True)

        logger.info(
            "DUO Premium: предварительная проверка платежа пройдена, user_id=%s",
            query.from_user.id,
        )

    except TelegramError:
        logger.exception(
            "DUO Premium: ошибка подтверждения предварительного платежа"
        )


async def successful_payment_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    user = update.effective_user

    if not message or not message.successful_payment or not user:
        return

    payment = message.successful_payment
    user_id = user.id

    expected_payload = make_premium_payload(user_id)

    if (
        payment.invoice_payload != expected_payload
        or payment.currency != "XTR"
        or payment.total_amount != PREMIUM_PRICE_STARS
    ):
        logger.error(
            "DUO Premium: некорректные параметры успешного платежа, user_id=%s",
            user_id,
        )

        await message.reply_text(
            "Не удалось проверить параметры платежа.\n"
            "Обратись в поддержку: /paysupport"
        )
        return

    try:
        activated = db.activate_premium(
            user_id=user_id,
            telegram_charge_id=payment.telegram_payment_charge_id,
            amount=payment.total_amount,
            currency=payment.currency,
        )

        if activated:
            expiry = db.get_premium_expiry(user_id)

            logger.info(
                "DUO Premium: подписка активирована, user_id=%s",
                user_id,
            )

            await message.reply_text(
                "🎉 Оплата прошла успешно! VIP Lounge активирован на 30 дней."
            )
            try:
                from vip_access import send_vip_invite
                await send_vip_invite(context.bot, user_id, expiry)
            except Exception:
                logger.exception("VIP invite could not be issued for user %s", user_id)
                try:
                    from vip_access import notify_admin
                    await notify_admin(
                        context.bot,
                        f"⚠️ Оплата VIP Lounge получена, но ссылку выдать не удалось. "
                        f"Пользователь: {user_id}. Проверь VIP_GROUP_ID и права бота."
                    )
                except Exception:
                    logger.exception("Could not notify admin about failed VIP invite")
                await message.reply_text(
                    "Оплата подтверждена, но не удалось автоматически выдать ссылку. "
                    "Я уже передал информацию администратору — повторно оплачивать не нужно."
                )

        else:
            logger.warning(
                "DUO Premium: повторно получен уже обработанный платёж, user_id=%s",
                user_id,
            )

            await message.reply_text(
                "Этот платёж уже был обработан.\n"
                "Если Premium не появился, обратись в поддержку: "
                "/paysupport"
            )

    except Exception:
        logger.exception(
            "DUO Premium: ошибка активации подписки, user_id=%s",
            user_id,
        )

        await message.reply_text(
            "Оплата получена, но возникла ошибка при активации Premium.\n"
            "Не оплачивай повторно. Обратись в поддержку: /paysupport"
        )


async def terms_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    await update.effective_message.reply_text(
        "📜 Условия DUO Premium\n\n"
        "1. Подписка действует 30 дней после успешной оплаты.\n"
        "2. Стоимость указывается в Telegram Stars "
        "перед подтверждением покупки.\n"
        "3. Автоматического продления подписки нет.\n"
        "4. Повторная оплата продлевает срок действия подписки.\n"
        "5. Режим знакомств 18+ пока находится в разработке "
        "и не является доступной функцией.\n"
        "6. Запрещены принуждение, шантаж и публикация "
        "интимных материалов без согласия.\n"
        "7. По вопросам оплаты используй /paysupport."
    )


async def paysupport_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    await update.effective_message.reply_text(
        "💬 Поддержка DUO Premium\n\n"
        "Если возникла проблема с оплатой или подпиской, "
        "не оплачивай повторно.\n\n"
        "Команда поддержки пока находится в настройке. "
        "Связь с администратором будет добавлена отдельно."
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

    # Группа -1 позволяет обработать кнопку покупки
    # раньше общих обработчиков callback в группе 0.
    app.add_handler(
        CallbackQueryHandler(
            buy_premium,
            pattern=r"\Abuy_premium\Z",
        ),
        group=-1,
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
        
