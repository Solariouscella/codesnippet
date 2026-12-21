"""Tests for SQLite SnippetStore."""

from __future__ import annotations

from pathlib import Path

import pytest

from codesnippet.models import Snippet
from codesnippet.storage import SnippetStore


def test_crud_and_resolve(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path / "snippets.db")

    saved = store.add(
        Snippet(
            title="Restart nginx worker",
            code="sudo systemctl restart nginx",
            description="Fixes stuck worker processes",
            language="bash",
            incident_number="INC0010421",
            category="Network",
            priority="p2",
            tags=["Nginx", "linux", "nginx"],
        )
    )

    assert saved.id is not None
    assert saved.category == "network"
    assert saved.priority == "P2"
    assert saved.tags == ["nginx", "linux"]
    assert saved.created_at
    assert saved.updated_at

    assert store.get(saved.id) == saved
    assert store.get_by_incident("inc0010421") == saved
    assert store.resolve(str(saved.id)) == saved
    assert store.resolve("INC0010421") == saved
    assert store.resolve("INC9999999") is None

    updated = store.update(saved.id, title="Reload nginx cleanly", priority="p1", tags="nginx, sre")
    assert updated is not None
    assert updated.title == "Reload nginx cleanly"
    assert updated.priority == "P1"
    assert updated.tags == ["nginx", "sre"]

    assert store.delete(saved.id) is True
    assert store.delete(saved.id) is False
    assert store.get(saved.id) is None


def test_update_rejects_unknown_field(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path / "snippets.db")
    saved = store.add(Snippet(title="Sample", code="echo hi"))
    assert saved.id is not None
    with pytest.raises(ValueError, match="cannot be updated"):
        store.update(saved.id, created_at="2020-01-01")


def test_list_filters_and_search_ranking(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path / "snippets.db")

    inc_match = store.add(
        Snippet(
            title="Database timeout",
            code="pg_terminate_backend",
            incident_number="INC0001001",
            category="database",
            priority="P1",
            tags=["postgres", "timeout"],
            source="servicenow",
        )
    )
    body_match = store.add(
        Snippet(
            title="General healthcheck",
            code="curl /health # related to INC0001001",
            category="ops",
            priority="P3",
            tags=["curl"],
            source="local",
        )
    )
    store.add(
        Snippet(
            title="Clear Redis cache",
            code="redis-cli FLUSHDB",
            category="cache",
            priority="P2",
            tags=["redis", "timeout"],
            source="local",
        )
    )

    assert len(store.list(category="database")) == 1
    assert len(store.list(priority="P1")) == 1
    assert len(store.list(source="servicenow")) == 1
    assert len(store.list(tag="timeout")) == 2

    ranked = store.search("INC0001001")
    assert [s.id for s in ranked] == [inc_match.id, body_match.id]

    title_ranked = store.search("timeout")
    assert title_ranked[0].id == inc_match.id


def test_upsert_servicenow_insert_and_update(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path / "snippets.db")

    first = Snippet(
        title="VPN outage",
        code="Initial triage",
        incident_number="INC0020001",
        servicenow_sys_id="sys-abc-123",
        tags=["servicenow", "vpn"],
        source="servicenow",
    )
    saved, created = store.upsert_servicenow(first)
    assert created is True
    assert saved.id is not None

    # Update matched by sys_id merges tags and updates fields
    second = Snippet(
        title="VPN outage resolved",
        code="Restarted gateway",
        incident_number="INC0020001",
        servicenow_sys_id="sys-abc-123",
        tags=["servicenow", "resolved"],
        source="servicenow",
    )
    updated, created_again = store.upsert_servicenow(second)
    assert created_again is False
    assert updated.id == saved.id
    assert updated.title == "VPN outage resolved"
    assert updated.code == "Restarted gateway"
    assert set(updated.tags) == {"servicenow", "vpn", "resolved"}

    # Update matched by incident_number when sys_id absent
    third = Snippet(
        title="VPN outage verified",
        incident_number="INC0020001",
        tags=["verified"],
    )
    updated_by_num, created_third = store.upsert_servicenow(third)
    assert created_third is False
    assert updated_by_num.id == saved.id
    assert "verified" in updated_by_num.tags


def test_stats(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path / "snippets.db")
    store.add(Snippet(title="A", category="net", priority="P1", source="local", tags=["a", "common"]))
    store.add(Snippet(title="B", category="net", priority="P2", source="servicenow", tags=["b", "common"]))
    store.add(Snippet(title="C", category="db", priority="P1", source="local", tags=["db"]))

    summary = store.stats()
    assert summary["total"] == 3
    assert summary["by_source"] == {"local": 2, "servicenow": 1}
    assert summary["by_category"] == {"db": 1, "net": 2}
    assert summary["by_priority"] == {"P1": 2, "P2": 1}
    assert summary["top_tags"][0] == {"tag": "common", "count": 2}
