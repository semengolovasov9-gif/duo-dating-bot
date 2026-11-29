# VIP Lounge / DUO Dating Bot

Telegram dating bot with Telegram Stars payments and private VIP group access.

## Environment variables

- `BOT_TOKEN` — Telegram bot token.
- `ADMIN_ID` — numeric Telegram user ID for administrator notifications.
- `VIP_GROUP_ID` — numeric chat ID of the private VIP group (usually starts with `-100`).
- `DB_PATH` — SQLite file path on persistent storage (for example `/data/duo.db` when the host volume is mounted at `/data`).

The bot must be an administrator in the VIP group with permission to create invite links and restrict/ban members. Keep the group private and do not publish its invite link publicly.

## VIP subscription

- Price: 300 Telegram Stars (XTR).
- Duration: 30 days from successful payment.
- After Telegram confirms payment, the bot creates a personal single-use invite link expiring at the subscription end.
- A scheduled task checks expired subscriptions hourly and removes expired members.
- Payment is confirmed only by Telegram's successful-payment update. Screenshots and pre-checkout events do not grant access.

## Deployment notes

1. Set the environment variables above in the hosting service.
2. Attach a persistent volume and set `DB_PATH` to a file inside its mount point (for example `/data/duo.db`); otherwise user profiles and payment records may be lost on redeploy/restart.
3. Deploy the branch only after reviewing and testing it. Do not expose `BOT_TOKEN` in GitHub or chat.
