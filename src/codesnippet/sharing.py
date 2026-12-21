"""Formatting, export, and import helpers for sharing snippets."""

from __future__ import annotations

import csv
import io
import json
from typing import Iterable

from . import __version__
from .models import Snippet

CSV_HEADERS = [
    "id",
    "incident_number",
    "title",
    "category",
    "priority",
    "language",
    "tags",
    "source",
    "description",
    "code",
    "created_at",
    "updated_at",
]


def format_markdown(snippets: Iterable[Snippet]) -> str:
    """Render one or more snippets as a Markdown runbook."""
    items = list(snippets)
    if not items:
        return "_No snippets found._\n"

    sections: list[str] = []
    for snippet in items:
        heading = snippet.title or snippet.incident_number or "Untitled Snippet"
        if snippet.incident_number and snippet.incident_number not in heading:
            heading = f"{snippet.incident_number}: {heading}"

        lines = [f"## {heading}"]
        meta: list[str] = []
        if snippet.incident_number:
            meta.append(f"**Incident:** `{snippet.incident_number}`")
        meta.append(f"**Category:** {snippet.category}")
        meta.append(f"**Priority:** {snippet.priority}")
        meta.append(f"**Source:** {snippet.source}")
        if snippet.tags:
            meta.append(f"**Tags:** {', '.join(f'`{t}`' for t in snippet.tags)}")
        lines.append(" | ".join(meta))

        if snippet.description:
            lines.append("")
            lines.append(snippet.description)

        if snippet.code:
            lang = snippet.language if snippet.language != "text" else ""
            fence = "````" if "```" in snippet.code else "```"
            lines.append("")
            lines.append(f"{fence}{lang}")
            lines.append(snippet.code)
            lines.append(fence)

        sections.append("\n".join(lines))

    return "\n\n---\n\n".join(sections) + "\n"


def format_json(snippets: Iterable[Snippet]) -> str:
    """Serialize snippets as a pretty-printed JSON bundle."""
    bundle = {
        "version": __version__,
        "snippets": [snippet.to_dict() for snippet in snippets],
    }
    return json.dumps(bundle, indent=2, ensure_ascii=False) + "\n"


def format_csv(snippets: Iterable[Snippet]) -> str:
    """Serialize snippets as CSV."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_HEADERS, lineterminator="\n")
    writer.writeheader()
    for snippet in snippets:
        writer.writerow(
            {
                "id": "" if snippet.id is None else snippet.id,
                "incident_number": snippet.incident_number or "",
                "title": snippet.title,
                "category": snippet.category,
                "priority": snippet.priority,
                "language": snippet.language,
                "tags": ",".join(snippet.tags),
                "source": snippet.source,
                "description": snippet.description,
                "code": snippet.code,
                "created_at": snippet.created_at,
                "updated_at": snippet.updated_at,
            }
        )
    return buffer.getvalue()


def parse_json_bundle(raw: str) -> list[Snippet]:
    """Parse a JSON bundle or plain JSON list into Snippet objects."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON bundle: {exc.msg}") from exc

    if isinstance(payload, dict):
        items = payload.get("snippets")
        if not isinstance(items, list):
            raise ValueError("JSON bundle object must contain a 'snippets' list.")
    elif isinstance(payload, list):
        items = payload
    else:
        raise ValueError("JSON bundle must be a list or an object with a 'snippets' list.")

    return [Snippet.from_dict(item) for item in items]
