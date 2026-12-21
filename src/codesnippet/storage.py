"""SQLite storage backend for snippets and ServiceNow incidents."""

from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from typing import Any

from .models import Snippet, normalize_tags, utc_now_iso

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS snippets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    code TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT 'text',
    incident_number TEXT,
    category TEXT NOT NULL DEFAULT 'general',
    priority TEXT NOT NULL DEFAULT 'P3',
    tags TEXT NOT NULL DEFAULT '[]',
    servicenow_sys_id TEXT,
    source TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_snippets_incident_number
    ON snippets (incident_number);

CREATE INDEX IF NOT EXISTS idx_snippets_category
    ON snippets (category);

CREATE INDEX IF NOT EXISTS idx_snippets_servicenow_sys_id
    ON snippets (servicenow_sys_id);
"""

_UPDATABLE_FIELDS = {
    "title",
    "code",
    "description",
    "language",
    "incident_number",
    "category",
    "priority",
    "tags",
    "servicenow_sys_id",
    "source",
}


def default_db_path() -> Path:
    """Return the default SQLite database path."""
    override = os.environ.get("CODESNIPPET_DB", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".codesnippet" / "snippets.db"


class SnippetStore:
    """Persistent SQLite store for Snippet records."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path).expanduser() if db_path is not None else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.executescript(_SCHEMA_SQL)

    @staticmethod
    def _row_to_snippet(row: sqlite3.Row) -> Snippet:
        try:
            tags = json.loads(row["tags"] or "[]")
        except json.JSONDecodeError:
            tags = []
        return Snippet(
            id=int(row["id"]),
            title=row["title"],
            code=row["code"],
            description=row["description"],
            language=row["language"],
            incident_number=row["incident_number"],
            category=row["category"],
            priority=row["priority"],
            tags=tags,
            servicenow_sys_id=row["servicenow_sys_id"],
            source=row["source"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def add(self, snippet: Snippet) -> Snippet:
        """Insert a new snippet and return the persisted instance with ID."""
        now = utc_now_iso()
        created_at = snippet.created_at or now
        updated_at = snippet.updated_at or now
        tags_json = json.dumps(snippet.tags)

        with closing(self._connect()) as conn:
            with conn:
                cursor = conn.execute(
                    """
                    INSERT INTO snippets (
                        title, code, description, language, incident_number,
                        category, priority, tags, servicenow_sys_id, source,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snippet.title,
                        snippet.code,
                        snippet.description,
                        snippet.language,
                        snippet.incident_number,
                        snippet.category,
                        snippet.priority,
                        tags_json,
                        snippet.servicenow_sys_id,
                        snippet.source,
                        created_at,
                        updated_at,
                    ),
                )
                snippet_id = int(cursor.lastrowid)

        saved = self.get(snippet_id)
        assert saved is not None
        return saved

    def get(self, snippet_id: int) -> Snippet | None:
        """Fetch a snippet by numeric ID."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM snippets WHERE id = ?",
                (snippet_id,),
            ).fetchone()
        return self._row_to_snippet(row) if row is not None else None

    def get_by_incident(self, incident_number: str) -> Snippet | None:
        """Fetch a snippet by ServiceNow incident number (case-insensitive)."""
        cleaned = incident_number.strip()
        if not cleaned:
            return None
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT * FROM snippets
                WHERE LOWER(incident_number) = LOWER(?)
                ORDER BY updated_at DESC, id DESC
                LIMIT 1
                """,
                (cleaned,),
            ).fetchone()
        return self._row_to_snippet(row) if row is not None else None

    def get_by_sys_id(self, sys_id: str) -> Snippet | None:
        """Fetch a snippet by ServiceNow sys_id."""
        cleaned = sys_id.strip()
        if not cleaned:
            return None
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT * FROM snippets
                WHERE servicenow_sys_id = ?
                ORDER BY updated_at DESC, id DESC
                LIMIT 1
                """,
                (cleaned,),
            ).fetchone()
        return self._row_to_snippet(row) if row is not None else None

    def resolve(self, identifier: str) -> Snippet | None:
        """Resolve a snippet by numeric ID first, then by incident number."""
        cleaned = str(identifier).strip()
        if not cleaned:
            return None
        if cleaned.isdigit():
            by_id = self.get(int(cleaned))
            if by_id is not None:
                return by_id
        return self.get_by_incident(cleaned)

    def list(
        self,
        *,
        tag: str | None = None,
        category: str | None = None,
        language: str | None = None,
        priority: str | None = None,
        source: str | None = None,
        limit: int = 100,
    ) -> list[Snippet]:
        """List snippets filtered by optional metadata fields."""
        clauses: list[str] = []
        params: list[Any] = []

        if category:
            clauses.append("LOWER(category) = LOWER(?)")
            params.append(category.strip())
        if language:
            clauses.append("LOWER(language) = LOWER(?)")
            params.append(language.strip())
        if priority:
            clauses.append("UPPER(priority) = UPPER(?)")
            params.append(priority.strip())
        if source:
            clauses.append("LOWER(source) = LOWER(?)")
            params.append(source.strip())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM snippets {where_sql} ORDER BY updated_at DESC, id DESC"

        with closing(self._connect()) as conn:
            rows = conn.execute(sql, params).fetchall()

        results = [self._row_to_snippet(row) for row in rows]
        if tag:
            target_tag = tag.strip().lower()
            results = [s for s in results if target_tag in s.tags]

        if limit >= 0:
            return results[:limit]
        return results

    def search(self, query: str, limit: int = 50) -> list[Snippet]:
        """Case-insensitive token search ranked by relevance."""
        cleaned_query = query.strip().lower()
        if not cleaned_query:
            return self.list(limit=limit)

        tokens = [tok for tok in cleaned_query.split() if tok]
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT * FROM snippets").fetchall()

        scored: list[tuple[int, str, int, Snippet]] = []
        for row in rows:
            snippet = self._row_to_snippet(row)
            incident_l = (snippet.incident_number or "").lower()
            title_l = snippet.title.lower()
            category_l = snippet.category.lower()
            tags_l = " ".join(snippet.tags)
            desc_l = snippet.description.lower()
            code_l = snippet.code.lower()
            haystack = " ".join([incident_l, title_l, category_l, tags_l, desc_l, code_l])

            if not all(token in haystack for token in tokens):
                continue

            score = 0
            if incident_l and cleaned_query == incident_l:
                score += 100
            elif incident_l and cleaned_query in incident_l:
                score += 60

            if cleaned_query == title_l:
                score += 80
            elif cleaned_query in title_l:
                score += 40

            for token in tokens:
                if incident_l and token in incident_l:
                    score += 20
                if token in title_l:
                    score += 15
                if token in snippet.tags:
                    score += 14
                elif token in tags_l:
                    score += 10
                if token in category_l:
                    score += 8
                if token in desc_l:
                    score += 5
                if token in code_l:
                    score += 3

            scored.append((score, snippet.updated_at, snippet.id or 0, snippet))

        scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        matches = [item[3] for item in scored]
        if limit >= 0:
            return matches[:limit]
        return matches

    def update(self, snippet_id: int, **fields: Any) -> Snippet | None:
        """Update specific fields of a snippet and return the updated record."""
        existing = self.get(snippet_id)
        if existing is None:
            return None

        updates: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in _UPDATABLE_FIELDS:
                raise ValueError(f"Field '{key}' cannot be updated.")
            if key == "tags":
                updates["tags"] = json.dumps(normalize_tags(value))
            elif key == "language":
                updates["language"] = (str(value) if value is not None else "text").strip().lower() or "text"
            elif key == "category":
                updates["category"] = (str(value) if value is not None else "general").strip().lower() or "general"
            elif key == "priority":
                updates["priority"] = (str(value) if value is not None else "P3").strip().upper() or "P3"
            elif key == "source":
                updates["source"] = (str(value) if value is not None else "local").strip().lower() or "local"
            elif key in {"incident_number", "servicenow_sys_id"}:
                updates[key] = str(value).strip() or None if value is not None else None
            else:
                updates[key] = str(value) if value is not None else ""

        if not updates:
            return existing

        updates["updated_at"] = utc_now_iso()
        assignments = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [snippet_id]

        with closing(self._connect()) as conn:
            with conn:
                conn.execute(f"UPDATE snippets SET {assignments} WHERE id = ?", params)

        return self.get(snippet_id)

    def delete(self, snippet_id: int) -> bool:
        """Delete a snippet by ID. Returns True if a row was removed."""
        with closing(self._connect()) as conn:
            with conn:
                cursor = conn.execute("DELETE FROM snippets WHERE id = ?", (snippet_id,))
                return cursor.rowcount > 0

    def upsert_servicenow(self, snippet: Snippet) -> tuple[Snippet, bool]:
        """Insert or update a snippet matched by servicenow_sys_id or incident_number.

        Returns a tuple of (saved_snippet, created).
        """
        existing: Snippet | None = None
        if snippet.servicenow_sys_id:
            existing = self.get_by_sys_id(snippet.servicenow_sys_id)
        if existing is None and snippet.incident_number:
            existing = self.get_by_incident(snippet.incident_number)

        if existing is not None and existing.id is not None:
            merged_tags = normalize_tags(existing.tags + snippet.tags)
            updated = self.update(
                existing.id,
                title=snippet.title or existing.title,
                code=snippet.code or existing.code,
                description=snippet.description or existing.description,
                language=snippet.language or existing.language,
                incident_number=snippet.incident_number or existing.incident_number,
                category=snippet.category or existing.category,
                priority=snippet.priority or existing.priority,
                tags=merged_tags,
                servicenow_sys_id=snippet.servicenow_sys_id or existing.servicenow_sys_id,
                source=snippet.source or existing.source,
            )
            assert updated is not None
            return updated, False

        return self.add(snippet), True

    def stats(self) -> dict[str, Any]:
        """Return aggregate statistics for the snippet store."""
        snippets = self.list(limit=-1)
        by_source = Counter(s.source for s in snippets)
        by_category = Counter(s.category for s in snippets)
        by_priority = Counter(s.priority for s in snippets)
        tag_counts: Counter[str] = Counter()
        for snippet in snippets:
            tag_counts.update(snippet.tags)

        return {
            "total": len(snippets),
            "by_source": dict(sorted(by_source.items())),
            "by_category": dict(sorted(by_category.items())),
            "by_priority": dict(sorted(by_priority.items())),
            "top_tags": [
                {"tag": tag, "count": count}
                for tag, count in tag_counts.most_common(10)
            ],
        }
