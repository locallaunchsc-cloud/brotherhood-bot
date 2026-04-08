"""
database.py — SQLite layer for Brotherhood Bot
Tables:
  payments        — Stripe sessions + generated invite links
  verified_members — telegram_user_id → confirmed paid members
  unverified_queue — members who joined without a valid invite link
"""

import aiosqlite
from datetime import datetime, timezone


DB_PATH = "brotherhood.db"


class Database:
    def __init__(self, path: str = DB_PATH):
        self.path = path

    async def init(self):
        async with aiosqlite.connect(self.path) as db:
            await db.executescript("""
                CREATE TABLE IF NOT EXISTS payments (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    stripe_session  TEXT UNIQUE NOT NULL,
                    email           TEXT NOT NULL,
                    name            TEXT,
                    invite_link     TEXT UNIQUE NOT NULL,
                    used            INTEGER DEFAULT 0,
                    created_at      TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS verified_members (
                    telegram_user_id INTEGER PRIMARY KEY,
                    email            TEXT,
                    first_name       TEXT,
                    username         TEXT,
                    joined_at        TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS unverified_queue (
                    telegram_user_id INTEGER PRIMARY KEY,
                    username         TEXT,
                    first_name       TEXT,
                    joined_at        TEXT NOT NULL
                );
            """)
            await db.commit()

    # ── Payments ────────────────────────────────────────────────────────────────

    async def add_payment(self, session_id: str, email: str, name: str, invite_link: str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT OR IGNORE INTO payments
                    (stripe_session, email, name, invite_link, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, email, name, invite_link,
                 datetime.now(timezone.utc).isoformat()),
            )
            await db.commit()

    async def get_payment_by_invite(self, invite_link: str) -> dict | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM payments WHERE invite_link = ?", (invite_link,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def mark_invite_used(self, invite_link: str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE payments SET used = 1 WHERE invite_link = ?", (invite_link,)
            )
            await db.commit()

    # ── Verified Members ────────────────────────────────────────────────────────

    async def verify_member(self, telegram_user_id: int, email: str,
                             first_name: str = "", username: str = "",
                             joined_at: datetime = None):
        joined_at = joined_at or datetime.now(timezone.utc)
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO verified_members
                    (telegram_user_id, email, first_name, username, joined_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (telegram_user_id, email, first_name, username, joined_at.isoformat()),
            )
            # Remove from unverified queue if they were there
            await db.execute(
                "DELETE FROM unverified_queue WHERE telegram_user_id = ?",
                (telegram_user_id,),
            )
            await db.commit()

    async def is_verified(self, telegram_user_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT 1 FROM verified_members WHERE telegram_user_id = ?",
                (telegram_user_id,),
            ) as cursor:
                return await cursor.fetchone() is not None

    # ── Unverified Queue ────────────────────────────────────────────────────────

    async def add_unverified(self, telegram_user_id: int, username: str,
                              first_name: str, joined_at: datetime = None):
        joined_at = joined_at or datetime.now(timezone.utc)
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT OR IGNORE INTO unverified_queue
                    (telegram_user_id, username, first_name, joined_at)
                VALUES (?, ?, ?, ?)
                """,
                (telegram_user_id, username, first_name, joined_at.isoformat()),
            )
            await db.commit()

    async def get_unverified_before(self, cutoff: datetime) -> list[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM unverified_queue WHERE joined_at < ?",
                (cutoff.isoformat(),),
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]

    async def remove_unverified(self, telegram_user_id: int):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "DELETE FROM unverified_queue WHERE telegram_user_id = ?",
                (telegram_user_id,),
            )
            await db.commit()
