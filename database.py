
import sqlite3

DB_NAME = "duo.db"


def connect():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                user_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL DEFAULT '',
                age INTEGER NOT NULL DEFAULT 18,
                gender TEXT NOT NULL DEFAULT '',
                city TEXT NOT NULL DEFAULT '',
                seeking TEXT NOT NULL DEFAULT 'Все',
                purpose TEXT NOT NULL DEFAULT '',
                photo TEXT DEFAULT '',
                about TEXT DEFAULT ''
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS likes (
                user_id INTEGER NOT NULL,
                liked_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, liked_id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS skips (
                user_id INTEGER NOT NULL,
                skipped_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, skipped_id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT ''
            )
        """)

        # Таблица жалоб
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reporter_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                details TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'new',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def get_profile(user_id):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        return dict(row) if row else None


def save_profile(user_id, name, age, gender, city,
                 seeking, purpose, photo="", about=""):
    with connect() as conn:
        conn.execute("""
            INSERT INTO profiles (
                user_id, name, age, gender, city,
                seeking, purpose, photo, about
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                name=excluded.name,
                age=excluded.age,
                gender=excluded.gender,
                city=excluded.city,
                seeking=excluded.seeking,
                purpose=excluded.purpose,
                photo=excluded.photo,
                about=excluded.about
        """, (
            user_id, name, age, gender, city,
            seeking, purpose, photo, about
        ))


def update_profile_field(user_id, field, value):
    allowed = {
        "name", "age", "gender", "city",
        "seeking", "purpose", "photo", "about"
    }

    if field not in allowed:
        raise ValueError("Недопустимое поле анкеты")

    with connect() as conn:
        conn.execute(
            f"UPDATE profiles SET {field} = ? WHERE user_id = ?",
            (value, user_id)
        )


def save_username(user_id, username):
    with connect() as conn:
        conn.execute("""
            INSERT INTO telegram_users (user_id, username)
            VALUES (?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET username=excluded.username
        """, (user_id, username or ""))


def get_username(user_id):
    with connect() as conn:
        row = conn.execute("""
            SELECT username FROM telegram_users
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        return row["username"] if row else ""


def add_like(user_id, liked_id):
    with connect() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO likes (user_id, liked_id)
            VALUES (?, ?)
        """, (user_id, liked_id))


def is_mutual_like(user_id, other_id):
    with connect() as conn:
        row = conn.execute("""
            SELECT 1 FROM likes
            WHERE user_id = ? AND liked_id = ?
            AND EXISTS (
                SELECT 1 FROM likes
                WHERE user_id = ? AND liked_id = ?
            )
        """, (user_id, other_id, other_id, user_id)).fetchone()

        return row is not None


def get_likes(user_id):
    with connect() as conn:
        rows = conn.execute("""
            SELECT p.* FROM likes l
            JOIN profiles p ON p.user_id = l.user_id
            WHERE l.liked_id = ?
            ORDER BY p.name
        """, (user_id,)).fetchall()

        return [dict(row) for row in rows]


def get_matches(user_id):
    with connect() as conn:
        rows = conn.execute("""
            SELECT p.* FROM likes l
            JOIN profiles p ON p.user_id = l.liked_id
            JOIN likes mutual
                ON mutual.user_id = l.liked_id
                AND mutual.liked_id = l.user_id
            WHERE l.user_id = ?
            ORDER BY p.name
        """, (user_id,)).fetchall()

        return [dict(row) for row in rows]


def add_skip(user_id, skipped_id):
    with connect() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO skips (user_id, skipped_id)
            VALUES (?, ?)
        """, (user_id, skipped_id))


def reset_skips(user_id):
    with connect() as conn:
        conn.execute(
            "DELETE FROM skips WHERE user_id = ?",
            (user_id,)
        )


def get_candidates(user_id, min_age, max_age):
    with connect() as conn:
        rows = conn.execute("""
            SELECT * FROM profiles
            WHERE user_id != ?
            AND age BETWEEN ? AND ?
            AND user_id NOT IN (
                SELECT liked_id FROM likes
                WHERE user_id = ?
            )
            AND user_id NOT IN (
                SELECT skipped_id FROM skips
                WHERE user_id = ?
            )
            ORDER BY user_id DESC
        """, (
            user_id, min_age, max_age,
            user_id, user_id
        )).fetchall()

        return [dict(row) for row in rows]


# ---------------- ЖАЛОБЫ ----------------

def save_report(reporter_id, target_id, reason, details=""):
    with connect() as conn:
        conn.execute("""
            INSERT INTO reports (
                reporter_id,
                target_id,
                reason,
                details
            )
            VALUES (?, ?, ?, ?)
        """, (
            reporter_id,
            target_id,
            reason,
            details,
        ))
             
