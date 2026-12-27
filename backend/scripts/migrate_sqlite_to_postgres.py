"""
Controlled, non-destructive SQLite -> PostgreSQL migration script.
Preserves UUIDs, verifies row counts, and never modifies the source SQLite database.

Usage:
  python scripts/migrate_sqlite_to_postgres.py --source ./hireflow.db --target postgresql+asyncpg://user:pass@host:5432/hireflow
"""
import argparse
import asyncio
import shutil
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

# Dependency-ordered tables (parents before children)
TABLE_ORDER = [
    "users",
    "user_sessions",
    "jobs",
    "job_requirements",
    "candidates",
    "candidate_documents",
    "interviews",
    "interview_questions",
    "interview_answers",
    "candidate_evidences",
    "requirement_evidence_links",
    "requirement_evidence_associations",
    "evaluation_areas",
    "reports",
    "audit_events",
]


async def migrate(source_path: Path, target_url: str, backup_dir: Path) -> None:
    if not source_path.exists():
        raise SystemExit(f"Source SQLite DB not found: {source_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_file = backup_dir / f"{source_path.stem}_{ts}.bak"
    shutil.copy2(source_path, backup_file)
    print(f"[backup] Created source backup: {backup_file}")

    src_engine = create_async_engine(f"sqlite+aiosqlite:///{source_path.resolve().as_posix()}")
    dst_engine = create_async_engine(target_url)

    try:
        async with src_engine.connect() as src_conn, dst_engine.begin() as dst_conn:
            for table in TABLE_ORDER:
                exists_res = await src_conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table' AND name=:t"), {"t": table}
                )
                if not exists_res.first():
                    print(f"[skip] {table}: not present in source SQLite DB")
                    continue

                src_rows = (await src_conn.execute(text(f'SELECT * FROM "{table}"'))).mappings().all()
                if not src_rows:
                    print(f"[ok]   {table}: 0 rows")
                    continue

                dst_cols_res = await dst_conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = :t AND table_schema = 'public'"
                    ),
                    {"t": table},
                )
                dst_cols = {r[0] for r in dst_cols_res.fetchall()}
                if not dst_cols:
                    raise SystemExit(f"Target table '{table}' does not exist. Run 'alembic upgrade head' first.")

                common_cols = [c for c in src_rows[0].keys() if c in dst_cols]
                col_list = ", ".join(f'"{c}"' for c in common_cols)
                val_list = ", ".join(f":{c}" for c in common_cols)
                insert_sql = text(f'INSERT INTO "{table}" ({col_list}) VALUES ({val_list}) ON CONFLICT DO NOTHING')

                for row in src_rows:
                    payload = {c: row[c] for c in common_cols}
                    # Normalize legacy leaked interview status on resume column
                    if table == "requirement_evidence_links" and payload.get("status") == "Clarification Required":
                        payload["status"] = "Needs Validation"
                        if "interview_validation_status" in dst_cols and not payload.get("interview_validation_status"):
                            payload["interview_validation_status"] = "Clarification Required"
                    await dst_conn.execute(insert_sql, payload)

                dst_cnt = (await dst_conn.execute(text(f'SELECT COUNT(*) FROM "{table}"'))).scalar()
                print(f"[copy] {table}: source={len(src_rows)} target={dst_cnt}")
    finally:
        await src_engine.dispose()
        await dst_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--target", required=True, help="Target PostgreSQL asyncpg SQLAlchemy URL")
    parser.add_argument("--backup-dir", default=Path("./backups"), type=Path)
    args = parser.parse_args()
    asyncio.run(migrate(args.source, args.target, args.backup_dir))


if __name__ == "__main__":
    main()
