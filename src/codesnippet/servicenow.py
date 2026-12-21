"""ServiceNow Table API client and incident-to-snippet mapping."""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import Snippet, normalize_tags


class ServiceNowError(RuntimeError):
    """Raised when ServiceNow configuration or API calls fail."""


@dataclass
class ServiceNowConfig:
    """Connection settings for a ServiceNow instance."""

    instance: str
    user: str | None = None
    password: str | None = None
    token: str | None = None

    def __post_init__(self) -> None:
        self.instance = normalize_instance_url(self.instance)
        self.user = self.user.strip() if self.user else None
        self.password = self.password if self.password else None
        self.token = self.token.strip() if self.token else None
        if not self.token and not (self.user and self.password):
            raise ServiceNowError(
                "ServiceNow credentials missing. Set SERVICENOW_TOKEN or both "
                "SERVICENOW_USER and SERVICENOW_PASSWORD."
            )


def normalize_instance_url(instance: str) -> str:
    """Normalize a ServiceNow instance hostname or URL to https://host."""
    cleaned = (instance or "").strip().rstrip("/")
    if not cleaned:
        raise ServiceNowError(
            "ServiceNow instance missing. Set SERVICENOW_INSTANCE or pass --instance."
        )
    if not cleaned.startswith(("https://", "http://")):
        cleaned = f"https://{cleaned}"
    parsed = urllib.parse.urlparse(cleaned)
    if not parsed.netloc:
        raise ServiceNowError(f"Invalid ServiceNow instance URL: {instance!r}")
    return f"{parsed.scheme}://{parsed.netloc}"


def _read_config_file(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (Path.home() / ".codesnippet" / "config.json")
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ServiceNowError(f"Failed to read ServiceNow config file {path}: {exc}") from exc
    return data if isinstance(data, dict) else {}


def load_config(
    *,
    instance: str | None = None,
    user: str | None = None,
    password: str | None = None,
    token: str | None = None,
    config_path: Path | None = None,
) -> ServiceNowConfig:
    """Load ServiceNow configuration from explicit args, env vars, or config file."""
    file_cfg = _read_config_file(config_path)

    resolved_instance = (
        instance
        or os.environ.get("SERVICENOW_INSTANCE")
        or file_cfg.get("instance")
        or ""
    )
    resolved_user = (
        user
        or os.environ.get("SERVICENOW_USER")
        or file_cfg.get("user")
    )
    resolved_password = (
        password
        or os.environ.get("SERVICENOW_PASSWORD")
        or file_cfg.get("password")
    )
    resolved_token = (
        token
        or os.environ.get("SERVICENOW_TOKEN")
        or file_cfg.get("token")
    )

    return ServiceNowConfig(
        instance=str(resolved_instance),
        user=str(resolved_user) if resolved_user is not None else None,
        password=str(resolved_password) if resolved_password is not None else None,
        token=str(resolved_token) if resolved_token is not None else None,
    )


class ServiceNowClient:
    """Minimal zero-dependency client for the ServiceNow Incident Table API."""

    def __init__(self, config: ServiceNowConfig, timeout: float = 30.0) -> None:
        self.config = config
        self.timeout = timeout

    def _auth_header(self) -> str:
        if self.config.token:
            return f"Bearer {self.config.token}"
        raw = f"{self.config.user}:{self.config.password}".encode("utf-8")
        encoded = base64.b64encode(raw).decode("ascii")
        return f"Basic {encoded}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.config.instance}{path}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"

        headers = {
            "Accept": "application/json",
            "Authorization": self._auth_header(),
        }
        data: bytes | None = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")

        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc.reason)
            raise ServiceNowError(
                f"ServiceNow API error ({exc.code}): {detail.strip() or exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise ServiceNowError(f"ServiceNow connection error: {exc.reason}") from exc

        if not body.strip():
            return {}
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError as exc:
            raise ServiceNowError("ServiceNow returned invalid JSON.") from exc
        return parsed if isinstance(parsed, dict) else {"result": parsed}

    def fetch_incidents(
        self,
        query: str | None = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        """Fetch incident records from /api/now/table/incident."""
        params: dict[str, Any] = {
            "sysparm_limit": max(1, int(limit)),
            "sysparm_display_value": "true",
            "sysparm_fields": (
                "sys_id,number,short_description,description,"
                "close_notes,category,priority,state"
            ),
        }
        if query:
            params["sysparm_query"] = query

        response = self._request("GET", "/api/now/table/incident", params=params)
        result = response.get("result", [])
        return result if isinstance(result, list) else []

    def fetch_incident_by_number(self, number: str) -> dict[str, Any] | None:
        """Fetch a single incident matching the given incident number."""
        cleaned = number.strip()
        if not cleaned:
            return None
        records = self.fetch_incidents(query=f"number={cleaned}", limit=1)
        return records[0] if records else None

    def post_work_note(self, sys_id: str, note: str) -> dict[str, Any]:
        """Append a work note to an existing ServiceNow incident."""
        cleaned_id = sys_id.strip()
        if not cleaned_id:
            raise ServiceNowError("Cannot post work note without a ServiceNow sys_id.")
        response = self._request(
            "PATCH",
            f"/api/now/table/incident/{urllib.parse.quote(cleaned_id, safe='')}",
            payload={"work_notes": note},
        )
        result = response.get("result", {})
        return result if isinstance(result, dict) else {}


def _field_str(record: dict[str, Any], key: str) -> str:
    value = record.get(key)
    if isinstance(value, dict):
        return str(value.get("display_value") or value.get("value") or "").strip()
    return str(value or "").strip()


def _normalize_priority(raw_priority: str) -> str:
    cleaned = raw_priority.strip()
    if not cleaned:
        return "P3"
    lowered = cleaned.lower()
    if lowered.startswith("p") and len(lowered) >= 2 and lowered[1].isdigit():
        return f"P{lowered[1]}"
    if cleaned[0].isdigit():
        return f"P{cleaned[0]}"
    return "P3"


def incident_to_snippet(record: dict[str, Any]) -> Snippet:
    """Convert a ServiceNow incident JSON object into a Snippet."""
    number = _field_str(record, "number") or None
    sys_id = _field_str(record, "sys_id") or None
    short_desc = _field_str(record, "short_description")
    description = _field_str(record, "description")
    close_notes = _field_str(record, "close_notes")
    category = _field_str(record, "category").lower() or "general"
    priority = _normalize_priority(_field_str(record, "priority"))
    state = _field_str(record, "state").lower()

    title = short_desc or (f"Incident {number}" if number else "ServiceNow Incident")
    code = close_notes or description
    if close_notes and description:
        full_description = description
    elif close_notes:
        full_description = f"Resolution notes imported from {number or 'ServiceNow'}."
    else:
        full_description = f"Incident details imported from {number or 'ServiceNow'}."

    tags = normalize_tags(["servicenow", state, category])

    return Snippet(
        title=title,
        code=code,
        description=full_description,
        language="text",
        incident_number=number,
        category=category,
        priority=priority,
        tags=tags,
        servicenow_sys_id=sys_id,
        source="servicenow",
    )
