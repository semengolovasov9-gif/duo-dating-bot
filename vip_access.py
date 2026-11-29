"""VIP Telegram group access tied to a 30-day Stars subscription."""
import logging
import os
import sqlite3
from datetime import datetime, timezone

from telegram.error import TelegramError

import database as db

logger = logging.getLogger(__name__)

VIP_GROUP_ID = os.getenv("VIP_GROUP_ID", "").strip()
VIP_CHANNEL_ID = os.getenv("LISTING_CHANNEL_ID", "").strip()
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()


def _group_id():
    if not VIP_GROUP_ID:
        raise RuntimeError("VIP_GROUP_ID is not configured")
    return int(VIP_GROUP_ID)


def _channel_id():
    if not VIP_CHANNEL_ID:
        raise RuntimeError("LISTING_CHANNEL_ID is not configured")
    return int(VIP_CHANNEL_ID)


def _admin_id():
    return int(ADMIN_ID) if ADMIN_ID.isdigit() else None


def _expiry_datetime(value):
    expiry = datetime.fromisoformat(value)
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return expiry


def init_vip_access():
    with db.connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vip_access_state (
                user_id INTEGER PRIMARY KEY,
                revoked_expiry TEXT
            )
        """)


async def send_vip_invite(bot, user_id: int, expiry_value: str):
    """Create a one-person invite which expires with the paid subscription."""
    expiry = _expiry_datetime(expiry_value)
    if expiry <= datetime.now(timezone.utc):
        raise ValueError("VIP subscription has already expired")

    invite = await bot.create_chat_invite_link(
        chat_id=_group_id(),
        name=f"VIP {user_id}",
        expire_date=expiry,
        member_limit=1,
    )
    await bot.send_message(
        chat_id=user_id,
        text=(
            "🎉 Оплата Telegram Stars прошла успешно!\n\n"
            "Твоя подписка VIP Lounge активна 30 дней. "
            "Вот персональная ссылка для входа в закрытую группу "
            "(она одноразовая и действует до окончания подписки):\n"
            f"{invite.invite_link}\n\n"
            f"Доступ действует до: {expiry.astimezone(timezone.utc):%d.%m.%Y %H:%M UTC}"
        ),
        disable_web_page_preview=True,
    )


async def send_vip_channel_invite(bot, user_id: int):
    """Send a one-person invite to the channel; entitlement does not expire."""
    if not db.has_vip_channel_entitlement(user_id):
        raise PermissionError("No permanent VIP channel entitlement")
    invite = await bot.create_chat_invite_link(
        chat_id=_channel_id(),
        name=f"DUO channel {user_id}",
        member_limit=1,
    )
    await bot.send_message(
        chat_id=user_id,
        text=(
            "📸 <b>VIP Lounge | Анкеты</b>\n"
            "Твой постоянный доступ в закрытый канал. "
            "Публикация собственной анкеты оплачивается отдельно.\n\n"
            f"{invite.invite_link}"
        ),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def send_vip_invites(bot, user_id: int, expiry_value: str):
    """Send the 30-day group invite and the permanent channel invite."""
    await send_vip_invite(bot, user_id, expiry_value)
    await send_vip_channel_invite(bot, user_id)


async def resend_vip_invite(bot, user_id: int):
    expiry_value = db.get_premium_expiry(user_id)
    if db.is_premium(user_id) and expiry_value:
        await send_vip_invites(bot, user_id, expiry_value)
        return True
    if db.has_vip_channel_entitlement(user_id):
        await send_vip_channel_invite(bot, user_id)
        return True
    await bot.send_message(
        chat_id=user_id,
        text="Активной VIP-подписки нет. Оформи DUO PREMIUM, чтобы получить доступ.",
    )
    return False


async def chatid_command(update, context):
    """Show the current chat ID only to the configured administrator."""
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return
    admin_id = _admin_id()
    if not admin_id or user.id != admin_id:
        await update.effective_message.reply_text("Эта команда доступна только администратору.")
        return
    await update.effective_message.reply_text(
        f"ID этого чата/канала: {chat.id}\n"
        "Скопируй число в VIP_GROUP_ID (для группы) или LISTING_CHANNEL_ID (для канала) в настройках хостинга."
    )


async def notify_admin(bot, text: str):
    admin_id = _admin_id()
    if not admin_id:
        logger.warning("ADMIN_ID is not configured; admin notification skipped")
        return
    try:
        await bot.send_message(chat_id=admin_id, text=text)
    except TelegramError:
        logger.exception("Could not send VIP notification to admin")


async def process_expired_vip_access(context):
    """Remove users whose paid period ended; retry removals that fail."""
    init_vip_access()
    try:
        group_id = _group_id()
    except (RuntimeError, ValueError):
        logger.error("VIP_GROUP_ID is missing or invalid; expiry cleanup skipped")
        return

    now = datetime.now(timezone.utc)
    with db.connect() as conn:
        rows = conn.execute("""
            SELECT s.user_id, s.expires_at
            FROM premium_subscriptions AS s
            LEFT JOIN vip_access_state AS v ON v.user_id = s.user_id
            WHERE s.expires_at <= ?
              AND (v.revoked_expiry IS NULL OR v.revoked_expiry != s.expires_at)
        """, (now.isoformat(),)).fetchall()

    for row in rows:
        user_id = int(row["user_id"])
        try:
            await context.bot.ban_chat_member(chat_id=group_id, user_id=user_id)
            await context.bot.unban_chat_member(
                chat_id=group_id,
                user_id=user_id,
                only_if_banned=True,
            )
            with db.connect() as conn:
                conn.execute("""
                    INSERT INTO vip_access_state(user_id, revoked_expiry)
                    VALUES(?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET revoked_expiry=excluded.revoked_expiry
                """, (user_id, row["expires_at"]))
            await notify_admin(
                context.bot,
                f"⏳ VIP-доступ завершён и отозван. Telegram ID: {user_id}",
            )
        except TelegramError:
            logger.exception("Could not revoke expired VIP access for user %s", user_id)


def register_vip_expiry_job(application):
    init_vip_access()
    if application.job_queue is None:
        raise RuntimeError(
            "JobQueue is unavailable. Install python-telegram-bot[job-queue]==21.10"
        )
    application.job_queue.run_repeating(
        process_expired_vip_access,
        interval=3600,
        first=10,
        name="vip-expiry-cleanup",
    )
