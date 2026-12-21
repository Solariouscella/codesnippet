"""Core data model for snippets and ServiceNow incident records."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def normalize_tags(tags: Iterable[str] | str | None) -> list[str]:
    """Normalize tags to lowercase, trimmed, deduplicated, order-preserving."""
    if tags is None:
        return []
    raw_items: Iterable[str]
    if isinstance(tags, str):
        raw_items = tags.split(",")
    else:
        raw_items = tags

    seen: set[str] = set()
    normalized: list[str] = []
    for item in raw_items:
        tag = str(item).strip().lower()
        if tag and tag not in seen:
            seen.add(tag)
            normalized.append(tag)
    return normalized


@dataclass
class Snippet:
    """Represents a stored code snippet or synced ServiceNow incident."""

    id: int | None = None
    title: str = ""
    code: str = ""
    description: str = ""
    language: str = "text"
    incident_number: str | None = None
    category: str = "general"
    priority: str = "P3"
    tags: list[str] = field(default_factory=list)
    servicenow_sys_id: str | None = None
    source: str = "local"
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.tags = normalize_tags(self.tags)
        if self.incident_number is not None:
            cleaned = self.incident_number.strip()
            self.incident_number = cleaned or None
        if self.servicenow_sys_id is not None:
            cleaned = self.servicenow_sys_id.strip()
            self.servicenow_sys_id = cleaned or None
        self.language = (self.language or "text").strip().lower()
        self.category = (self.category or "general").strip().lower()
        self.priority = (self.priority or "P3").strip().upper()
        self.source = (self.source or "local").strip().lower()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the snippet to a plain JSON-compatible dictionary."""
        return {
            "id": self.id,
            "title": self.title,
            "code": self.code,
            "description": self.description,
            "language": self.language,
            "incident_number": self.incident_number,
            "category": self.category,
            "priority": self.priority,
            "tags": list(self.tags),
            "servicenow_sys_id": self.servicenow_sys_id,
            "source": self.source,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Snippet:
        """Construct a Snippet from a dictionary."""
        if not isinstance(data, dict):
            raise ValueError("Snippet entry must be a JSON object.")
        raw_id = data.get("id")
        snippet_id = int(raw_id) if raw_id is not None else None
        raw_tags = data.get("tags", [])
        if raw_tags is not None and not isinstance(raw_tags, (list, tuple, set, str)):
            raise ValueError("Snippet 'tags' must be a list of strings or comma-separated string.")
        return cls(
            id=snippet_id,
            title=str(data.get("title") or ""),
            code=str(data.get("code") or ""),
            description=str(data.get("description") or ""),
            language=str(data.get("language") or "text"),
            incident_number=str(data["incident_number"]) if data.get("incident_number") is not None else None,
            category=str(data.get("category") or "general"),
            priority=str(data.get("priority") or "P3"),
            tags=normalize_tags(raw_tags),
            servicenow_sys_id=(
                str(data["servicenow_sys_id"]) if data.get("servicenow_sys_id") is not None else None
            ),
            source=str(data.get("source") or "local"),
            created_at=str(data.get("created_at") or ""),
            updated_at=str(data.get("updated_at") or ""),
        )
