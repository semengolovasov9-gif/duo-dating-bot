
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


# Настройки VIP Lounge
# ВРЕМЕННАЯ ПРОВЕРКА: 10 Telegram Stars за 30 дней. После теста вернуть 300.
PREMIUM_PRICE_STARS = 10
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
    context.user_data.clear()

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "💎 Купить DUO PREMIUM — 10 ⭐",
                callback_data="buy_premium",
            )
        ]
    ])

    if db.is_premium(user_id):
        expiry = db.get_premium_expiry(user_id)
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔗 Получить ссылки VIP Lounge", callback_data="vip_resend_invite")],
            [InlineKeyboardButton("➕ Продлить на 30 дней — 10 ⭐", callback_data="buy_premium")],
        ])
        await update.effective_message.reply_text(
            "❤️ У тебя уже активен VIP Lounge!\n\n"
            f"Дата окончания: {expiry}\n\n"
            "Можешь повторно получить ссылки на группу и канал или продлить подписку.",
            reply_markup=keyboard,
        )
        return

    if db.has_vip_channel_entitlement(user_id):
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔗 Получить ссылку на канал", callback_data="vip_resend_invite")],
            [InlineKeyboardButton("➕ Купить DUO PREMIUM — 10 ⭐", callback_data="buy_premium")],
        ])
        await update.effective_message.reply_text(
            "📸 Постоянный доступ в канал «VIP Lounge | Анкеты» у тебя сохранён.\n"
            "Доступ в группу VIP Lounge закончился вместе с подпиской.\n"
            "Публикация анкеты в канале оплачивается отдельно.",
            reply_markup=keyboard,
        )
        return

    await update.effective_message.reply_text(
        "👑 VIP Lounge\n\n"
        f"Стоимость: {PREMIUM_PRICE_STARS} ⭐\n"
        f"Срок действия: {PREMIUM_DAYS} дней\n\n"
        "DUO PREMIUM открывает доступ в закрытую группу VIP Lounge на 30 дней, а также постоянный доступ в канал «VIP Lounge | Анкеты». Публикация анкеты в канале оплачивается отдельно.\n\n"
        "Оплата производится через Telegram Stars.\n"
        "После оплаты бот пришлёт две ссылки: в группу на 30 дней и в канал без ограничения срока. Публикация анкеты в канале оплачивается отдельно. Подписка не продлевается автоматически.",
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
        "VIP Lounge: пользователь %s нажал кнопку покупки",
        user_id,
    )

    # Разрешаем продление действующей подписки: новый срок добавится к текущему.
    try:
        await context.bot.send_invoice(
            chat_id=user_id,
            title="VIP Lounge",
            description=(
                f"Подписка VIP Lounge на {PREMIUM_DAYS} дней"
            ),
            payload=make_premium_payload(user_id),
            provider_token="",
            currency="XTR",
            prices=[
                LabeledPrice(
                    label=f"VIP Lounge — {PREMIUM_DAYS} дней",
                    amount=PREMIUM_PRICE_STARS,
                )
            ],
            start_parameter="duo-premium",
        )

        logger.info(
            "VIP Lounge: счёт отправлен пользователю %s",
            user_id,
        )

    except TelegramError:
        logger.exception(
            "VIP Lounge: Telegram не смог отправить счёт пользователю %s",
            user_id,
        )

        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "Не удалось открыть оплату VIP Lounge.\n\n"
                "Попробуй ещё раз немного позже. "
                "Если проблема повторится, обратись в поддержку."
            ),
        )

    except Exception:
        logger.exception(
            "VIP Lounge: непредвиденная ошибка при отправке счёта, user_id=%s",
            user_id,
        )

        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "Произошла техническая ошибка при создании счёта. "
                "Попробуй позже."
            ),
        )


async def vip_resend_invite_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    if not query:
        return
    await query.answer()
    try:
        from vip_access import resend_vip_invite
        sent = await resend_vip_invite(context.bot, query.from_user.id)
        if sent:
            await query.message.reply_text("✅ Персональная ссылка отправлена тебе в личные сообщения.")
    except Exception:
        logger.exception("Could not resend VIP invite for user %s", query.from_user.id)
        await query.message.reply_text(
            "Не удалось создать приглашение. Попробуй позже или напиши в поддержку."
        )


async def precheckout_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.pre_checkout_query

    if not query:
        return

    if query.invoice_payload.startswith("duo_listing:"):
        import listing_flow
        ok, error_message = listing_flow.validate_precheckout(query)
        await query.answer(ok=ok, error_message=None if ok else error_message)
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
            "VIP Lounge: проверка платежа не пройдена, user_id=%s",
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
            "VIP Lounge: предварительная проверка платежа пройдена, user_id=%s",
            query.from_user.id,
        )

    except TelegramError:
        logger.exception(
            "VIP Lounge: ошибка подтверждения предварительного платежа"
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

    import listing_flow
    if await listing_flow.successful_payment(update, context):
        return

    expected_payload = make_premium_payload(user_id)

    if (
        payment.invoice_payload != expected_payload
        or payment.currency != "XTR"
        or payment.total_amount != PREMIUM_PRICE_STARS
    ):
        logger.error(
            "VIP Lounge: некорректные параметры успешного платежа, user_id=%s",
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
                "VIP Lounge: подписка активирована, user_id=%s",
                user_id,
            )

            await message.reply_text(
                "🎉 Оплата прошла успешно! VIP Lounge активирован на 30 дней."
            )
            try:
                from vip_access import send_vip_invites
                await send_vip_invites(context.bot, user_id, expiry)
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
                "VIP Lounge: повторно получен уже обработанный платёж, user_id=%s",
                user_id,
            )

            await message.reply_text(
                "Этот платёж уже был обработан.\n"
                "Если Premium не появился, обратись в поддержку: "
                "/paysupport"
            )

    except Exception:
        logger.exception(
            "VIP Lounge: ошибка активации подписки, user_id=%s",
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
        "📜 Условия VIP Lounge\n\n"
        "1. Подписка действует 30 дней после успешной оплаты.\n"
        "2. Стоимость указывается в Telegram Stars "
        "перед подтверждением покупки.\n"
        "3. Автоматического продления подписки нет.\n"
        "4. Повторная оплата продлевает срок действия подписки.\n"
        "5. Доступ в закрытую группу VIP Lounge выдаётся на 30 дней "
        "по персональной одноразовой ссылке.\n"
        "6. После окончания подписки доступ к группе отзывается.\n"
        "7. Доступ в канал «VIP Lounge | Анкеты» после покупки Premium постоянный. "
        "Публикация анкеты оплачивается отдельно.\n"
        "8. Запрещены принуждение, шантаж и публикация "
        "интимных материалов без согласия.\n"
        "9. По вопросам оплаты используй /paysupport."
    )


async def paysupport_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        from vip_access import notify_admin
        user = update.effective_user
        await notify_admin(
            context.bot,
            "🆘 Запрос в поддержку VIP Lounge. "
            f"Пользователь: {user.id if user else 'unknown'}."
        )
    except Exception:
        logger.exception("Could not notify admin about VIP support request")
    await update.effective_message.reply_text(
        "💬 Поддержка VIP Lounge\n\n"
        "Если возникла проблема с оплатой или подпиской, "
        "не оплачивай повторно.\n\n"
        "Если доступ не выдан после оплаты, не оплачивай повторно. "
        "Администратор получит уведомление и поможет восстановить доступ."
    )


def register_payment_handlers(app: Application):
    from vip_access import chatid_command
    app.add_handler(CommandHandler("chatid", chatid_command))
    app.add_handler(CommandHandler("channelid", chatid_command))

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
        CallbackQueryHandler(
            vip_resend_invite_callback,
            pattern=r"\Avip_resend_invite\Z",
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
        
