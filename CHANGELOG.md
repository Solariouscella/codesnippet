# Changelog

All notable changes to `codesnippet` will be documented in this file.

## [0.1.0] - 2026-12-21

### Added
- Initial release of `codesnippet`, a zero-dependency Python CLI tool for organizing, searching, and sharing ServiceNow incidents and code snippets.
- Local SQLite storage (`~/.codesnippet/snippets.db`, overridable via `CODESNIPPET_DB` or `--db`) with indexed lookups and ranked multi-field search.
- ServiceNow Table API client supporting Bearer token and Basic auth, incident sync, and work-note posting.
- Sharing and export/import utilities for Markdown runbooks, JSON bundles, and CSV.
- Full `pytest` unit and CLI test suite with GitHub Actions CI matrix.
