"""
Long-Term Memory — SQLite-backed with BM25 text search.

Zero external dependencies beyond stdlib. Optionally upgrades to
vector search (FAISS/ChromaDB) on higher-tier hardware.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from pathlib import Path
from typing import Optional


class LongTermMemory:
    def __init__(self, db_path: str, max_entries: int = 100_000):
        self._db_path = db_path
        self._max_entries = max_entries
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()
        self._vector_index = None  # lazy

    def _init_schema(self):
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                category TEXT DEFAULT 'general',
                metadata TEXT DEFAULT '{}',
                created_at REAL NOT NULL,
                access_count INTEGER DEFAULT 0,
                last_accessed REAL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_memories_category ON memories(category);
            CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at);

            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
            USING fts5(text, category, content=memories, content_rowid=id);

            CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                INSERT INTO memories_fts(rowid, text, category)
                VALUES (new.id, new.text, new.category);
            END;
            CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                INSERT INTO memories_fts(memories_fts, rowid, text, category)
                VALUES ('delete', old.id, old.text, old.category);
            END;
        """)
        self._conn.commit()

    def store(self, text: str, category: str = "general", metadata: dict = None):
        self._conn.execute(
            "INSERT INTO memories (text, category, metadata, created_at) VALUES (?, ?, ?, ?)",
            (text, category, json.dumps(metadata or {}), time.time()),
        )
        self._conn.commit()
        self._enforce_limit()

    def search(self, query: str, limit: int = 5) -> list[dict]:
        """Full-text search with BM25 ranking."""
        # Sanitize query for FTS5
        safe_query = re.sub(r'[^\w\s]', ' ', query).strip()
        if not safe_query:
            return []

        # FTS5 search
        terms = safe_query.split()
        fts_query = " OR ".join(terms)

        try:
            rows = self._conn.execute("""
                SELECT m.id, m.text, m.category, m.metadata, m.created_at,
                       rank
                FROM memories_fts fts
                JOIN memories m ON m.id = fts.rowid
                WHERE memories_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (fts_query, limit)).fetchall()
        except sqlite3.OperationalError:
            # Fallback to LIKE search
            rows = self._conn.execute("""
                SELECT id, text, category, metadata, created_at, 0.0
                FROM memories
                WHERE text LIKE ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (f"%{safe_query[:50]}%", limit)).fetchall()

        results = []
        for row in rows:
            mid, text, cat, meta, ts, score = row
            # Update access stats
            self._conn.execute(
                "UPDATE memories SET access_count = access_count + 1, last_accessed = ? WHERE id = ?",
                (time.time(), mid),
            )
            results.append({
                "id": mid,
                "text": text,
                "category": cat,
                "metadata": json.loads(meta),
                "created_at": ts,
                "score": score,
            })
        if results:
            self._conn.commit()
        return results

    def get_by_category(self, category: str, limit: int = 20) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, text, category, metadata, created_at FROM memories WHERE category = ? ORDER BY created_at DESC LIMIT ?",
            (category, limit),
        ).fetchall()
        return [
            {"id": r[0], "text": r[1], "category": r[2], "metadata": json.loads(r[3]), "created_at": r[4]}
            for r in rows
        ]

    def _enforce_limit(self):
        count = self._conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        if count > self._max_entries:
            # Remove oldest, least-accessed entries
            excess = count - self._max_entries
            self._conn.execute("""
                DELETE FROM memories WHERE id IN (
                    SELECT id FROM memories
                    ORDER BY access_count ASC, created_at ASC
                    LIMIT ?
                )
            """, (excess,))
            self._conn.commit()

    def flush(self):
        self._conn.commit()

    def stats(self) -> dict:
        count = self._conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        cats = self._conn.execute(
            "SELECT category, COUNT(*) FROM memories GROUP BY category"
        ).fetchall()
        return {
            "total_entries": count,
            "categories": {r[0]: r[1] for r in cats},
            "db_path": self._db_path,
        }

    def close(self):
        self._conn.close()
