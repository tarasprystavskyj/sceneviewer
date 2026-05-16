from __future__ import annotations

import argparse
import json
import sqlite3
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_DB = Path("data/processed/olx_web_workers.sqlite")
DEFAULT_JOB_DIR = Path("data/processed/web_workers/jobs")
VALID_STATUSES = {"new", "briefed", "running", "blocked", "done", "cancelled"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slugify(value: str) -> str:
    allowed = []
    for char in value.casefold():
        if char.isalnum():
            allowed.append(char)
        elif char in {" ", "-", "_"}:
            allowed.append("-")
    slug = "".join(allowed).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug[:60] or "worker-job"


def connect_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS worker_projects (
            project_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS worker_jobs (
            job_id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES worker_projects(project_id),
            slug TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            status TEXT NOT NULL,
            priority INTEGER NOT NULL DEFAULT 50,
            prompt_path TEXT NOT NULL,
            metadata_path TEXT NOT NULL,
            result_path TEXT,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL,
            due_at_utc TEXT,
            metadata_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_worker_jobs_status
        ON worker_jobs(status, updated_at_utc);
        """
    )


def ensure_project(conn: sqlite3.Connection, name: str, description: str | None = None) -> int:
    now = utc_now()
    row = conn.execute("SELECT project_id FROM worker_projects WHERE name = ?", (name,)).fetchone()
    if row:
        if description:
            conn.execute(
                "UPDATE worker_projects SET description = ?, updated_at_utc = ? WHERE project_id = ?",
                (description, now, row["project_id"]),
            )
        return int(row["project_id"])

    cur = conn.execute(
        """
        INSERT INTO worker_projects (name, description, created_at_utc, updated_at_utc)
        VALUES (?, ?, ?, ?)
        """,
        (name, description, now, now),
    )
    return int(cur.lastrowid)


def read_prompt(args: argparse.Namespace) -> str:
    if args.prompt_file:
        return Path(args.prompt_file).read_text(encoding="utf-8")
    if args.prompt:
        return args.prompt
    raise SystemExit("Provide --prompt or --prompt-file.")


def write_job_files(
    job_dir: Path,
    job_id: int,
    slug: str,
    title: str,
    project: str,
    prompt: str,
    metadata: dict[str, Any],
) -> tuple[Path, Path]:
    job_dir.mkdir(parents=True, exist_ok=True)
    base_name = f"{job_id:04d}_{slug}"
    prompt_path = job_dir / f"{base_name}.md"
    metadata_path = job_dir / f"{base_name}.json"

    prompt_doc = textwrap.dedent(
        f"""\
        # {title}

        Project: {project}
        Created: {metadata["created_at_utc"]}
        Status: {metadata["status"]}

        ## Worker Instructions

        {prompt.strip()}

        ## Operating Boundaries

        - Work only inside `<repo-root>` unless the human explicitly changes scope.
        - Do not send OLX customer messages.
        - Do not bypass OLX access controls.
        - Save findings as local artifacts and reference source files.
        """
    )
    prompt_path.write_text(prompt_doc, encoding="utf-8", newline="\n")
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return prompt_path, metadata_path


def create_job(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    project_id = ensure_project(conn, args.project, args.project_description)
    now = utc_now()
    prompt = read_prompt(args)
    metadata = {
        "project": args.project,
        "title": args.title,
        "status": args.status,
        "priority": args.priority,
        "due_at_utc": args.due_at_utc,
        "created_at_utc": now,
        "updated_at_utc": now,
        "tags": [tag.strip() for tag in (args.tags or "").split(",") if tag.strip()],
        "notes": args.notes or "",
    }

    slug = f"{slugify(args.project)}-{slugify(args.title)}"
    cur = conn.execute(
        """
        INSERT INTO worker_jobs (
            project_id, slug, title, status, priority, prompt_path, metadata_path,
            result_path, created_at_utc, updated_at_utc, due_at_utc, metadata_json
        )
        VALUES (?, ?, ?, ?, ?, '', '', ?, ?, ?, ?, ?)
        """,
        (
            project_id,
            slug,
            args.title,
            args.status,
            args.priority,
            args.result_path,
            now,
            now,
            args.due_at_utc,
            json.dumps(metadata, ensure_ascii=False),
        ),
    )
    job_id = int(cur.lastrowid)
    unique_slug = f"{slug}-{job_id:04d}"
    prompt_path, metadata_path = write_job_files(args.job_dir, job_id, unique_slug, args.title, args.project, prompt, metadata)
    conn.execute(
        """
        UPDATE worker_jobs
        SET slug = ?, prompt_path = ?, metadata_path = ?
        WHERE job_id = ?
        """,
        (unique_slug, str(prompt_path), str(metadata_path), job_id),
    )
    conn.commit()
    print(f"created job {job_id}: {args.title}")
    print(f"prompt: {prompt_path}")
    print(f"metadata: {metadata_path}")


def list_jobs(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    params: list[Any] = []
    where = ""
    if args.status:
        where = "WHERE j.status = ?"
        params.append(args.status)
    rows = conn.execute(
        f"""
        SELECT j.job_id, p.name AS project, j.title, j.status, j.priority,
               j.created_at_utc, j.updated_at_utc, j.prompt_path
        FROM worker_jobs j
        JOIN worker_projects p USING(project_id)
        {where}
        ORDER BY j.updated_at_utc DESC, j.job_id DESC
        LIMIT ?
        """,
        [*params, args.limit],
    ).fetchall()
    for row in rows:
        print(
            f"{row['job_id']:4d}  {row['status']:<9}  p{row['priority']:<3d}  "
            f"{row['project']}  {row['title']}  {row['prompt_path']}"
        )


def show_job(args: argparse.Namespace) -> None:
    conn = connect_db(args.db)
    init_schema(conn)
    row = conn.execute(
        """
        SELECT j.*, p.name AS project, p.description AS project_description
        FROM worker_jobs j
        JOIN worker_projects p USING(project_id)
        WHERE j.job_id = ? OR j.slug = ?
        """,
        (args.job, args.job),
    ).fetchone()
    if not row:
        raise SystemExit(f"job not found: {args.job}")
    print(json.dumps(dict(row), ensure_ascii=False, indent=2))


def update_job(args: argparse.Namespace) -> None:
    if args.status and args.status not in VALID_STATUSES:
        raise SystemExit(f"status must be one of: {', '.join(sorted(VALID_STATUSES))}")
    if not any([args.status, args.result_path, args.notes is not None]):
        raise SystemExit("Provide --status, --result-path, or --notes.")
    conn = connect_db(args.db)
    init_schema(conn)
    row = conn.execute("SELECT * FROM worker_jobs WHERE job_id = ? OR slug = ?", (args.job, args.job)).fetchone()
    if not row:
        raise SystemExit(f"job not found: {args.job}")
    metadata = json.loads(row["metadata_json"])
    now = utc_now()
    updates: dict[str, Any] = {"updated_at_utc": now}
    if args.status:
        updates["status"] = args.status
        metadata["status"] = args.status
    if args.result_path:
        updates["result_path"] = args.result_path
        metadata["result_path"] = args.result_path
    if args.notes is not None:
        metadata["notes"] = args.notes
    metadata["updated_at_utc"] = now
    updates["metadata_json"] = json.dumps(metadata, ensure_ascii=False)
    set_clause = ", ".join(f"{key} = ?" for key in updates)
    conn.execute(f"UPDATE worker_jobs SET {set_clause} WHERE job_id = ?", [*updates.values(), row["job_id"]])
    if row["metadata_path"]:
        Path(row["metadata_path"]).write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    conn.commit()
    print(f"updated job {row['job_id']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local registry for OLX web-worker task briefs.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--job-dir", type=Path, default=DEFAULT_JOB_DIR)
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="Create a worker project/job brief.")
    create.add_argument("--project", required=True)
    create.add_argument("--project-description")
    create.add_argument("--title", required=True)
    create.add_argument("--prompt")
    create.add_argument("--prompt-file")
    create.add_argument("--status", choices=sorted(VALID_STATUSES), default="new")
    create.add_argument("--priority", type=int, default=50)
    create.add_argument("--due-at-utc")
    create.add_argument("--tags")
    create.add_argument("--notes")
    create.add_argument("--result-path")
    create.set_defaults(func=create_job)

    list_cmd = sub.add_parser("list", help="List worker jobs.")
    list_cmd.add_argument("--status", choices=sorted(VALID_STATUSES))
    list_cmd.add_argument("--limit", type=int, default=50)
    list_cmd.set_defaults(func=list_jobs)

    show = sub.add_parser("show", help="Show one job as JSON.")
    show.add_argument("job")
    show.set_defaults(func=show_job)

    update = sub.add_parser("update", help="Update job status/result metadata.")
    update.add_argument("job")
    update.add_argument("--status", choices=sorted(VALID_STATUSES))
    update.add_argument("--result-path")
    update.add_argument("--notes")
    update.set_defaults(func=update_job)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

