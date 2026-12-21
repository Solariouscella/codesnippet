"""Command-line interface for codesnippet."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .models import Snippet, normalize_tags
from .servicenow import ServiceNowClient, ServiceNowError, incident_to_snippet, load_config
from .sharing import format_csv, format_json, format_markdown, parse_json_bundle
from .storage import SnippetStore


def _read_code_input(code_arg: str | None, file_arg: str | None) -> str:
    if code_arg is not None and file_arg is not None:
        raise ValueError("Provide either --code or --file, not both.")
    if file_arg is not None:
        path = Path(file_arg).expanduser()
        if not path.is_file():
            raise ValueError(f"File not found: {path}")
        return path.read_text(encoding="utf-8")
    if code_arg == "-":
        return sys.stdin.read()
    return code_arg if code_arg is not None else ""


def _truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return text[: max(1, width - 3)] + "..."


def _print_table(snippets: Sequence[Snippet]) -> None:
    if not snippets:
        print("No snippets found.")
        return

    headers = ("ID", "INCIDENT", "PRI", "CATEGORY", "TITLE", "TAGS")
    rows = [
        (
            str(s.id or ""),
            _truncate(s.incident_number or "-", 14),
            s.priority,
            _truncate(s.category, 14),
            _truncate(s.title, 36),
            _truncate(",".join(s.tags) or "-", 24),
        )
        for s in snippets
    ]

    widths = [
        max(len(headers[i]), *(len(row[i]) for row in rows))
        for i in range(len(headers))
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*("-" * w for w in widths)))
    for row in rows:
        print(fmt.format(*row))


def _print_snippet_detail(snippet: Snippet) -> None:
    print(f"ID:       {snippet.id}")
    print(f"Title:    {snippet.title}")
    if snippet.incident_number:
        print(f"Incident: {snippet.incident_number}")
    print(f"Category: {snippet.category}")
    print(f"Priority: {snippet.priority}")
    print(f"Language: {snippet.language}")
    print(f"Source:   {snippet.source}")
    print(f"Tags:     {', '.join(snippet.tags) if snippet.tags else '-'}")
    if snippet.servicenow_sys_id:
        print(f"Sys ID:   {snippet.servicenow_sys_id}")
    print(f"Updated:  {snippet.updated_at}")
    if snippet.description:
        print(f"\nDescription:\n{snippet.description}")
    if snippet.code:
        print(f"\nCode:\n{snippet.code}")


def _format_output(snippets: Sequence[Snippet], fmt: str) -> str:
    if fmt == "markdown":
        return format_markdown(snippets)
    if fmt == "json":
        return format_json(snippets)
    if fmt == "csv":
        return format_csv(snippets)
    raise ValueError(f"Unsupported format: {fmt}")


def _write_or_print(content: str, output_path: str | None) -> None:
    if output_path:
        path = Path(output_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"Wrote output to {path}")
    else:
        print(content, end="" if content.endswith("\n") else "\n")


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argparse parser for codesnippet."""
    parser = argparse.ArgumentParser(
        prog="codesnippet",
        description=(
            "Organize, search, and share ServiceNow incidents and reusable "
            "code snippets from the terminal."
        ),
    )
    parser.add_argument(
        "--db",
        help="Path to SQLite database (defaults to CODESNIPPET_DB or ~/.codesnippet/snippets.db).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # add
    add_p = subparsers.add_parser("add", help="Add a new snippet or incident resolution.")
    add_p.add_argument("--title", required=True, help="Short title for the snippet.")
    add_p.add_argument("--code", help="Snippet body or resolution command (use '-' for stdin).")
    add_p.add_argument("--file", help="Read snippet body from a file.")
    add_p.add_argument("--description", default="", help="Optional context or explanation.")
    add_p.add_argument("--incident", help="Associated ServiceNow incident number (e.g. INC0010421).")
    add_p.add_argument("--lang", default="text", help="Code language (default: text).")
    add_p.add_argument("--category", default="general", help="Category (default: general).")
    add_p.add_argument("--priority", default="P3", help="Priority label (default: P3).")
    add_p.add_argument("--tags", default="", help="Comma-separated list of tags.")

    # list
    list_p = subparsers.add_parser("list", help="List stored snippets.")
    list_p.add_argument("--tag", help="Filter by tag.")
    list_p.add_argument("--category", help="Filter by category.")
    list_p.add_argument("--lang", help="Filter by language.")
    list_p.add_argument("--priority", help="Filter by priority.")
    list_p.add_argument("--source", help="Filter by source (local or servicenow).")
    list_p.add_argument("--limit", type=int, default=100, help="Maximum records to display.")
    list_p.add_argument("--json", action="store_true", help="Output as JSON.")

    # search
    search_p = subparsers.add_parser("search", help="Search snippets and incidents.")
    search_p.add_argument("query", help="Search query string.")
    search_p.add_argument("--limit", type=int, default=50, help="Maximum matches to return.")
    search_p.add_argument("--json", action="store_true", help="Output as JSON.")

    # show
    show_p = subparsers.add_parser("show", help="Show details for an ID or incident number.")
    show_p.add_argument("identifier", help="Numeric ID or ServiceNow incident number.")
    show_p.add_argument("--json", action="store_true", help="Output as JSON.")

    # edit
    edit_p = subparsers.add_parser("edit", help="Edit an existing snippet by ID.")
    edit_p.add_argument("id", type=int, help="Numeric ID of the snippet to edit.")
    edit_p.add_argument("--title", help="Updated title.")
    edit_p.add_argument("--code", help="Updated snippet body (use '-' for stdin).")
    edit_p.add_argument("--file", help="Read updated snippet body from a file.")
    edit_p.add_argument("--description", help="Updated description.")
    edit_p.add_argument("--incident", help="Updated ServiceNow incident number.")
    edit_p.add_argument("--lang", help="Updated language.")
    edit_p.add_argument("--category", help="Updated category.")
    edit_p.add_argument("--priority", help="Updated priority.")
    edit_p.add_argument("--tags", help="Updated comma-separated list of tags.")

    # delete
    delete_p = subparsers.add_parser("delete", help="Delete a snippet by ID or incident number.")
    delete_p.add_argument("identifier", help="Numeric ID or ServiceNow incident number.")
    delete_p.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompt.")

    # share
    share_p = subparsers.add_parser(
        "share",
        help="Format a snippet for sharing or post it back to ServiceNow.",
    )
    share_p.add_argument("identifier", help="Numeric ID or ServiceNow incident number.")
    share_p.add_argument(
        "--format",
        choices=("markdown", "json", "csv"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    share_p.add_argument("--output", help="Write formatted output to a file path.")
    share_p.add_argument(
        "--post-to-servicenow",
        action="store_true",
        help="Post the formatted snippet as a work note on the linked ServiceNow incident.",
    )
    share_p.add_argument("--instance", help="Override ServiceNow instance URL.")

    # export
    export_p = subparsers.add_parser("export", help="Export snippets to Markdown, JSON, or CSV.")
    export_p.add_argument(
        "--format",
        choices=("markdown", "json", "csv"),
        default="json",
        help="Export format (default: json).",
    )
    export_p.add_argument("--output", help="Write exported content to a file path.")
    export_p.add_argument("--tag", help="Filter by tag.")
    export_p.add_argument("--category", help="Filter by category.")
    export_p.add_argument("--source", help="Filter by source.")

    # import
    import_p = subparsers.add_parser("import", help="Import snippets from a JSON bundle.")
    import_p.add_argument("file", help="Path to JSON bundle file.")

    # sync
    sync_p = subparsers.add_parser("sync", help="Sync incidents from ServiceNow Table API.")
    sync_p.add_argument("--query", help="ServiceNow sysparm_query filter string.")
    sync_p.add_argument("--limit", type=int, default=25, help="Maximum incidents to fetch.")
    sync_p.add_argument("--instance", help="Override ServiceNow instance URL.")
    sync_p.add_argument("--number", help="Sync a single incident by number.")

    # stats
    stats_p = subparsers.add_parser("stats", help="Show snippet store statistics.")
    stats_p.add_argument("--json", action="store_true", help="Output as JSON.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the codesnippet CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        store = SnippetStore(args.db)

        if args.command == "add":
            code = _read_code_input(args.code, args.file)
            snippet = Snippet(
                title=args.title,
                code=code,
                description=args.description,
                language=args.lang,
                incident_number=args.incident,
                category=args.category,
                priority=args.priority,
                tags=normalize_tags(args.tags),
                source="local",
            )
            saved = store.add(snippet)
            print(f"Added snippet #{saved.id}: {saved.title}")
            return 0

        if args.command == "list":
            items = store.list(
                tag=args.tag,
                category=args.category,
                language=args.lang,
                priority=args.priority,
                source=args.source,
                limit=args.limit,
            )
            if args.json:
                print(format_json(items), end="")
            else:
                _print_table(items)
            return 0

        if args.command == "search":
            items = store.search(args.query, limit=args.limit)
            if args.json:
                print(format_json(items), end="")
            else:
                _print_table(items)
            return 0

        if args.command == "show":
            snippet = store.resolve(args.identifier)
            if snippet is None:
                print(f"Snippet not found: {args.identifier}", file=sys.stderr)
                return 1
            if args.json:
                print(json.dumps(snippet.to_dict(), indent=2, ensure_ascii=False))
            else:
                _print_snippet_detail(snippet)
            return 0

        if args.command == "edit":
            updates: dict[str, object] = {}
            if args.title is not None:
                updates["title"] = args.title
            if args.code is not None or args.file is not None:
                updates["code"] = _read_code_input(args.code, args.file)
            if args.description is not None:
                updates["description"] = args.description
            if args.incident is not None:
                updates["incident_number"] = args.incident
            if args.lang is not None:
                updates["language"] = args.lang
            if args.category is not None:
                updates["category"] = args.category
            if args.priority is not None:
                updates["priority"] = args.priority
            if args.tags is not None:
                updates["tags"] = args.tags

            updated = store.update(args.id, **updates)
            if updated is None:
                print(f"Snippet not found: {args.id}", file=sys.stderr)
                return 1
            print(f"Updated snippet #{updated.id}: {updated.title}")
            return 0

        if args.command == "delete":
            snippet = store.resolve(args.identifier)
            if snippet is None or snippet.id is None:
                print(f"Snippet not found: {args.identifier}", file=sys.stderr)
                return 1
            if not args.yes:
                reply = input(f"Delete snippet #{snippet.id} ({snippet.title})? [y/N]: ").strip().lower()
                if reply not in {"y", "yes"}:
                    print("Cancelled.")
                    return 0
            store.delete(snippet.id)
            print(f"Deleted snippet #{snippet.id}")
            return 0

        if args.command == "share":
            snippet = store.resolve(args.identifier)
            if snippet is None:
                print(f"Snippet not found: {args.identifier}", file=sys.stderr)
                return 1
            formatted = _format_output([snippet], args.format)
            if args.post_to_servicenow:
                if not snippet.servicenow_sys_id:
                    print(
                        "Snippet has no linked servicenow_sys_id; cannot post work note.",
                        file=sys.stderr,
                    )
                    return 1
                config = load_config(instance=args.instance)
                client = ServiceNowClient(config)
                client.post_work_note(snippet.servicenow_sys_id, formatted)
                print(f"Posted work note to {snippet.incident_number or snippet.servicenow_sys_id}")
            if args.output or not args.post_to_servicenow:
                _write_or_print(formatted, args.output)
            return 0

        if args.command == "export":
            items = store.list(
                tag=args.tag,
                category=args.category,
                source=args.source,
                limit=-1,
            )
            content = _format_output(items, args.format)
            _write_or_print(content, args.output)
            return 0

        if args.command == "import":
            path = Path(args.file).expanduser()
            if not path.is_file():
                print(f"Import file not found: {path}", file=sys.stderr)
                return 1
            snippets = parse_json_bundle(path.read_text(encoding="utf-8"))
            created_count = 0
            updated_count = 0
            for snippet in snippets:
                if snippet.servicenow_sys_id or snippet.incident_number:
                    _, created = store.upsert_servicenow(snippet)
                    if created:
                        created_count += 1
                    else:
                        updated_count += 1
                else:
                    store.add(snippet)
                    created_count += 1
            print(f"Imported {len(snippets)} snippet(s): {created_count} created, {updated_count} updated.")
            return 0

        if args.command == "sync":
            config = load_config(instance=args.instance)
            client = ServiceNowClient(config)
            if args.number:
                record = client.fetch_incident_by_number(args.number)
                records = [record] if record is not None else []
            else:
                records = client.fetch_incidents(query=args.query, limit=args.limit)

            created_count = 0
            updated_count = 0
            for record in records:
                snippet = incident_to_snippet(record)
                _, created = store.upsert_servicenow(snippet)
                if created:
                    created_count += 1
                else:
                    updated_count += 1
            print(f"Synced {len(records)} incident(s): {created_count} created, {updated_count} updated.")
            return 0

        if args.command == "stats":
            summary = store.stats()
            if args.json:
                print(json.dumps(summary, indent=2))
            else:
                print(f"Total snippets: {summary['total']}")
                if summary["by_source"]:
                    print("By source:   " + ", ".join(f"{k}={v}" for k, v in summary["by_source"].items()))
                if summary["by_category"]:
                    print("By category: " + ", ".join(f"{k}={v}" for k, v in summary["by_category"].items()))
                if summary["by_priority"]:
                    print("By priority: " + ", ".join(f"{k}={v}" for k, v in summary["by_priority"].items()))
                if summary["top_tags"]:
                    print("Top tags:    " + ", ".join(f"{t['tag']} ({t['count']})" for t in summary["top_tags"]))
            return 0

        parser.error(f"Unknown command: {args.command}")
    except (ServiceNowError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
