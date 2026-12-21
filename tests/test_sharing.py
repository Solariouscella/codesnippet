"""Tests for sharing formatters and JSON bundle parsing."""

from __future__ import annotations

import csv
import io
import json

import pytest

from codesnippet.models import Snippet
from codesnippet.sharing import (
    CSV_HEADERS,
    format_csv,
    format_json,
    format_markdown,
    parse_json_bundle,
)


def _sample_snippet() -> Snippet:
    return Snippet(
        id=1,
        title="Flush DNS cache",
        code="sudo resolvectl flush-caches",
        description="Resolves stale internal DNS records.",
        language="bash",
        incident_number="INC0050123",
        category="network",
        priority="P2",
        tags=["dns", "linux"],
        servicenow_sys_id="sys-dns-1",
        source="servicenow",
    )


def test_format_markdown() -> None:
    md = format_markdown([_sample_snippet()])
    assert "## INC0050123: Flush DNS cache" in md
    assert "**Priority:** P2" in md
    assert "```bash" in md
    assert "sudo resolvectl flush-caches" in md
    assert format_markdown([]) == "_No snippets found._\n"


def test_format_json_and_round_trip() -> None:
    original = _sample_snippet()
    raw = format_json([original])
    parsed_bundle = json.loads(raw)
    assert "version" in parsed_bundle
    assert len(parsed_bundle["snippets"]) == 1

    restored = parse_json_bundle(raw)
    assert len(restored) == 1
    assert restored[0].title == original.title
    assert restored[0].incident_number == original.incident_number
    assert restored[0].tags == original.tags

    # Plain JSON list is also supported
    list_restored = parse_json_bundle(json.dumps([original.to_dict()]))
    assert len(list_restored) == 1
    assert list_restored[0].code == original.code


def test_parse_json_bundle_errors() -> None:
    with pytest.raises(ValueError, match="Invalid JSON"):
        parse_json_bundle("{not valid json")
    with pytest.raises(ValueError, match="'snippets' list"):
        parse_json_bundle('{"wrong_key": []}')
    with pytest.raises(ValueError, match="list or an object"):
        parse_json_bundle('"just a string"')


def test_format_csv() -> None:
    csv_text = format_csv([_sample_snippet()])
    reader = csv.DictReader(io.StringIO(csv_text))
    assert reader.fieldnames == CSV_HEADERS
    rows = list(reader)
    assert len(rows) == 1
    assert rows[0]["incident_number"] == "INC0050123"
    assert rows[0]["tags"] == "dns,linux"
