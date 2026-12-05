import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..backup import (BACKUPS_DIR, DB_PATH, NAME_RE, RESUME_DIR, BackupError, create_backup, list_backups,
                      restore_backup)
from ..db import engine, get_db, init_db
from ..models import ImportBatch

router = APIRouter(prefix="/api/backups", tags=["backups"])
MAX_UPLOAD = 2 * 1024**3


class RestoreIn(BaseModel):
    confirm: str


def path_for(name: str):
    p = BACKUPS_DIR / name
    if not NAME_RE.match(name) or not p.is_file():
        raise HTTPException(404, "Backup not found")
    return p


def guard(db: Session, confirm: str) -> None:
    if confirm != "RESTORE":
        raise HTTPException(400, "Type RESTORE to confirm")
    if db.scalar(select(ImportBatch.id).where(ImportBatch.status == "running")):
        raise HTTPException(409, "An import is running. Wait for it to finish.")
    db.close()


def do_restore(zip_path) -> dict:
    try:
        manifest = restore_backup(zip_path, DB_PATH, BACKUPS_DIR, RESUME_DIR, engine.dispose)
    except BackupError as e:
        raise HTTPException(400, str(e))
    init_db()
    return {"restored": {"created_at": manifest.get("created_at"), "counts": manifest.get("counts")}}


@router.get("")
def backups():
    return list_backups(BACKUPS_DIR)


@router.post("")
def new_backup():
    p = create_backup(DB_PATH, BACKUPS_DIR, RESUME_DIR, "manual")
    return next(b for b in list_backups(BACKUPS_DIR) if b["name"] == p.name)


@router.get("/{name}/download")
def download(name: str):
    return FileResponse(path_for(name), filename=name, media_type="application/zip")


@router.delete("/{name}")
def delete_backup(name: str):
    path_for(name).unlink()
    return {"deleted": name}


@router.post("/restore-upload")
def restore_upload(file: UploadFile, confirm: str = Form(...), db: Session = Depends(get_db)):
    guard(db, confirm)
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = BACKUPS_DIR / f"upload-{uuid.uuid4().hex}.tmp"
    try:
        size = 0
        with tmp.open("wb") as out:
            while chunk := file.file.read(1 << 20):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "File is too large")
                out.write(chunk)
        return do_restore(tmp)
    finally:
        tmp.unlink(missing_ok=True)


@router.post("/{name}/restore")
def restore(name: str, body: RestoreIn, db: Session = Depends(get_db)):
    p = path_for(name)
    guard(db, body.confirm)
    return do_restore(p)
