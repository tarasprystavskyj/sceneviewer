from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_DB = Path("data/processed/olx_upsells.sqlite")
DEFAULT_REPORT_MD = Path("docs/AD_ACTION_STATS.md")
DEFAULT_REPORT_CSV = Path("data/processed/ad_action_stats_report.csv")
ACTION_TYPES = {"boost", "paid_promotion", "discount", "title_change", "description_change", "price_change", "manual_note"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS ad_action_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            action_at_utc TEXT NOT NULL,
            ad_id TEXT NOT NULL,
            ad_url TEXT,
            action_type TEXT NOT NULL,
            cost_uah REAL NOT NULL DEFAULT 0,
            title_snapshot TEXT,
            description_variant TEXT,
            source TEXT NOT NULL DEFAULT 'manual',
            notes TEXT,
            created_at_utc TEXT NOT NULL,
            raw_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS ad_action_metrics (
            metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL REFERENCES ad_action_events(event_id) ON DELETE CASCADE,
            window_start_utc TEXT NOT NULL,
            window_end_utc TEXT NOT NULL,
            views INTEGER,
            replies INTEGER,
            chats INTEGER,
            sales INTEGER,
            revenue_uah REAL,
            observed_at_utc TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'manual',
            notes TEXT,
            raw_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE INDEX IF NOT EXISTS idx_ad_action_events_ad_time
        ON ad_action_events(ad_id, action_at_utc);

        CREATE INDEX IF NOT EXISTS idx_ad_action_metrics_event
        ON ad_action_metrics(event_id, window_end_utc);
        """
    )


def parse_float(value: str | None, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    return float(value.replace(",", "."))


def parse_int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def add_event(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    now = utc_now()
    raw = {
        "input": {
            "action_at_utc": args.action_at_utc,
            "ad_id": args.ad_id,
            "ad_url": args.ad_url,
            "action_type": args.action_type,
            "cost_uah": args.cost_uah,
            "title_snapshot": args.title_snapshot,
            "description_variant": args.description_variant,
            "source": args.source,
            "notes": args.notes,
        }
    }
    cur = conn.execute(
        """
        INSERT INTO ad_action_events (
            action_at_utc, ad_id, ad_url, action_type, cost_uah, title_snapshot,
            description_variant, source, notes, created_at_utc, raw_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            args.action_at_utc,
            args.ad_id,
            args.ad_url,
            args.action_type,
            args.cost_uah,
            args.title_snapshot,
            args.description_variant,
            args.source,
            args.notes,
            now,
            json.dumps(raw, ensure_ascii=False),
        ),
    )
    conn.commit()
    print(f"created ad action event {cur.lastrowid}")


def add_metrics(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    if not conn.execute("SELECT 1 FROM ad_action_events WHERE event_id = ?", (args.event_id,)).fetchone():
        raise SystemExit(f"event not found: {args.event_id}")
    now = utc_now()
    raw = {"input": vars(args)}
    cur = conn.execute(
        """
        INSERT INTO ad_action_metrics (
            event_id, window_start_utc, window_end_utc, views, replies, chats,
            sales, revenue_uah, observed_at_utc, source, notes, raw_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            args.event_id,
            args.window_start_utc,
            args.window_end_utc,
            args.views,
            args.replies,
            args.chats,
            args.sales,
            args.revenue_uah,
            now,
            args.source,
            args.notes,
            json.dumps(raw, ensure_ascii=False, default=str),
        ),
    )
    conn.commit()
    print(f"created metric row {cur.lastrowid}")


def import_csv(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    count_events = 0
    count_metrics = 0
    with args.csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            event_id = row.get("event_id")
            if not event_id:
                cur = conn.execute(
                    """
                    INSERT INTO ad_action_events (
                        action_at_utc, ad_id, ad_url, action_type, cost_uah, title_snapshot,
                        description_variant, source, notes, created_at_utc, raw_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["action_at_utc"],
                        row["ad_id"],
                        row.get("ad_url") or None,
                        row["action_type"],
                        parse_float(row.get("cost_uah")),
                        row.get("title_snapshot") or None,
                        row.get("description_variant") or None,
                        row.get("source") or "manual_csv",
                        row.get("notes") or None,
                        utc_now(),
                        json.dumps({"csv_row": row}, ensure_ascii=False),
                    ),
                )
                event_id = str(cur.lastrowid)
                count_events += 1

            if row.get("window_start_utc") and row.get("window_end_utc"):
                conn.execute(
                    """
                    INSERT INTO ad_action_metrics (
                        event_id, window_start_utc, window_end_utc, views, replies, chats,
                        sales, revenue_uah, observed_at_utc, source, notes, raw_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(event_id),
                        row["window_start_utc"],
                        row["window_end_utc"],
                        parse_int(row.get("views")),
                        parse_int(row.get("replies")),
                        parse_int(row.get("chats")),
                        parse_int(row.get("sales")),
                        parse_float(row.get("revenue_uah"), default=0.0) if row.get("revenue_uah") else None,
                        utc_now(),
                        row.get("metric_source") or row.get("source") or "manual_csv",
                        row.get("metric_notes") or row.get("notes") or None,
                        json.dumps({"csv_row": row}, ensure_ascii=False),
                    ),
                )
                count_metrics += 1
    conn.commit()
    print(f"imported {count_events} events and {count_metrics} metric rows")


def event_rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT
            e.event_id, e.action_at_utc, e.ad_id, e.ad_url, e.action_type, e.cost_uah,
            e.title_snapshot, e.description_variant, e.source, e.notes,
            m.window_start_utc, m.window_end_utc, m.views, m.replies, m.chats,
            m.sales, m.revenue_uah, m.observed_at_utc, m.source AS metric_source,
            m.notes AS metric_notes
        FROM ad_action_events e
        LEFT JOIN ad_action_metrics m ON m.metric_id = (
            SELECT metric_id
            FROM ad_action_metrics
            WHERE event_id = e.event_id
            ORDER BY window_end_utc DESC, metric_id DESC
            LIMIT 1
        )
        ORDER BY e.action_at_utc DESC, e.event_id DESC
        """
    ).fetchall()


def write_csv(rows: list[sqlite3.Row], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "event_id",
        "action_at_utc",
        "ad_id",
        "action_type",
        "cost_uah",
        "window_start_utc",
        "window_end_utc",
        "views",
        "replies",
        "chats",
        "sales",
        "revenue_uah",
        "cost_per_chat_uah",
        "cost_per_sale_uah",
        "notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            chats = row["chats"]
            sales = row["sales"]
            cost = row["cost_uah"] or 0
            writer.writerow(
                {
                    **{field: row[field] if field in row.keys() else "" for field in fields},
                    "cost_per_chat_uah": round(cost / chats, 2) if chats else "",
                    "cost_per_sale_uah": round(cost / sales, 2) if sales else "",
                }
            )


def write_markdown(rows: list[sqlite3.Row], path: Path, csv_path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# OLX Ad Action Stats",
        "",
        f"Generated: {utc_now()}",
        "",
        "This report is a data scaffold for comparing paid promotion, manual boost, copy/title/price changes, and later sales outcomes. Empty metric cells mean no observed data has been entered yet.",
        "",
        f"CSV table: `{csv_path.as_posix()}`",
        "",
        "| Event | Time UTC | Ad | Action | Cost UAH | Window | Views | Replies | Chats | Sales | Cost/chat | Cost/sale | Notes |",
        "| ---: | --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in rows:
        cost = row["cost_uah"] or 0
        chats = row["chats"]
        sales = row["sales"]
        cost_chat = f"{cost / chats:.2f}" if chats else ""
        cost_sale = f"{cost / sales:.2f}" if sales else ""
        window = ""
        if row["window_start_utc"] or row["window_end_utc"]:
            window = f"{row['window_start_utc'] or ''} - {row['window_end_utc'] or ''}"
        lines.append(
            "| "
            + " | ".join(
                [
                    str(row["event_id"]),
                    row["action_at_utc"] or "",
                    row["ad_id"] or "",
                    row["action_type"] or "",
                    f"{cost:.2f}",
                    window,
                    "" if row["views"] is None else str(row["views"]),
                    "" if row["replies"] is None else str(row["replies"]),
                    "" if row["chats"] is None else str(row["chats"]),
                    "" if row["sales"] is None else str(row["sales"]),
                    cost_chat,
                    cost_sale,
                    (row["notes"] or "").replace("|", "/"),
                ]
            )
            + " |"
        )

    if not rows:
        lines.append("|  |  |  |  |  |  |  |  |  |  |  |  | No ad action events entered yet. |")

    lines.extend(
        [
            "",
            "## Recommendation Logic",
            "",
            "- Prefer the action with lower cost per qualified chat when sales data is still sparse.",
            "- Prefer the action with lower cost per sale once at least several comparable windows exist.",
            "- Do not compare actions unless the window length, ad, price, and seasonality are noted.",
            "",
            "## Commands",
            "",
            "```powershell",
            "python src\\olx_ad_action_stats.py add-event --action-at-utc 2026-05-16T10:00:00+00:00 --ad-id EXAMPLE_AD --action-type boost --cost-uah 99 --notes \"manual boost\"",
            "python src\\olx_ad_action_stats.py add-metrics --event-id 1 --window-start-utc 2026-05-16T10:00:00+00:00 --window-end-utc 2026-05-17T10:00:00+00:00 --views 0 --replies 0 --chats 0 --sales 0",
            "python src\\olx_ad_action_stats.py import-csv data\\processed\\ad_action_events_template.csv",
            "python src\\olx_ad_action_stats.py report",
            "```",
            "",
            "## CSV Import Columns",
            "",
            "`action_at_utc`, `ad_id`, `ad_url`, `action_type`, `cost_uah`, `title_snapshot`, `description_variant`, `source`, `notes`, `window_start_utc`, `window_end_utc`, `views`, `replies`, `chats`, `sales`, `revenue_uah`.",
            "",
            "No facts are inferred as real ad performance. Empty metrics mean the event exists but outcomes have not been entered yet.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def report(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    rows = event_rows(conn)
    write_csv(rows, args.csv_out)
    write_markdown(rows, args.md_out, args.csv_out)
    print(f"wrote {args.md_out}")
    print(f"wrote {args.csv_out}")


def init_only(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    conn.commit()
    print(f"initialized {args.db}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Track OLX ad boosts/promotions and later outcomes.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="Create tables only.")
    init.set_defaults(func=init_only)

    event = sub.add_parser("add-event", help="Add an ad action event.")
    event.add_argument("--action-at-utc", required=True)
    event.add_argument("--ad-id", required=True)
    event.add_argument("--ad-url")
    event.add_argument("--action-type", choices=sorted(ACTION_TYPES), required=True)
    event.add_argument("--cost-uah", type=float, default=0.0)
    event.add_argument("--title-snapshot")
    event.add_argument("--description-variant")
    event.add_argument("--source", default="manual")
    event.add_argument("--notes")
    event.set_defaults(func=add_event)

    metrics = sub.add_parser("add-metrics", help="Attach observed metrics to an event.")
    metrics.add_argument("--event-id", type=int, required=True)
    metrics.add_argument("--window-start-utc", required=True)
    metrics.add_argument("--window-end-utc", required=True)
    metrics.add_argument("--views", type=int)
    metrics.add_argument("--replies", type=int)
    metrics.add_argument("--chats", type=int)
    metrics.add_argument("--sales", type=int)
    metrics.add_argument("--revenue-uah", type=float)
    metrics.add_argument("--source", default="manual")
    metrics.add_argument("--notes")
    metrics.set_defaults(func=add_metrics)

    imp = sub.add_parser("import-csv", help="Import events and optional metrics from CSV.")
    imp.add_argument("csv_path", type=Path)
    imp.set_defaults(func=import_csv)

    rep = sub.add_parser("report", help="Generate markdown and CSV table.")
    rep.add_argument("--md-out", type=Path, default=DEFAULT_REPORT_MD)
    rep.add_argument("--csv-out", type=Path, default=DEFAULT_REPORT_CSV)
    rep.set_defaults(func=report)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

