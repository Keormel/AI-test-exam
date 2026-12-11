"""Online SQLite snapshots, restore verification and bounded retention."""
import asyncio
import json
import logging
import re
import sqlite3
import tempfile
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from ..config import settings

log = logging.getLogger("relevo.backups")
_lock = threading.Lock()


def backup_dir():
    folder = settings.data_dir / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def verify_restore(path: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="restore-check-", dir=backup_dir()) as temp:
        restored = Path(temp) / "restored.db"
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as source, closing(sqlite3.connect(restored)) as target:
            source.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("backup.integrity")
            if target.execute("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("backup.foreign_keys")
            tables = [row[0] for row in target.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            if "employees" not in tables or "users" not in tables:
                raise RuntimeError("backup.schema")
            count = target.execute("SELECT count(*) FROM employees").fetchone()[0]
    return {"restore_verified": True, "employees": count, "tables": len(tables)}


def create_backup() -> dict:
    if not settings.database_url.startswith("sqlite"):
        raise RuntimeError("backup.sqlite_only")
    with _lock:
        database = Path(make_url(settings.database_url).database).resolve()
        folder = backup_dir().resolve()
        filename = f"relevo-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite"
        target = folder / filename
        with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as source, closing(sqlite3.connect(target)) as dest:
            source.backup(dest)
        result = {"filename": filename, "created_at": datetime.now().isoformat(), "bytes": target.stat().st_size,
                  **verify_restore(target)}
        target.with_suffix(".json").write_text(json.dumps(result), encoding="utf-8")
        # Only delete older snapshots created by this module, within the checked backup directory.
        snapshots = sorted(folder.glob("relevo-*.sqlite"), reverse=True)
        for path in snapshots[7:]:
            if path.resolve().parent == folder and re.fullmatch(r"relevo-\d{8}-\d{6}-\d{6}\.sqlite", path.name):
                path.unlink()
                path.with_suffix(".json").unlink(missing_ok=True)
        return result


def list_backups():
    results = []
    for path in sorted(backup_dir().glob("relevo-*.json"), reverse=True):
        try:
            results.append(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            continue
    return results


async def backup_worker():
    if not settings.database_url.startswith("sqlite"):
        return
    while True:
        try:
            await asyncio.to_thread(create_backup)
        except Exception:
            log.error("Scheduled backup failed", exc_info=True)
        await asyncio.sleep(24 * 3600)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_restore(args.verify) if args.verify else create_backup(), indent=2))
