import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..backup import BACKUPS_DIR, DB_PATH, RESUME_DIR, create_backup, list_backups
from ..db import Base, engine, get_db
from ..models import Activity, Contact, Draft, ImportBatch, Message, Tag, contact_tags
from .imports import IMPORT_DIR

router = APIRouter(prefix="/api", tags=["data"])
log = logging.getLogger("networkpilot.data")
CHUNK = 500


class Confirm(BaseModel):
    confirm: str
    backup_first: bool = False


class BulkDelete(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=10_000)


def need(body: Confirm) -> None:
    if body.confirm != "DELETE":
        raise HTTPException(400, "Type DELETE to confirm")


def not_importing(db: Session) -> None:
    if db.scalar(select(ImportBatch.id).where(ImportBatch.status == "running")):
        raise HTTPException(409, "An import is running. Wait for it to finish.")


def compact() -> None:
    """Rewrite the database file so deleted rows are physically removed, not just marked free."""
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.exec_driver_sql("VACUUM")
    except Exception as e:
        log.warning("compact skipped: %s", type(e).__name__)


def remove_contacts(db: Session, ids: list[int]) -> None:
    for k in range(0, len(ids), CHUNK):
        part = ids[k:k + CHUNK]
        for model in (Message, Draft, Activity):
            db.execute(delete(model).where(model.contact_id.in_(part)))
        db.execute(delete(contact_tags).where(contact_tags.c.contact_id.in_(part)))
        db.execute(delete(Contact).where(Contact.id.in_(part)))
    db.execute(delete(Tag).where(Tag.id.not_in(select(contact_tags.c.tag_id))))


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: int, db: Session = Depends(get_db)):
    if db.get(Contact, contact_id) is None:
        raise HTTPException(404, "Contact not found")
    remove_contacts(db, [contact_id])
    db.commit()
    return {"deleted": 1}


@router.post("/contacts/bulk-delete")
def bulk_delete(body: BulkDelete, db: Session = Depends(get_db)):
    wanted = sorted(set(body.ids))
    ids: list[int] = []
    for k in range(0, len(wanted), CHUNK):
        ids += db.scalars(select(Contact.id).where(Contact.id.in_(wanted[k:k + CHUNK])))
    remove_contacts(db, ids)
    db.commit()
    return {"deleted": len(ids)}


@router.post("/data/delete-contacts")
def delete_contacts(body: Confirm, db: Session = Depends(get_db)):
    need(body)
    not_importing(db)
    if body.backup_first:
        create_backup(DB_PATH, BACKUPS_DIR, RESUME_DIR, "pre-delete")
    n = db.scalar(select(func.count()).select_from(Contact)) or 0
    for model in (Message, Draft, Activity):
        db.execute(delete(model))
    db.execute(delete(contact_tags))
    db.execute(delete(Contact))
    db.execute(delete(Tag))
    db.commit()
    db.close()
    compact()
    return {"deleted_contacts": n}


@router.post("/data/delete-imports")
def delete_imports(body: Confirm, db: Session = Depends(get_db)):
    need(body)
    not_importing(db)
    for p in IMPORT_DIR.glob("*.zip"):
        p.unlink(missing_ok=True)
    db.execute(delete(ImportBatch))
    db.commit()
    db.close()
    compact()
    return {"deleted": "import files"}


@router.post("/data/erase-all")
def erase_all(body: Confirm, db: Session = Depends(get_db)):
    need(body)
    not_importing(db)
    if body.backup_first:
        create_backup(DB_PATH, BACKUPS_DIR, RESUME_DIR, "pre-delete")
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()
    db.close()
    for p in IMPORT_DIR.glob("*.zip"):
        p.unlink(missing_ok=True)
    for p in RESUME_DIR.glob("current.*"):
        p.unlink(missing_ok=True)
    compact()
    return {"erased": True, "backups_kept": len(list_backups(BACKUPS_DIR))}
