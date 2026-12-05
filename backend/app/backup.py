import hashlib
import json
import os
import re
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .config import settings

DB_PATH = settings.data_dir / "networkpilot.db"
BACKUPS_DIR = settings.data_dir / "backups"
RESUME_DIR = settings.data_dir / "resume"
KINDS = ("manual", "auto", "pre-restore", "pre-delete")
NAME_RE = re.compile(r"^(manual|auto|pre-restore|pre-delete)-\d{8}-\d{6}(-\d+)?\.zip$")
RESUME_RE = re.compile(r"^resume/[A-Za-z0-9._-]{1,100}$")
REQUIRED_TABLES = {"contacts", "messages", "activities", "profile"}
MAX_DB = 2 * 1024**3
SCHEMA_VERSION = 1


class BackupError(ValueError):
    pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _snapshot(db_path: Path, dest: Path) -> dict:
    """Consistent copy using SQLite's online backup API (safe while the app is running)."""
    with closing(sqlite3.connect(str(db_path))) as src, closing(sqlite3.connect(str(dest))) as dst:
        src.backup(dst)
        return {t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("contacts", "messages")}


def create_backup(db_path: Path, backups_dir: Path, resume_dir: Path | None, kind: str = "manual") -> Path:
    if kind not in KINDS:
        raise ValueError("unknown backup kind")
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest, n = backups_dir / f"{kind}-{stamp}.zip", 1
    while dest.exists():
        dest = backups_dir / f"{kind}-{stamp}-{n}.zip"
        n += 1
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "networkpilot.db"
        counts = _snapshot(db_path, snap)
        manifest = {"app": "networkpilot", "schema_version": SCHEMA_VERSION, "kind": kind, "counts": counts,
                    "created_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                    "db_sha256": _sha256(snap)}
        part = dest.with_name(dest.name + ".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "networkpilot.db")
            if resume_dir is not None and resume_dir.exists():
                for f in sorted(resume_dir.glob("current.*")):
                    z.write(f, f"resume/{f.name}")
            z.writestr("manifest.json", json.dumps(manifest, indent=2))
        os.replace(part, dest)
    return dest


def list_backups(backups_dir: Path) -> list[dict]:
    out = []
    if backups_dir.exists():
        for p in backups_dir.glob("*.zip"):
            m = NAME_RE.match(p.name)
            if m:
                st = p.stat()
                out.append({"name": p.name, "kind": m.group(1), "size_mb": round(st.st_size / 1e6, 1),
                            "created_at": datetime.fromtimestamp(st.st_mtime, timezone.utc).replace(tzinfo=None).isoformat(),
                            "_mtime": st.st_mtime})
    out.sort(key=lambda b: b["_mtime"], reverse=True)
    for b in out:
        del b["_mtime"]
    return out


def verify_backup(zip_path: Path, work: Path) -> tuple[dict, Path, list[tuple[str, bytes]]]:
    """Validate a backup before anything is touched. Returns manifest, extracted DB path, resume files."""
    if not zipfile.is_zipfile(zip_path):
        raise BackupError("This is not a valid backup file")
    with zipfile.ZipFile(zip_path) as z:
        infos = {i.filename: i for i in z.infolist()}
        for name, info in infos.items():
            if name not in ("networkpilot.db", "manifest.json") and not RESUME_RE.match(name):
                raise BackupError("Backup contains unexpected files")
            if info.file_size > MAX_DB:
                raise BackupError("Backup file is too large")
        if "networkpilot.db" not in infos or "manifest.json" not in infos:
            raise BackupError("Backup is missing required files")
        try:
            manifest = json.loads(z.read("manifest.json"))
        except ValueError:
            raise BackupError("Backup manifest is unreadable")
        if not isinstance(manifest, dict) or manifest.get("app") != "networkpilot" \
                or manifest.get("schema_version") != SCHEMA_VERSION:
            raise BackupError("This backup is not compatible with this version")
        db_tmp = work / "restore.db"
        h = hashlib.sha256()
        with z.open("networkpilot.db") as src, db_tmp.open("wb") as dst:
            for chunk in iter(lambda: src.read(1 << 20), b""):
                h.update(chunk)
                dst.write(chunk)
        if h.hexdigest() != manifest.get("db_sha256"):
            raise BackupError("Backup failed its integrity check (checksum mismatch)")
        resume = [(n.split("/", 1)[1], z.read(n)) for n in infos if n.startswith("resume/")]
    try:
        with closing(sqlite3.connect(str(db_tmp))) as conn:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("The database inside the backup is damaged")
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    except sqlite3.Error:
        raise BackupError("The file inside the backup is not a valid database")
    if not REQUIRED_TABLES <= tables:
        raise BackupError("The database inside the backup is missing expected tables")
    return manifest, db_tmp, resume


def restore_backup(zip_path: Path, db_path: Path, backups_dir: Path, resume_dir: Path,
                   release: Callable[[], None]) -> dict:
    with tempfile.TemporaryDirectory(dir=db_path.parent) as tmp:
        manifest, new_db, resume = verify_backup(zip_path, Path(tmp))
        if db_path.exists():
            create_backup(db_path, backups_dir, resume_dir, "pre-restore")
        release()
        for suffix in ("-wal", "-shm"):
            Path(str(db_path) + suffix).unlink(missing_ok=True)
        os.replace(new_db, db_path)
        resume_dir.mkdir(parents=True, exist_ok=True)
        for old in resume_dir.glob("current.*"):
            old.unlink()
        for name, data in resume:
            (resume_dir / name).write_bytes(data)
    return manifest


def ensure_recent_backup(db_path: Path, backups_dir: Path, resume_dir: Path,
                         max_age_days: int = 7, keep: int = 5) -> Path | None:
    if not db_path.exists():
        return None
    now = time.time()
    mtimes = [p.stat().st_mtime for p in backups_dir.glob("*.zip") if NAME_RE.match(p.name)] if backups_dir.exists() else []
    if any(now - t < max_age_days * 86400 for t in mtimes):
        return None
    with closing(sqlite3.connect(str(db_path))) as conn:
        if conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == 0:
            return None
    created = create_backup(db_path, backups_dir, resume_dir, "auto")
    autos = sorted((p for p in backups_dir.glob("auto-*.zip") if NAME_RE.match(p.name)),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    for old in autos[keep:]:
        old.unlink(missing_ok=True)
    return created
