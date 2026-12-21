"""End-to-end CLI tests invoking codesnippet.cli.main."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from codesnippet.cli import main


def test_cli_full_lifecycle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = str(tmp_path / "cli.db")

    # add
    rc = main(
        [
            "--db",
            db,
            "add",
            "--title",
            "Restart nginx",
            "--incident",
            "INC0010421",
            "--category",
            "network",
            "--priority",
            "P2",
            "--lang",
            "bash",
            "--tags",
            "nginx,linux",
            "--description",
            "Reload nginx cleanly",
            "--code",
            "sudo systemctl restart nginx",
        ]
    )
    assert rc == 0
    assert "Added snippet #1" in capsys.readouterr().out

    # list
    assert main(["--db", db, "list", "--category", "network"]) == 0
    list_out = capsys.readouterr().out
    assert "INC0010421" in list_out
    assert "Restart nginx" in list_out

    # search
    assert main(["--db", db, "search", "nginx", "--json"]) == 0
    search_data = json.loads(capsys.readouterr().out)
    assert len(search_data["snippets"]) == 1

    # show by incident number
    assert main(["--db", db, "show", "INC0010421"]) == 0
    show_out = capsys.readouterr().out
    assert "sudo systemctl restart nginx" in show_out

    # edit
    assert main(["--db", db, "edit", "1", "--priority", "P1", "--tags", "nginx,prod"]) == 0
    assert "Updated snippet #1" in capsys.readouterr().out

    # share markdown to stdout
    assert main(["--db", db, "share", "INC0010421", "--format", "markdown"]) == 0
    md_out = capsys.readouterr().out
    assert "## INC0010421: Restart nginx" in md_out
    assert "**Priority:** P1" in md_out

    # export json to file
    export_file = tmp_path / "bundle.json"
    assert main(["--db", db, "export", "--format", "json", "--output", str(export_file)]) == 0
    assert export_file.is_file()
    capsys.readouterr()

    # stats
    assert main(["--db", db, "stats", "--json"]) == 0
    stats_data = json.loads(capsys.readouterr().out)
    assert stats_data["total"] == 1
    assert stats_data["by_priority"] == {"P1": 1}

    # delete with --yes
    assert main(["--db", db, "delete", "INC0010421", "--yes"]) == 0
    assert "Deleted snippet #1" in capsys.readouterr().out

    # import back from bundle
    assert main(["--db", db, "import", str(export_file)]) == 0
    assert "1 created, 0 updated" in capsys.readouterr().out

    # import again deduplicates by incident_number
    assert main(["--db", db, "import", str(export_file)]) == 0
    assert "0 created, 1 updated" in capsys.readouterr().out


def test_cli_sync_and_post_work_note(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = str(tmp_path / "sync.db")
    monkeypatch.setenv("SERVICENOW_INSTANCE", "dev12345.service-now.com")
    monkeypatch.setenv("SERVICENOW_TOKEN", "test-token")

    fake_incident = {
        "sys_id": "sys-999",
        "number": "INC0099999",
        "short_description": "SSL cert expired",
        "description": "Edge proxy certificate expired",
        "close_notes": "certbot renew --force-renewal",
        "category": "security",
        "priority": "1 - Critical",
        "state": "Resolved",
    }

    mock_client = MagicMock()
    mock_client.fetch_incidents.return_value = [fake_incident]
    mock_client.post_work_note.return_value = {"sys_id": "sys-999"}

    with patch("codesnippet.cli.ServiceNowClient", return_value=mock_client):
        assert main(["--db", db, "sync", "--query", "active=false", "--limit", "10"]) == 0
        assert "1 created, 0 updated" in capsys.readouterr().out

        assert main(["--db", db, "sync"]) == 0
        assert "0 created, 1 updated" in capsys.readouterr().out

        assert main(["--db", db, "share", "INC0099999", "--post-to-servicenow"]) == 0
        out = capsys.readouterr().out
        assert "Posted work note to INC0099999" in out
        mock_client.post_work_note.assert_called_once()
        sent_sys_id, sent_note = mock_client.post_work_note.call_args.args
        assert sent_sys_id == "sys-999"
        assert "certbot renew --force-renewal" in sent_note


def test_cli_missing_record_returns_nonzero(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = str(tmp_path / "empty.db")
    assert main(["--db", db, "show", "INC0000000"]) == 1
    assert "Snippet not found" in capsys.readouterr().err
