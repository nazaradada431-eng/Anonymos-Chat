import aiosqlite
from config import DB_PATH

CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    gender TEXT,
    age INTEGER,
    status TEXT DEFAULT 'new',       -- new | registered | searching | in_chat
    accepted_disclaimer INTEGER DEFAULT 0,
    current_dialog_id INTEGER
);

CREATE TABLE IF NOT EXISTS queue (
    user_id INTEGER PRIMARY KEY,
    gender TEXT,
    age INTEGER,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dialogs (
    dialog_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user1_id INTEGER,
    user2_id INTEGER,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ended_at TIMESTAMP,
    message_count INTEGER DEFAULT 0,
    flagged_for_review INTEGER DEFAULT 0,
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dialog_id INTEGER,
    sender_id INTEGER,
    content_type TEXT,   -- text, photo, video, video_note, voice, sticker...
    text_content TEXT,
    file_id TEXT,
    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dialog_id INTEGER NOT NULL,
    reporter_id INTEGER NOT NULL,
    reported_user_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    details TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'pending',
    UNIQUE(dialog_id, reporter_id)
);

CREATE TABLE IF NOT EXISTS bans (
    user_id INTEGER PRIMARY KEY,
    reason TEXT NOT NULL,
    banned_by INTEGER NOT NULL,
    banned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(CREATE_TABLES_SQL)
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return await cur.fetchone()


async def upsert_user(user_id: int, username: str | None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO users (user_id, username) VALUES (?, ?)
               ON CONFLICT(user_id) DO UPDATE SET username=excluded.username""",
            (user_id, username),
        )
        await db.commit()


async def is_banned(user_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT 1 FROM bans WHERE user_id = ?", (user_id,))
        return await cur.fetchone() is not None


async def ban_user(user_id: int, reason: str, banned_by: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO bans (user_id, reason, banned_by)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 reason = excluded.reason,
                 banned_by = excluded.banned_by,
                 banned_at = CURRENT_TIMESTAMP""",
            (user_id, reason[:300], banned_by),
        )
        await db.commit()


async def unban_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("DELETE FROM bans WHERE user_id = ?", (user_id,))
        await db.commit()
        return cur.rowcount > 0


async def set_gender(user_id: int, gender: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET gender = ? WHERE user_id = ?", (gender, user_id))
        await db.commit()


async def set_age(user_id: int, age: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET age = ?, status = 'registered' WHERE user_id = ?",
            (age, user_id),
        )
        await db.commit()


async def set_status(user_id: int, status: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET status = ? WHERE user_id = ?", (status, user_id))
        await db.commit()


async def set_current_dialog(user_id: int, dialog_id: int | None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET current_dialog_id = ? WHERE user_id = ?", (dialog_id, user_id)
        )
        await db.commit()


async def add_to_queue(user_id: int, gender: str, age: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO queue (user_id, gender, age) VALUES (?, ?, ?)",
            (user_id, gender, age),
        )
        await db.commit()


async def remove_from_queue(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM queue WHERE user_id = ?", (user_id,))
        await db.commit()


async def find_partner(exclude_user_id: int):
    """Берём любого другого человека из очереди (простой матчинг)."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT q.* FROM queue q
               LEFT JOIN bans b ON b.user_id = q.user_id
               WHERE q.user_id != ? AND b.user_id IS NULL
               ORDER BY q.joined_at ASC LIMIT 1""",
            (exclude_user_id,),
        )
        return await cur.fetchone()


async def enqueue_or_match(user_id: int, gender: str, age: int):
    """Atomically queue a user or match them, avoiding simultaneous-search races."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")

        cur = await db.execute(
            "SELECT status, current_dialog_id FROM users WHERE user_id = ?",
            (user_id,),
        )
        current = await cur.fetchone()
        if current and current[0] == "in_chat" and current[1]:
            await db.rollback()
            return "in_chat", None, None

        # Drop stale queue entries left behind by interrupted searches or bans.
        await db.execute(
            """DELETE FROM queue
               WHERE user_id IN (
                   SELECT user_id FROM users
                   WHERE status != 'searching' OR current_dialog_id IS NOT NULL
               ) OR user_id IN (SELECT user_id FROM bans)"""
        )

        cur = await db.execute(
            """SELECT q.user_id
               FROM queue q
               JOIN users u ON u.user_id = q.user_id
               LEFT JOIN bans b ON b.user_id = q.user_id
               WHERE q.user_id != ? AND u.status = 'searching'
                 AND u.current_dialog_id IS NULL AND b.user_id IS NULL
               ORDER BY q.joined_at ASC, q.user_id ASC
               LIMIT 1""",
            (user_id,),
        )
        partner = await cur.fetchone()

        if partner:
            partner_id = partner[0]
            cur = await db.execute(
                "INSERT INTO dialogs (user1_id, user2_id) VALUES (?, ?)",
                (user_id, partner_id),
            )
            dialog_id = cur.lastrowid
            await db.execute("DELETE FROM queue WHERE user_id IN (?, ?)", (user_id, partner_id))
            await db.execute(
                "UPDATE users SET status = 'in_chat', current_dialog_id = ? WHERE user_id IN (?, ?)",
                (dialog_id, user_id, partner_id),
            )
            await db.commit()
            return "matched", partner_id, dialog_id

        await db.execute(
            """INSERT INTO queue (user_id, gender, age, joined_at)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                 gender = excluded.gender, age = excluded.age,
                 joined_at = CURRENT_TIMESTAMP""",
            (user_id, gender, age),
        )
        await db.execute(
            "UPDATE users SET status = 'searching', current_dialog_id = NULL WHERE user_id = ?",
            (user_id,),
        )
        await db.commit()
        return "queued", None, None


async def create_dialog(user1_id: int, user2_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO dialogs (user1_id, user2_id) VALUES (?, ?)",
            (user1_id, user2_id),
        )
        await db.commit()
        return cur.lastrowid


async def get_dialog(dialog_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM dialogs WHERE dialog_id = ?", (dialog_id,))
        return await cur.fetchone()


async def end_dialog(dialog_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE dialogs SET is_active = 0, ended_at = CURRENT_TIMESTAMP WHERE dialog_id = ?",
            (dialog_id,),
        )
        await db.commit()


async def log_message(dialog_id: int, sender_id: int, content_type: str,
                       text_content: str | None, file_id: str | None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO messages (dialog_id, sender_id, content_type, text_content, file_id)
               VALUES (?, ?, ?, ?, ?)""",
            (dialog_id, sender_id, content_type, text_content, file_id),
        )
        await db.execute(
            "UPDATE dialogs SET message_count = message_count + 1 WHERE dialog_id = ?",
            (dialog_id,),
        )
        await db.commit()

        cur = await db.execute(
            "SELECT message_count, flagged_for_review FROM dialogs WHERE dialog_id = ?",
            (dialog_id,),
        )
        row = await cur.fetchone()
        return row  # (message_count, flagged_for_review)


async def mark_flagged(dialog_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE dialogs SET flagged_for_review = 1 WHERE dialog_id = ?", (dialog_id,)
        )
        await db.commit()


async def get_dialog_messages(dialog_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM messages WHERE dialog_id = ? ORDER BY sent_at ASC", (dialog_id,)
        )
        return await cur.fetchall()


async def get_dialog_message(dialog_id: int, message_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM messages WHERE dialog_id = ? AND id = ?",
            (dialog_id, message_id),
        )
        return await cur.fetchone()


async def get_active_dialogs(limit: int = 12):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT d.*,
                      u1.username AS user1_username, u1.age AS user1_age, u1.gender AS user1_gender,
                      u2.username AS user2_username, u2.age AS user2_age, u2.gender AS user2_gender
               FROM dialogs d
               LEFT JOIN users u1 ON u1.user_id = d.user1_id
               LEFT JOIN users u2 ON u2.user_id = d.user2_id
               WHERE d.is_active = 1
               ORDER BY d.started_at DESC LIMIT ?""",
            (limit,),
        )
        return await cur.fetchall()


async def get_all_dialogs(limit: int = 50):
    """Return recent active and ended dialogs with participant profiles."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT d.*,
                      u1.username AS user1_username, u1.age AS user1_age, u1.gender AS user1_gender,
                      u2.username AS user2_username, u2.age AS user2_age, u2.gender AS user2_gender
               FROM dialogs d
               LEFT JOIN users u1 ON u1.user_id = d.user1_id
               LEFT JOIN users u2 ON u2.user_id = d.user2_id
               ORDER BY d.started_at DESC, d.dialog_id DESC LIMIT ?""",
            (limit,),
        )
        return await cur.fetchall()


async def create_report(dialog_id: int, reporter_id: int, reported_user_id: int,
                        reason: str, details: str | None):
    """Create one report per reporter in each dialog; return (report_id, created)."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT OR IGNORE INTO reports
               (dialog_id, reporter_id, reported_user_id, reason, details)
               VALUES (?, ?, ?, ?, ?)""",
            (dialog_id, reporter_id, reported_user_id, reason, details),
        )
        await db.commit()
        if cur.rowcount:
            return cur.lastrowid, True
        cur = await db.execute(
            "SELECT report_id FROM reports WHERE dialog_id = ? AND reporter_id = ?",
            (dialog_id, reporter_id),
        )
        row = await cur.fetchone()
        return (row[0] if row else None), False


async def get_report(report_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM reports WHERE report_id = ?", (report_id,))
        return await cur.fetchone()


async def resolve_report(report_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE reports SET status = 'reviewed' WHERE report_id = ? AND status = 'pending'",
            (report_id,),
        )
        await db.commit()
        return cur.rowcount > 0


async def get_pending_reports(limit: int = 12):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT r.*,
                      reporter.username AS reporter_username,
                      reported.username AS reported_username
               FROM reports r
               LEFT JOIN users reporter ON reporter.user_id = r.reporter_id
               LEFT JOIN users reported ON reported.user_id = r.reported_user_id
               WHERE r.status = 'pending'
               ORDER BY r.created_at DESC LIMIT ?""",
            (limit,),
        )
        return await cur.fetchall()


async def get_banned_users(limit: int = 20):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT b.*, u.username
               FROM bans b LEFT JOIN users u ON u.user_id = b.user_id
               ORDER BY b.banned_at DESC LIMIT ?""",
            (limit,),
        )
        return await cur.fetchall()

