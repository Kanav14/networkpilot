import json
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..importer.safe_zip import ZipRejected, open_validated
from ..importer.service import build_preview, parse_export, run_commit
from ..models import ImportBatch

router = APIRouter(prefix="/api/imports", tags=["imports"])
IMPORT_DIR = settings.data_dir / "imports"
MAX_UPLOAD = 500 * 1024 * 1024


def batch_out(b: ImportBatch) -> dict:
    return {"id": b.id, "filename": b.filename, "status": b.status, "stage": b.stage,
            "progress": b.progress, "error": b.error_log,
            "preview": json.loads(b.preview_json) if b.preview_json else None}


def get_batch(db: Session, batch_id: int) -> ImportBatch:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "Import not found")
    return batch


@router.post("")
def upload(file: UploadFile, db: Session = Depends(get_db)):
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    dest = IMPORT_DIR / f"{uuid.uuid4().hex}.zip"
    try:
        size = 0
        with dest.open("wb") as out:
            while chunk := file.file.read(1 << 20):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "File is too large")
                out.write(chunk)
        with open_validated(dest) as zf:
            parsed = parse_export(zf)
        preview = build_preview(db, parsed)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except ZipRejected as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, str(e))
    except Exception:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "Could not read this file as a LinkedIn export")
    batch = ImportBatch(filename=Path(file.filename or "export.zip").name[:200], status="previewed",
                        stage="previewed", zip_path=str(dest), rows_total=len(parsed.contacts),
                        preview_json=json.dumps(preview, default=str))
    db.add(batch)
    db.commit()
    return batch_out(batch)


@router.get("")
def list_imports(db: Session = Depends(get_db)):
    rows = db.scalars(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(20))
    return [batch_out(b) for b in rows]


@router.get("/{batch_id}")
def get_import(batch_id: int, db: Session = Depends(get_db)):
    return batch_out(get_batch(db, batch_id))


@router.post("/{batch_id}/commit")
def commit(batch_id: int, db: Session = Depends(get_db)):
    batch = get_batch(db, batch_id)
    if batch.status != "previewed":
        raise HTTPException(409, "This import was already started")
    if db.scalar(select(ImportBatch.id).where(ImportBatch.status == "running")):
        raise HTTPException(409, "Another import is running")
    batch.status, batch.stage, batch.progress = "running", "starting", 0
    db.commit()
    threading.Thread(target=run_commit, args=(batch_id,), daemon=True).start()
    return batch_out(batch)


@router.delete("/{batch_id}")
def delete_import(batch_id: int, db: Session = Depends(get_db)):
    batch = get_batch(db, batch_id)
    if batch.status == "running":
        raise HTTPException(409, "Import is running")
    if batch.zip_path:
        Path(batch.zip_path).unlink(missing_ok=True)
    db.delete(batch)
    db.commit()
    return {"deleted": batch_id}
