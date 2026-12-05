import io
import time
import zipfile

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import app
from app.models import Contact, Message

ME = "https://www.linkedin.com/in/me-self"
MSG_HEADER = "CONVERSATION ID,CONVERSATION TITLE,FROM,SENDER PROFILE URL,TO,RECIPIENT PROFILE URLS,DATE,SUBJECT,CONTENT,FOLDER,ATTACHMENTS"
FILES = {
    "Connections.csv": (
        'Notes:,,,,,,\n"Synthetic note, with a comma",,,,,,\n,,,,,,\n'
        "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
        "Ada,Lovelace,https://www.linkedin.com/in/ada-l,,Analytical Engines Inc,Engineering Director,05-Nov-25\n"
        "Grace,Hopper,https://www.linkedin.com/in/grace-h/,grace@example.com,Navy Labs,Recruiter,14-Mar-24\n"
        "Ada,Lovelace,https://www.linkedin.com/in/ADA-L/,,,,05-Nov-25\n"
        ",,,,,,02-Jan-24\n"
    ),
    "messages.csv": (
        MSG_HEADER + "\n"
        f"c1,,Me Self,{ME},Ada Lovelace,https://www.linkedin.com/in/ada-l,2025-11-06 10:00:00 UTC,,Hi Ada,INBOX,\n"
        f"c1,,Ada Lovelace,https://www.linkedin.com/in/ada-l,Me Self,{ME},2025-11-06 11:00:00 UTC,,Hello back,INBOX,\n"
        f"c2,,Me Self,{ME},Grace Hopper,https://www.linkedin.com/in/grace-h,2024-03-15 09:00:00 UTC,,Nice to connect,ARCHIVE,\n"
        f"c3,,Spam Bot,https://www.linkedin.com/in/spam-bot,Me Self,{ME},2025-01-01 00:00:00 UTC,,Buy now,SPAM,\n"
        f"c4,,Me Self,{ME},Bob X,https://www.linkedin.com/in/bob-x,2025-02-01 00:00:00 UTC,,Hello Bob,INBOX,\n"
    ),
    "Invitations.csv": (
        "From,To,Sent At,Message,Direction,inviterProfileUrl,inviteeProfileUrl\n"
        f'Me Self,Grace Hopper,"11/05/25, 9:15 AM",,OUTGOING,{ME},https://www.linkedin.com/in/grace-h\n'
        f'Ada Lovelace,Me Self,"11/04/25, 8:00 PM",Lets connect,INCOMING,https://www.linkedin.com/in/ada-l,{ME}\n'
    ),
    "Positions.csv": "Company Name,Title,Description,Location,Started On,Finished On\nAcme Cloud,DevOps Engineer,,Remote,Jan 2020,\n",
    "Education.csv": "School Name,Start Date,End Date,Notes,Degree Name,Activities\nState University,2010,2014,,BSc,\n",
    "Skills.csv": "Name\nTerraform\nKubernetes\n",
    "Profile.csv": ("First Name,Last Name,Maiden Name,Address,Birth Date,Headline,Summary,Industry,Zip Code,Geo Location,Twitter Handles,Websites,Instant Messengers\n"
                    'Me,Self,,,,Platform Engineer,Builds things,Software,,"City, US",,,\n'),
    "Jobs/Job Applications.csv": ("Application Date,Contact Email,Contact Phone Number,Company Name,Job Title,Job Url,Resume Name,Question And Answers\n"
                                  "1/1/25,,,Navy Labs Inc,SRE,,,\n"),
    "Company Follows.csv": "Organization,Followed On\nNavy Labs,01 Jan 2025\n",
}


def build_zip(files=FILES) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    return buf.getvalue()


def upload(client, data):
    return client.post("/api/imports", files={"file": ("export.zip", data, "application/zip")})


def run_import(client):
    r = upload(client, build_zip())
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    assert client.post(f"/api/imports/{bid}/commit").status_code == 200
    for _ in range(100):
        b = client.get(f"/api/imports/{bid}").json()
        if b["status"] in ("committed", "failed"):
            return b
        time.sleep(0.1)
    raise AssertionError("import did not finish")


def counts():
    with SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(Contact)),
                db.scalar(select(func.count()).select_from(Message)))


def test_preview_counts():
    with TestClient(app) as client:
        r = upload(client, build_zip())
    s = r.json()["preview"]["stats"]
    assert s["contacts_new"] == 2
    assert s["contacts_duplicate_in_file"] == 1
    assert s["contacts_skipped_no_identity"] == 1
    assert s["messages_spam_skipped"] == 1
    assert s["messages_matched"] == 3 and s["messages_unmatched"] == 1
    assert s["invites_matched"] == 2
    assert s["changes_total"] == 2 + 3 + 2
    assert s["own_positions"] == 1 and s["own_skills"] == 2 and s["company_signals"] == 2


def test_import_is_repeatable():
    with TestClient(app) as client:
        b1 = run_import(client)
        assert b1["status"] == "committed", b1
        assert b1["preview"]["result"]["messages_added"] == 3
        first = counts()
        assert first == (2, 3)
        b2 = run_import(client)
        assert b2["status"] == "committed", b2
        assert b2["preview"]["result"]["contacts_new"] == 0
        assert b2["preview"]["result"]["messages_added"] == 0
        assert counts() == first
        again = upload(client, build_zip()).json()["preview"]["stats"]
        assert again["changes_total"] == 0


def test_rejects_path_traversal():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Connections.csv", "x")
        zf.writestr("../evil.txt", "x")
    with TestClient(app) as client:
        assert upload(client, buf.getvalue()).status_code == 400


def test_rejects_non_zip():
    with TestClient(app) as client:
        assert upload(client, b"not a zip").status_code == 400
