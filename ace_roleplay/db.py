"""SQLite persistence for the playbook store."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Sequence, Tuple
from uuid import uuid4

from .schema import Bullet, Section, ensure_tags, now_iso

BULLET_COLUMN_LIST = [
    'id',
    'section',
    'text',
    'tags',
    'helpful_count',
    'harmful_count',
    'examples',
    'last_used_at',
    'created_at',
    'updated_at',
]
BULLET_COLUMNS = ', '.join(BULLET_COLUMN_LIST)


def _configure_connection(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row


def init_db(conn: sqlite3.Connection) -> None:
    """Initialise schema and triggers."""

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS bullets (
            id TEXT PRIMARY KEY,
            section TEXT NOT NULL CHECK(section IN ('persona','tactics','continuity','antipatterns','user_prefs')),
            text TEXT NOT NULL,
            tags TEXT NOT NULL,
            helpful_count INTEGER NOT NULL DEFAULT 0,
            harmful_count INTEGER NOT NULL DEFAULT 0,
            examples TEXT,
            last_used_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS bullets_fts USING fts5(
            id UNINDEXED,
            text,
            tags,
            content='bullets',
            content_rowid='rowid'
        );

        CREATE TRIGGER IF NOT EXISTS bullets_ai AFTER INSERT ON bullets BEGIN
            INSERT INTO bullets_fts(rowid, id, text, tags)
            VALUES (new.rowid, new.id, new.text, new.tags);
        END;

        CREATE TRIGGER IF NOT EXISTS bullets_ad AFTER DELETE ON bullets BEGIN
            INSERT INTO bullets_fts(bullets_fts, rowid, id, text, tags)
            VALUES('delete', old.rowid, old.id, old.text, old.tags);
        END;

        CREATE TRIGGER IF NOT EXISTS bullets_au AFTER UPDATE ON bullets BEGIN
            INSERT INTO bullets_fts(bullets_fts, rowid, id, text, tags)
            VALUES('delete', old.rowid, old.id, old.text, old.tags);
            INSERT INTO bullets_fts(rowid, id, text, tags)
            VALUES (new.rowid, new.id, new.text, new.tags);
        END;

        CREATE INDEX IF NOT EXISTS idx_bullets_section ON bullets(section);
        CREATE INDEX IF NOT EXISTS idx_bullets_updated_at ON bullets(updated_at);
        """
    )
    conn.commit()


class PlaybookStore:
    """Persistence layer around the bullets table."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        _configure_connection(self.conn)
        init_db(self.conn)

    @contextmanager
    def _cursor(self) -> Iterator[sqlite3.Cursor]:
        cur = self.conn.cursor()
        try:
            yield cur
        finally:
            cur.close()

    def close(self) -> None:
        self.conn.close()

    # CRUD operations -----------------------------------------------------

    def add_bullet(
        self,
        section: Section,
        text: str,
        tags: Iterable[str],
        examples: Optional[Sequence[str]] = None,
    ) -> Bullet:
        bullet_id = str(uuid4())
        normalized_tags = ensure_tags(tags)
        timestamp = now_iso()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO bullets (
                    id, section, text, tags, helpful_count, harmful_count, examples,
                    last_used_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 0, 0, ?, NULL, ?, ?)
                """,
                (
                    bullet_id,
                    section.value,
                    text,
                    json.dumps(normalized_tags),
                    json.dumps(list(examples)) if examples else None,
                    timestamp,
                    timestamp,
                ),
            )
            self.conn.commit()
        return self.get_bullet(bullet_id)

    def get_bullet(self, bullet_id: str) -> Bullet:
        with self._cursor() as cur:
            cur.execute(f"SELECT {BULLET_COLUMNS} FROM bullets WHERE id = ?", (bullet_id,))
            row = cur.fetchone()
        if row is None:
            raise KeyError(f"Bullet {bullet_id} not found")
        return _row_to_bullet(row)

    def list_bullets(
        self,
        section: Optional[Section] = None,
        limit: Optional[int] = None,
        order_by_recent: bool = False,
    ) -> List[Bullet]:
        query = f"SELECT {BULLET_COLUMNS} FROM bullets"
        params: List[object] = []
        if section:
            query += " WHERE section = ?"
            params.append(section.value)
        query += " ORDER BY " + ("updated_at DESC" if order_by_recent else "created_at ASC, id ASC")
        if limit:
            query += " LIMIT ?"
            params.append(limit)
        with self._cursor() as cur:
            cur.execute(query, tuple(params))
            rows = cur.fetchall()
        return [_row_to_bullet(row) for row in rows]

    def refine_bullet(
        self,
        bullet_id: str,
        new_text: Optional[str] = None,
        new_tags: Optional[Iterable[str]] = None,
    ) -> Bullet:
        bullet = self.get_bullet(bullet_id)
        updated_text = new_text if new_text is not None else bullet.text
        updated_tags = ensure_tags(new_tags) if new_tags is not None else bullet.tags
        timestamp = now_iso()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE bullets SET text = ?, tags = ?, updated_at = ? WHERE id = ?
                """,
                (updated_text, json.dumps(updated_tags), timestamp, bullet_id),
            )
            self.conn.commit()
        return self.get_bullet(bullet_id)

    def mark_harmful(self, bullet_id: str, increment: int = 1) -> Bullet:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE bullets SET harmful_count = harmful_count + ?, updated_at = ? WHERE id = ?
                """,
                (increment, now_iso(), bullet_id),
            )
            self.conn.commit()
        return self.get_bullet(bullet_id)

    def bump_helpful(self, bullet_id: str, increment: int = 1) -> Bullet:
        timestamp = now_iso()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE bullets SET helpful_count = helpful_count + ?, updated_at = ?, last_used_at = ?
                WHERE id = ?
                """,
                (increment, timestamp, timestamp, bullet_id),
            )
            self.conn.commit()
        return self.get_bullet(bullet_id)

    def fetch_many(self, ids: Sequence[str]) -> List[Bullet]:
        if not ids:
            return []
        placeholders = ",".join(["?"] * len(ids))
        with self._cursor() as cur:
            cur.execute(
                f"SELECT {BULLET_COLUMNS} FROM bullets WHERE id IN ({placeholders})",
                tuple(ids),
            )
            rows = cur.fetchall()
        return [_row_to_bullet(row) for row in rows]

    def search(
        self,
        text: Optional[str] = None,
        tags: Optional[Iterable[str]] = None,
        section: Optional[Section] = None,
        limit: int = 20,
    ) -> List[Bullet]:
        normalized_tags = ensure_tags(tags or [])
        ranked: List[Tuple[float, Bullet]] = []
        column_sql = ', '.join(f"bullets.{col}" for col in BULLET_COLUMN_LIST)
        if text:
            sql = (
                f"SELECT {column_sql}, bm25(bullets_fts) AS rank "
                "FROM bullets JOIN bullets_fts ON bullets.rowid = bullets_fts.rowid "
                "WHERE bullets_fts MATCH ? ORDER BY rank ASC LIMIT ?"
            )
            with self._cursor() as cur:
                cur.execute(sql, (text, limit * 2))
                raw_rows = cur.fetchall()
        else:
            with self._cursor() as cur:
                cur.execute(f"SELECT {column_sql}, 0 as rank FROM bullets")
                raw_rows = cur.fetchall()
        for row in raw_rows:
            bullet = _row_to_bullet(row)
            if section and bullet.section != section:
                continue
            if normalized_tags and not set(normalized_tags).issubset(set(bullet.tags)):
                continue
            rank = float(row['rank']) if 'rank' in row.keys() else 0.0
            ranked.append((rank, bullet))
        ranked.sort(key=lambda item: (item[0], -item[1].helpful_count, item[1].updated_at, item[1].id))
        return [bullet for _, bullet in ranked[:limit]]

    def export_all(self) -> List[Bullet]:
        return self.list_bullets()


def _row_to_bullet(row: sqlite3.Row) -> Bullet:
    examples = json.loads(row["examples"]) if row["examples"] else None
    tags = json.loads(row["tags"])
    return Bullet(
        id=row["id"],
        section=Section(row["section"]),
        text=row["text"],
        tags=tags,
        helpful_count=row["helpful_count"],
        harmful_count=row["harmful_count"],
        examples=examples,
        last_used_at=row["last_used_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


__all__ = ["PlaybookStore", "init_db"]
