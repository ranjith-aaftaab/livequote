"""Nightly backup of the SQLite database and the uploads folder, with retention.

Run once:      python -m app.ops.backup
Run nightly:   python -m app.ops.backup --loop   (used by the docker-compose backup service)
PostgreSQL:    use pg_dump from the database host; this script only handles SQLite files.
"""

import argparse
import logging
import sqlite3
import tarfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.config import get_settings
from app.ops.logging import configure_logging

log = logging.getLogger("livequote.backup")


def sqlite_path(url: str) -> Path | None:
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        return Path(url.removeprefix("sqlite:///"))
    return None


def run_backup(db_url: str, upload_dir: str, backup_dir: str, retention_days: int) -> Path:
    target = Path(backup_dir)
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = target / f"livequote-{stamp}.tar.gz"
    db_file = sqlite_path(db_url)
    if db_file is None:
        raise SystemExit("Only SQLite files are backed up here. Use pg_dump for PostgreSQL.")
    snapshot = target / f"livequote-{stamp}.db"
    src = sqlite3.connect(db_file)
    dst = sqlite3.connect(snapshot)
    with dst:
        src.backup(dst)  # consistent online copy, safe while the app runs
    src.close()
    dst.close()
    with tarfile.open(out, "w:gz") as tar:
        tar.add(snapshot, arcname="livequote.db")
        if upload_dir and Path(upload_dir).is_dir():
            tar.add(upload_dir, arcname="uploads")
    snapshot.unlink()
    prune(target, retention_days)
    log.info("backup written", extra={"file": out.name, "bytes": out.stat().st_size})
    return out


def prune(target: Path, retention_days: int) -> list[Path]:
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    removed = []
    for f in target.glob("livequote-*.tar.gz"):
        if datetime.fromtimestamp(f.stat().st_mtime, UTC) < cutoff:
            f.unlink()
            removed.append(f)
    return removed


def main() -> None:  # pragma: no cover - thin CLI
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="run every 24 hours")
    args = parser.parse_args()
    s = get_settings()
    configure_logging(s.log_level)
    if not s.backup_dir:
        raise SystemExit("Set BACKUP_DIR to enable backups.")
    from app.api.deps import DEFAULT_DB

    while True:
        run_backup(
            s.database_url or DEFAULT_DB, s.upload_dir, s.backup_dir, s.backup_retention_days
        )
        if not args.loop:
            return
        time.sleep(24 * 3600)


if __name__ == "__main__":  # pragma: no cover
    main()
