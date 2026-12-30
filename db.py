import datetime as _dt

import aiosqlite

from config import DB_PATH


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS giveaways (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                ends_at TEXT
            );
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                giveaway_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                username TEXT,
                full_name TEXT,
                joined_at TEXT NOT NULL,
                UNIQUE(giveaway_id, user_id),
                FOREIGN KEY(giveaway_id) REFERENCES giveaways(id) ON DELETE CASCADE
            );
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_entries_giveaway ON entries(giveaway_id);"
        )
        await db.commit()


async def create_giveaway(title: str, description: str, ends_at: str | None = None) -> int:
    created_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        cursor = await db.execute(
            """
            INSERT INTO giveaways (title, description, is_active, created_at, ends_at)
            VALUES (?, ?, 0, ?, ?)
            """,
            (title, description, created_at, ends_at),
        )
        await db.commit()
        return int(cursor.lastrowid)


async def set_active(giveaway_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.execute("UPDATE giveaways SET is_active = 0;")
        await db.execute(
            "UPDATE giveaways SET is_active = 1 WHERE id = ?;", (giveaway_id,)
        )
        await db.commit()


async def close_giveaway(giveaway_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.execute(
            "UPDATE giveaways SET is_active = 0 WHERE id = ?;", (giveaway_id,)
        )
        await db.commit()


async def get_giveaway(giveaway_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON;")
        async with db.execute(
            "SELECT * FROM giveaways WHERE id = ?;", (giveaway_id,)
        ) as cursor:
            return await cursor.fetchone()


async def get_active_giveaway():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON;")
        async with db.execute(
            "SELECT * FROM giveaways WHERE is_active = 1 ORDER BY id DESC LIMIT 1;"
        ) as cursor:
            return await cursor.fetchone()


async def list_giveaways():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON;")
        async with db.execute(
            """
            SELECT g.*, COUNT(e.id) AS entry_count
            FROM giveaways g
            LEFT JOIN entries e ON e.giveaway_id = g.id
            GROUP BY g.id
            ORDER BY g.id DESC;
            """
        ) as cursor:
            return await cursor.fetchall()


async def add_entry(giveaway_id: int, user_id: int, username: str, full_name: str) -> bool:
    joined_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        cursor = await db.execute(
            """
            INSERT OR IGNORE INTO entries (giveaway_id, user_id, username, full_name, joined_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            (giveaway_id, user_id, username, full_name, joined_at),
        )
        await db.commit()
        return cursor.rowcount == 1


async def count_entries(giveaway_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        async with db.execute(
            "SELECT COUNT(*) FROM entries WHERE giveaway_id = ?;", (giveaway_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else 0


async def pick_winner(giveaway_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON;")
        async with db.execute(
            """
            SELECT user_id, username, full_name
            FROM entries
            WHERE giveaway_id = ?
            ORDER BY RANDOM()
            LIMIT 1;
            """,
            (giveaway_id,),
        ) as cursor:
            return await cursor.fetchone()
