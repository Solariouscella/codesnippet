# Contributing to codesnippet

Thank you for your interest in contributing to `codesnippet`!

## Development Setup

`codesnippet` has zero runtime dependencies and requires Python 3.10+.

```bash
git clone https://github.com/Solariouscella/codesnippet.git
cd codesnippet
pip install -e ".[dev]"
```

Run the test suite with:

```bash
pytest -v
```

## Coding Guidelines

- Keep runtime code strictly within the Python standard library.
- Use type annotations (`from __future__ import annotations`) across modules.
- Write timezone-aware UTC timestamps (`datetime.now(timezone.utc).isoformat()`).
- Close SQLite connections explicitly (use `contextlib.closing`).
- Add unit or CLI tests in `tests/` for every new feature or bug fix.

## Pull Request Workflow

1. Fork the repository and create a feature branch (`git checkout -b feat/your-feature`).
2. Make focused, well-tested changes.
3. Run `pytest -v` and confirm all tests pass.
4. Open a pull request describing the change and why it helps.
