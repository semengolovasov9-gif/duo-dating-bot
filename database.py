import os
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone

LEGACY_DB_NAME = os.getenv("DB_PATH", "duo.db")
DB_NAME = os.getenv("DUO_DB_PATH", "/data/duo.db" if Path("/data").exists() else LEGACY_DB_NAME)

def _migrate_legacy_database():
    if DB_NAME == LEGACY_DB_NAME or Path(DB_NAME).exists() or not Path(LEGACY_DB_NAME).exists():
        return
    Path(DB_NAME).parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(LEGACY_DB_NAME)
    destination = sqlite3.connect(DB_NAME)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()



def connect():
    Path(DB_NAME).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_NAME, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    _migrate_legacy_database()
    with connect() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '',
            age INTEGER NOT NULL DEFAULT 18, gender TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL DEFAULT '', seeking TEXT NOT NULL DEFAULT 'Все',
            purpose TEXT NOT NULL DEFAULT '', photo TEXT DEFAULT '', about TEXT DEFAULT '')""")
        conn.execute("""CREATE TABLE IF NOT EXISTS likes (
            user_id INTEGER NOT NULL, liked_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, liked_id))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS skips (
            user_id INTEGER NOT NULL, skipped_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, skipped_id))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS telegram_users (
            user_id INTEGER PRIMARY KEY, username TEXT DEFAULT '')""")
        conn.execute("""CREATE TABLE IF NOT EXISTS premium_subscriptions (
            user_id INTEGER PRIMARY KEY, expires_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS premium_payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            telegram_charge_id TEXT UNIQUE NOT NULL, amount INTEGER NOT NULL,
            currency TEXT NOT NULL, paid_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS vip_channel_entitlements (
            user_id INTEGER PRIMARY KEY, granted_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS reports (
            report_id INTEGER PRIMARY KEY AUTOINCREMENT,
            reporter_id INTEGER NOT NULL, target_id INTEGER NOT NULL,
            reason TEXT NOT NULL, details TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status, created_at)")
        conn.execute("""CREATE TABLE IF NOT EXISTS giveaway_entries (
            user_id INTEGER PRIMARY KEY, created_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS listing_drafts (
            user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, age INTEGER NOT NULL,
            city TEXT NOT NULL, gender TEXT NOT NULL, seeking TEXT NOT NULL,
            purpose TEXT NOT NULL, photo TEXT DEFAULT '', about TEXT NOT NULL,
            contact_ok INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS listing_orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            days INTEGER NOT NULL, amount INTEGER NOT NULL, currency TEXT DEFAULT 'XTR',
            telegram_charge_id TEXT UNIQUE, name TEXT NOT NULL, age INTEGER NOT NULL,
            city TEXT NOT NULL, gender TEXT NOT NULL, seeking TEXT NOT NULL,
            purpose TEXT NOT NULL, photo TEXT DEFAULT '', about TEXT NOT NULL,
            contact_ok INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'invoice_pending',
            channel_message_id INTEGER, created_at TEXT NOT NULL, expires_at TEXT,
            rejection_reason TEXT DEFAULT ''
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listing_orders_status ON listing_orders(status)")


def get_profile(user_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def save_profile(user_id, name, age, gender, city, seeking, purpose, photo="", about=""):
    with connect() as conn:
        conn.execute("""INSERT INTO profiles (user_id,name,age,gender,city,seeking,purpose,photo,about)
            VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            name=excluded.name, age=excluded.age, gender=excluded.gender, city=excluded.city,
            seeking=excluded.seeking, purpose=excluded.purpose, photo=excluded.photo, about=excluded.about""",
            (user_id,name,age,gender,city,seeking,purpose,photo,about))


def update_profile_field(user_id, field, value):
    allowed = {"name","age","gender","city","seeking","purpose","photo","about"}
    if field not in allowed:
        raise ValueError("Недопустимое поле анкеты")
    with connect() as conn:
        conn.execute(f"UPDATE profiles SET {field} = ? WHERE user_id = ?", (value,user_id))


def save_username(user_id, username):
    with connect() as conn:
        conn.execute("""INSERT INTO telegram_users(user_id,username) VALUES(?,?)
            ON CONFLICT(user_id) DO UPDATE SET username=excluded.username""", (user_id,username or ""))


def get_username(user_id):
    with connect() as conn:
        row=conn.execute("SELECT username FROM telegram_users WHERE user_id=?",(user_id,)).fetchone()
        return row["username"] if row else ""


def add_like(user_id, liked_id):
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO likes(user_id,liked_id) VALUES(?,?)",(user_id,liked_id))


def is_mutual_like(user_id, other_id):
    with connect() as conn:
        row=conn.execute("""SELECT 1 FROM likes WHERE user_id=? AND liked_id=?
            AND EXISTS(SELECT 1 FROM likes WHERE user_id=? AND liked_id=?)""",
            (user_id,other_id,other_id,user_id)).fetchone()
        return row is not None


def get_likes(user_id):
    with connect() as conn:
        rows=conn.execute("SELECT p.* FROM likes l JOIN profiles p ON p.user_id=l.user_id WHERE l.liked_id=? ORDER BY p.name",(user_id,)).fetchall()
        return [dict(row) for row in rows]


def get_matches(user_id):
    with connect() as conn:
        rows=conn.execute("""SELECT p.* FROM likes l JOIN profiles p ON p.user_id=l.liked_id
            JOIN likes mutual ON mutual.user_id=l.liked_id AND mutual.liked_id=l.user_id
            WHERE l.user_id=? ORDER BY p.name""",(user_id,)).fetchall()
        return [dict(row) for row in rows]


def add_skip(user_id, skipped_id):
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO skips(user_id,skipped_id) VALUES(?,?)",(user_id,skipped_id))


def reset_skips(user_id):
    with connect() as conn:
        conn.execute("DELETE FROM skips WHERE user_id=?",(user_id,))


def get_candidates(user_id, min_age, max_age, city=None, purpose=None):
    with connect() as conn:
        rows=conn.execute("""SELECT * FROM profiles WHERE user_id != ? AND age BETWEEN ? AND ?
            AND lower(trim(city)) = lower(trim(?))
            AND lower(trim(purpose)) = lower(trim(?))
            AND user_id NOT IN (SELECT liked_id FROM likes WHERE user_id=?)
            AND user_id NOT IN (SELECT skipped_id FROM skips WHERE user_id=?)
            ORDER BY user_id DESC""",(user_id,min_age,max_age,city or "",purpose or "",user_id,user_id)).fetchall()
        return [dict(row) for row in rows]


def is_premium(user_id):
    expiry = get_premium_expiry(user_id)
    if not expiry:
        return False
    expires_at = datetime.fromisoformat(expiry)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > datetime.now(timezone.utc)


def get_premium_expiry(user_id):
    with connect() as conn:
        row=conn.execute("SELECT expires_at FROM premium_subscriptions WHERE user_id=?",(user_id,)).fetchone()
        return row["expires_at"] if row else None


def has_vip_channel_entitlement(user_id):
    with connect() as conn:
        row = conn.execute("SELECT 1 FROM vip_channel_entitlements WHERE user_id=?", (user_id,)).fetchone()
        return row is not None


def activate_premium(user_id, telegram_charge_id, amount, currency):
    now=datetime.now(timezone.utc)
    with connect() as conn:
        exists=conn.execute("SELECT 1 FROM premium_payments WHERE telegram_charge_id=?",(telegram_charge_id,)).fetchone()
        if exists:
            return False
        row=conn.execute("SELECT expires_at FROM premium_subscriptions WHERE user_id=?",(user_id,)).fetchone()
        if row:
            current_expiry=datetime.fromisoformat(row["expires_at"])
            if current_expiry.tzinfo is None:
                current_expiry=current_expiry.replace(tzinfo=timezone.utc)
            start=max(now,current_expiry)
        else:
            start=now
        new_expiry=start+timedelta(days=30)
        conn.execute("INSERT INTO premium_payments(user_id,telegram_charge_id,amount,currency,paid_at) VALUES(?,?,?,?,?)",
            (user_id,telegram_charge_id,amount,currency,now.isoformat()))
        conn.execute("INSERT OR IGNORE INTO vip_channel_entitlements(user_id, granted_at) VALUES(?, ?)",
            (user_id, now.isoformat()))
        conn.execute("""INSERT INTO premium_subscriptions(user_id,expires_at) VALUES(?,?)
            ON CONFLICT(user_id) DO UPDATE SET expires_at=excluded.expires_at""",(user_id,new_expiry.isoformat()))
    return True


def save_report(reporter_id, target_id, reason, details=""):
    if reporter_id == target_id:
        raise ValueError("Нельзя пожаловаться на самого себя")
    with connect() as conn:
        cursor = conn.execute("""INSERT INTO reports(reporter_id,target_id,reason,details,created_at)
            VALUES(?,?,?,?,?)""",(reporter_id,target_id,reason,details or "",datetime.now(timezone.utc).isoformat()))
        return cursor.lastrowid


def update_report_status(report_id, status):
    if status not in ("new", "reviewed"):
        raise ValueError("Invalid report status")
    with connect() as conn:
        conn.execute("UPDATE reports SET status=? WHERE report_id=?", (status,report_id))


def get_report(report_id):
    with connect() as conn:
        row=conn.execute("SELECT * FROM reports WHERE report_id=?", (report_id,)).fetchone()
        return dict(row) if row else None


def delete_profile(user_id):
    """Delete the profile and matching/report data; keep paid publication and payment history."""
    with connect() as conn:
        conn.execute("DELETE FROM likes WHERE user_id=? OR liked_id=?", (user_id,user_id))
        conn.execute("DELETE FROM skips WHERE user_id=? OR skipped_id=?", (user_id,user_id))
        conn.execute("DELETE FROM reports WHERE reporter_id=? OR target_id=?", (user_id,user_id))
        conn.execute("DELETE FROM telegram_users WHERE user_id=?", (user_id,))
        conn.execute("DELETE FROM profiles WHERE user_id=?", (user_id,))


def add_giveaway_entry(user_id):
    """Add a participant once; the primary key prevents duplicate entries."""
    with connect() as conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO giveaway_entries(user_id, created_at) VALUES(?, ?)",
            (user_id, datetime.now(timezone.utc).isoformat()),
        )
        return cursor.rowcount == 1


def count_giveaway_entries():
    with connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS total FROM giveaway_entries").fetchone()
        return int(row["total"])
