import sqlite3
import zipfile
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.backup import BackupError, create_backup, ensure_recent_backup, list_backups, restore_backup, verify_backup
from app.db import Base, SessionLocal
from app.main import app
from app.models import Contact


def make_db(path, n=1):
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        for i in range(n):
            s.add(Contact(dedupe_key=f"b:{i}", full_name=f"Backup {i}"))
        s.commit()
    eng.dispose()


def run(path, sql):
    with closing(sqlite3.connect(str(path))) as c:
        c.execute(sql)
        c.commit()


def count(path):
    with closing(sqlite3.connect(str(path))) as c:
        return c.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]


def test_backup_roundtrip_restores_data_and_resume(tmp_path):
    db, backups, resume = tmp_path / "app.db", tmp_path / "backups", tmp_path / "resume"
    make_db(db, 2)
    resume.mkdir()
    (resume / "current.txt").write_text("my cv")
    z = create_backup(db, backups, resume)
    assert z.name.startswith("manual-")
    run(db, "DELETE FROM contacts")
    (resume / "current.txt").unlink()
    released = []
    restore_backup(z, db, backups, resume, lambda: released.append(1))
    assert count(db) == 2 and released == [1]
    assert (resume / "current.txt").read_text() == "my cv"
    assert any(b["kind"] == "pre-restore" for b in list_backups(backups))


def test_restore_rejects_tampered_foreign_and_non_zip(tmp_path):
    db = tmp_path / "app.db"
    make_db(db)
    z = create_backup(db, tmp_path / "b", tmp_path / "r")
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(z) as src, zipfile.ZipFile(bad, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            dst.writestr(name, data[:-10] + b"x" * 10 if name == "networkpilot.db" else data)
    with pytest.raises(BackupError):
        verify_backup(bad, tmp_path)
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../evil.txt", "x")
        zf.writestr("manifest.json", "{}")
    with pytest.raises(BackupError):
        verify_backup(evil, tmp_path)
    junk = tmp_path / "junk.zip"
    junk.write_bytes(b"not a zip")
    with pytest.raises(BackupError):
        verify_backup(junk, tmp_path)


def test_auto_backup_only_when_needed(tmp_path):
    db = tmp_path / "app.db"
    make_db(db, 1)
    first = ensure_recent_backup(db, tmp_path / "b", tmp_path / "r")
    assert first is not None and first.name.startswith("auto-")
    assert ensure_recent_backup(db, tmp_path / "b", tmp_path / "r") is None
    empty = tmp_path / "empty.db"
    make_db(empty, 0)
    assert ensure_recent_backup(empty, tmp_path / "b2", tmp_path / "r") is None


def test_backup_api_create_download_delete():
    with TestClient(app) as c:
        r = c.post("/api/backups")
        assert r.status_code == 200, r.text
        name = r.json()["name"]
        assert name in [b["name"] for b in c.get("/api/backups").json()]
        dl = c.get(f"/api/backups/{name}/download")
        assert dl.status_code == 200 and dl.content[:2] == b"PK"
        assert c.get("/api/backups/evil.zip/download").status_code == 404
        assert c.delete(f"/api/backups/{name}").status_code == 200
        assert c.delete(f"/api/backups/{name}").status_code == 404


def test_restore_api_needs_confirmation_and_app_keeps_working():
    with TestClient(app) as c:
        name = c.post("/api/backups").json()["name"]
        assert c.post(f"/api/backups/{name}/restore", json={"confirm": "yes"}).status_code == 400
        r = c.post(f"/api/backups/{name}/restore", json={"confirm": "RESTORE"})
        assert r.status_code == 200, r.text
        assert c.get("/api/health").status_code == 200
        junk = c.post("/api/backups/restore-upload", data={"confirm": "RESTORE"},
                      files={"file": ("x.zip", b"junk", "application/zip")})
        assert junk.status_code == 400
        c.delete(f"/api/backups/{name}")


@pytest.fixture
def two_contacts():
    ids = []
    with SessionLocal() as db:
        for k in ("1", "2"):
            c = Contact(dedupe_key=f"t08:{k}", full_name=f"Delete Me {k}", company="T08 Co")
            db.add(c)
            db.flush()
            ids.append(c.id)
        db.commit()
    yield ids
    with SessionLocal() as db:
        for c in db.scalars(select(Contact).where(Contact.dedupe_key.like("t08:%"))):
            db.delete(c)
        db.commit()


def test_delete_single_and_bulk(two_contacts):
    a, b = two_contacts
    with TestClient(app) as c:
        assert c.delete(f"/api/contacts/{a}").status_code == 200
        assert c.get(f"/api/contacts/{a}").status_code == 404
        assert c.delete(f"/api/contacts/{a}").status_code == 404
        r = c.post("/api/contacts/bulk-delete", json={"ids": [b, 99999999]})
        assert r.status_code == 200 and r.json()["deleted"] == 1


def test_destructive_endpoints_need_typed_confirmation(two_contacts):
    with TestClient(app) as c:
        assert c.post("/api/data/delete-contacts", json={"confirm": "delete"}).status_code == 400
        assert c.post("/api/data/delete-contacts", json={"confirm": "DELETE"}).status_code == 200
        assert c.get("/api/health").json()["contacts"] == 0
        assert c.post("/api/data/delete-imports", json={"confirm": "DELETE"}).status_code == 200
        assert c.post("/api/data/erase-all", json={"confirm": "nope"}).status_code == 400
        assert c.post("/api/data/erase-all", json={"confirm": "DELETE"}).status_code == 200
        assert c.get("/api/settings/career").json()["target_roles"]


def test_rejects_foreign_host_and_cross_site_writes():
    with TestClient(app) as c:
        assert c.get("/api/health", headers={"host": "evil.example.com"}).status_code == 400
        assert c.post("/api/scoring/run", headers={"origin": "https://evil.example.com"}).status_code == 403
        assert c.post("/api/scoring/run", headers={"origin": "http://localhost:3000"}).status_code == 200
