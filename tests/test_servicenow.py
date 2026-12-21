"""Tests for the ServiceNow Table API client."""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from codesnippet.servicenow import (
    ServiceNowClient,
    ServiceNowConfig,
    ServiceNowError,
    incident_to_snippet,
    load_config,
    normalize_instance_url,
)


def _mock_http_response(payload: dict) -> MagicMock:
    body = json.dumps(payload).encode("utf-8")
    resp = MagicMock()
    resp.read.return_value = body
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


def test_normalize_instance_url() -> None:
    assert normalize_instance_url("dev12345.service-now.com") == "https://dev12345.service-now.com"
    assert normalize_instance_url("https://dev12345.service-now.com/") == "https://dev12345.service-now.com"
    assert normalize_instance_url("http://localhost:8080/api") == "http://localhost:8080"
    with pytest.raises(ServiceNowError):
        normalize_instance_url("")


def test_load_config_from_env_and_args(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SERVICENOW_INSTANCE", "env.service-now.com")
    monkeypatch.setenv("SERVICENOW_TOKEN", "env-token")
    monkeypatch.delenv("SERVICENOW_USER", raising=False)
    monkeypatch.delenv("SERVICENOW_PASSWORD", raising=False)

    cfg = load_config(config_path=tmp_path / "missing.json")
    assert cfg.instance == "https://env.service-now.com"
    assert cfg.token == "env-token"

    override = load_config(
        instance="arg.service-now.com",
        user="alice",
        password="secret",
        config_path=tmp_path / "missing.json",
    )
    assert override.instance == "https://arg.service-now.com"
    assert override.user == "alice"
    assert override.password == "secret"


def test_load_config_missing_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("SERVICENOW_INSTANCE", raising=False)
    monkeypatch.delenv("SERVICENOW_TOKEN", raising=False)
    monkeypatch.delenv("SERVICENOW_USER", raising=False)
    monkeypatch.delenv("SERVICENOW_PASSWORD", raising=False)

    with pytest.raises(ServiceNowError, match="instance missing"):
        load_config(config_path=tmp_path / "missing.json")

    with pytest.raises(ServiceNowError, match="credentials missing"):
        load_config(instance="dev.service-now.com", config_path=tmp_path / "missing.json")


def test_auth_headers_and_fetch_incidents() -> None:
    bearer_client = ServiceNowClient(ServiceNowConfig(instance="dev.service-now.com", token="tok123"))
    assert bearer_client._auth_header() == "Bearer tok123"

    basic_client = ServiceNowClient(
        ServiceNowConfig(instance="dev.service-now.com", user="admin", password="pw")
    )
    assert basic_client._auth_header().startswith("Basic ")

    sample_record = {"sys_id": "abc", "number": "INC0009999", "short_description": "Disk full"}
    with patch("urllib.request.urlopen", return_value=_mock_http_response({"result": [sample_record]})) as m:
        records = bearer_client.fetch_incidents(query="active=true", limit=5)

    assert records == [sample_record]
    req = m.call_args.args[0]
    assert req.get_method() == "GET"
    assert "sysparm_query=active%3Dtrue" in req.full_url
    assert "sysparm_limit=5" in req.full_url
    assert req.headers["Authorization"] == "Bearer tok123"


def test_fetch_incident_by_number_and_post_work_note() -> None:
    client = ServiceNowClient(ServiceNowConfig(instance="dev.service-now.com", token="tok123"))
    sample = {"sys_id": "sys123", "number": "INC0010001"}

    with patch("urllib.request.urlopen", return_value=_mock_http_response({"result": [sample]})):
        assert client.fetch_incident_by_number("INC0010001") == sample

    with patch("urllib.request.urlopen", return_value=_mock_http_response({"result": []})):
        assert client.fetch_incident_by_number("INC0000000") is None

    with patch("urllib.request.urlopen", return_value=_mock_http_response({"result": {"sys_id": "sys123"}})) as m:
        res = client.post_work_note("sys123", "Restarted service")

    assert res == {"sys_id": "sys123"}
    req = m.call_args.args[0]
    assert req.get_method() == "PATCH"
    assert req.full_url.endswith("/api/now/table/incident/sys123")
    assert json.loads(req.data.decode("utf-8")) == {"work_notes": "Restarted service"}


def test_http_error_raises_servicenow_error() -> None:
    client = ServiceNowClient(ServiceNowConfig(instance="dev.service-now.com", token="bad"))
    http_err = urllib.error.HTTPError(
        url="https://dev.service-now.com/api/now/table/incident",
        code=401,
        msg="Unauthorized",
        hdrs=None,  # type: ignore[arg-type]
        fp=io.BytesIO(b'{"error":{"message":"Invalid token"}}'),
    )
    with patch("urllib.request.urlopen", side_effect=http_err):
        with pytest.raises(ServiceNowError, match="401"):
            client.fetch_incidents()


def test_incident_to_snippet_mapping() -> None:
    snippet = incident_to_snippet(
        {
            "sys_id": "sys-42",
            "number": "INC0042001",
            "short_description": "API 502 errors",
            "description": "Users see 502 on login",
            "close_notes": "kubectl rollout restart deploy/auth",
            "category": "Application",
            "priority": "1 - Critical",
            "state": "Resolved",
        }
    )

    assert snippet.incident_number == "INC0042001"
    assert snippet.servicenow_sys_id == "sys-42"
    assert snippet.title == "API 502 errors"
    assert snippet.description == "Users see 502 on login"
    assert snippet.code == "kubectl rollout restart deploy/auth"
    assert snippet.category == "application"
    assert snippet.priority == "P1"
    assert snippet.source == "servicenow"
    assert set(snippet.tags) == {"servicenow", "resolved", "application"}
