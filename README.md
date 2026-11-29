# VIP Lounge / DUO Dating Bot

Telegram dating bot with Telegram Stars payments, moderated paid profile listings, and private VIP group access.

## Environment variables

- `BOT_TOKEN` — Telegram bot token.
- `ADMIN_ID` — numeric Telegram user ID for administrator notifications and moderation.
- `VIP_GROUP_ID` — numeric chat ID of the private VIP group (usually starts with `-100`).
- `LISTING_CHANNEL_ID` — numeric ID of the profile publication channel (bot must be admin with post permission).
- `DB_PATH` — SQLite file path on persistent storage (for example `/data/duo.db` when the host volume is mounted at `/data`).

Keep the VIP group private and do not publish its invite link publicly.

## VIP subscription

- Current temporary test price: 10 Telegram Stars.
- Duration: 30 days.
- After Telegram confirms payment, the bot creates a personal single-use invite link expiring at the subscription end.
- A scheduled task checks expired subscriptions hourly and removes expired members.
- Payment is confirmed only by Telegram's successful-payment update. Screenshots and pre-checkout events do not grant access.

## Paid profile listings

The user submits a profile through the bot's `📝 Подать анкету` menu or `/listing` command, then selects a listing duration and pays with Telegram Stars:

- 7 days: 60 Stars
- 14 days: 90 Stars
- 30 days: 120 Stars

After successful payment, the profile is sent to the administrator for moderation. The administrator can approve and publish to `LISTING_CHANNEL_ID` or reject; the bot attempts to refund Stars for rejected listings. Posts are deleted after the paid duration, with hourly expiry checks. Contact-link publication requires explicit opt-in in the form.

The bot must be an administrator in the publication channel with permission to post messages, and administrator in the VIP group with permission to create invite links and restrict/ban members.

## Deployment notes

1. Set the environment variables above in the hosting service. In particular, add `LISTING_CHANNEL_ID` before approving a listing.
2. Attach a persistent volume and set `DB_PATH` to a file inside its mount point (for example `/data/duo.db`); otherwise profiles and payment records may be lost on redeploy/restart.
3. Deploy the branch only after reviewing and testing it. Do not expose `BOT_TOKEN` in GitHub or chat.
