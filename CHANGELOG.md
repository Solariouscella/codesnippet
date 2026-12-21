# Changelog

All notable changes to `codesnippet` will be documented in this file.

## [0.1.0] - 2026-12-21

### Added
- Initial release of `codesnippet`, a zero-dependency Python CLI tool for organizing, searching, and sharing ServiceNow incidents and code snippets.
- Local SQLite storage (`~/.codesnippet/snippets.db`, overridable via `CODESNIPPET_DB` or `--db`) with indexed lookups and ranked multi-field search.
- ServiceNow Table API client supporting Bearer token and Basic auth, incident sync, and work-note posting.
- Sharing and export/import utilities for Markdown runbooks, JSON bundles, and CSV.
- Full `pytest` unit and CLI test suite with GitHub Actions CI matrix and package build/twine validation.
- Renamed PyPI distribution to `sn-codesnippet` (providing both `codesnippet` and `sn-codesnippet` CLI commands) to avoid naming collisions on PyPI.
- Static GitHub Pages documentation site under `docs/` with automated deployment workflow.
- Automated tag-based GitHub Release and PyPI Trusted Publishing workflow (`.github/workflows/release.yml`).
- Archived previous repository files in `archive/` and promoted the CLI README to `README.md`.
