# codesnippet

[![CI](https://github.com/Solariouscella/codesnippet/actions/workflows/ci.yml/badge.svg)](https://github.com/Solariouscella/codesnippet/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue)](https://solariouscella.github.io/codesnippet/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Zero-dependency Python CLI tool to organize, search, and share ServiceNow incidents and reusable code snippets directly from your terminal.**

Built for developers, SREs, and IT support engineers who want a fast, local-first alternative to bloated snippet managers and slow web portals when handling recurring ServiceNow incidents and resolutions.

---

## Features

- **Zero runtime dependencies** — uses only the Python 3.10+ standard library (`sqlite3`, `urllib`, `argparse`, `json`, `csv`).
- **Local-first SQLite storage** — fast, searchable, portable database at `~/.codesnippet/snippets.db` (configurable via `--db` or `CODESNIPPET_DB`).
- **ServiceNow Table API integration** — sync incidents directly from ServiceNow using Bearer token or Basic authentication, and optionally post formatted snippet resolutions back as work notes.
- **Ranked multi-field search** — search across incident numbers, titles, descriptions, code, tags, and categories with exact incident/title matches prioritized.
- **Portable sharing & bundles** — export or share individual incidents or filtered sets as **Markdown runbooks**, **JSON bundles**, or **CSV**.
- **Deduplicating import** — import JSON bundles cleanly, updating matching ServiceNow records by `sys_id` or incident number.

---

## Installation

Install from PyPI (once published):

```bash
pip install sn-codesnippet
```

Or clone the repository and install in editable mode (or run directly with `PYTHONPATH=src`):

```bash
git clone https://github.com/Solariouscella/codesnippet.git
cd codesnippet
pip install -e .
```

To run without installing:

```bash
PYTHONPATH=src python3 -m codesnippet --help
```

---

## Quickstart

```bash
# Add a local incident resolution snippet
codesnippet add \
  --title "Restart stuck nginx worker" \
  --incident INC0010421 \
  --category network \
  --priority P2 \
  --lang bash \
  --tags "nginx,linux,outage" \
  --description "Safe reload after clearing stale PID file" \
  --code "sudo rm -f /run/nginx.pid && sudo systemctl restart nginx"

# List snippets (with optional filters)
codesnippet list --category network --priority P2

# Search across incident numbers, titles, code, descriptions, and tags
codesnippet search "nginx"

# View a snippet by numeric ID or ServiceNow incident number
codesnippet show INC0010421

# Share as a Markdown runbook
codesnippet share INC0010421 --format markdown

# Export all network snippets to a JSON bundle
codesnippet export --category network --format json --output network-runbook.json

# View database statistics
codesnippet stats
```

---

## ServiceNow Configuration

Set environment variables (or place them in `~/.codesnippet/config.json`) to connect to your ServiceNow instance:

| Variable | Description |
| --- | --- |
| `SERVICENOW_INSTANCE` | Instance hostname or URL (e.g. `dev12345.service-now.com` or `https://dev12345.service-now.com`) |
| `SERVICENOW_TOKEN` | OAuth Bearer token (preferred if set) |
| `SERVICENOW_USER` | Username for Basic authentication |
| `SERVICENOW_PASSWORD` | Password for Basic authentication |
| `CODESNIPPET_DB` | Override path to local SQLite database (default: `~/.codesnippet/snippets.db`) |

Optional `~/.codesnippet/config.json` format:

```json
{
  "instance": "dev12345.service-now.com",
  "user": "admin",
  "password": "your-password"
}
```

### Syncing & Posting Back

```bash
# Pull up to 25 active P1/P2 incidents
codesnippet sync --query "active=true^priority<=2" --limit 25

# Pull a single incident by number
codesnippet sync --number INC0010421

# Share a snippet back to ServiceNow as a work note
codesnippet share INC0010421 --format markdown --post-to-servicenow
```

---

## CLI Reference

| Command | Description |
| --- | --- |
| `add` | Add a new snippet (`--title`, `--code`/`--file`, `--incident`, `--lang`, `--category`, `--priority`, `--tags`, `--description`) |
| `list` | List snippets with optional filters (`--tag`, `--category`, `--lang`, `--priority`, `--source`, `--limit`, `--json`) |
| `search <query>` | Ranked search across incident numbers, titles, descriptions, code, tags, and categories |
| `show <identifier>` | Display a snippet by numeric ID or incident number (`--json` supported) |
| `edit <id>` | Update fields on an existing snippet |
| `delete <identifier>` | Delete a snippet by ID or incident number (`--yes` skips confirmation prompt) |
| `share <identifier>` | Format a snippet (`markdown`, `json`, `csv`), write to `--output`, or `--post-to-servicenow` |
| `export` | Export filtered snippets as `markdown`, `json`, or `csv` |
| `import <file>` | Import a JSON bundle, deduplicating by `servicenow_sys_id` or `incident_number` |
| `sync` | Sync incidents from the ServiceNow Table API into local storage |
| `stats` | Show total count and breakdowns by source, category, priority, and top tags |

Global flags: `--db <path>`, `--version`.

---

## Development & Testing

```bash
pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on submitting pull requests.

---

## License

Released under the [MIT License](LICENSE).

---

*Previous repository files (`README.old.md`, `sn`, and reference PDFs) are preserved in [`archive/`](archive/).*
