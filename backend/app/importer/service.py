import hashlib
import json
import logging
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select

from ..db import SessionLocal
from ..models import (Activity, CompanySignal, Contact, ImportBatch, Message, OwnEducation,
                      OwnPosition, Profile, now)
from .parsers import (CONNECTED_FMTS, INVITE_FMTS, MESSAGE_FMTS, find_member, find_members,
                      norm_company, parse_dt, read_table, slug_of, urls_in)
from .safe_zip import open_validated

log = logging.getLogger("networkpilot.import")


@dataclass
class Parsed:
    contacts: dict = field(default_factory=dict)
    messages: list = field(default_factory=list)
    invites: list = field(default_factory=list)
    own: dict = field(default_factory=lambda: {"positions": [], "education": [], "skills": []})
    signals: dict = field(default_factory=dict)
    me_slug: str | None = None
    stats: Counter = field(default_factory=Counter)
    warnings: list = field(default_factory=list)


def _h(*parts) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def parse_contacts(zf, P):
    m = find_member(zf, "Connections.csv")
    if not m:
        P.warnings.append("Connections.csv not found")
        return
    bad = Counter()
    for r in read_table(zf, m, ["First Name", "Last Name"], bad):
        first, last, url, company = r.get("First Name", ""), r.get("Last Name", ""), r.get("URL", ""), r.get("Company", "")
        slug = slug_of(url)
        if slug:
            key = f"in:{slug}"
        elif first or last:
            key = f"nm:{first}|{last}|{company}".lower()
        else:
            P.stats["contacts_skipped_no_identity"] += 1
            continue
        dt = parse_dt(r.get("Connected On"), CONNECTED_FMTS)
        if r.get("Connected On") and dt is None:
            P.stats["contact_date_errors"] += 1
        fields = {
            "full_name": f"{first} {last}".strip() or "(name hidden)",
            "linkedin_url": url or None,
            "email": r.get("Email Address") or None,
            "company": company or None,
            "position": r.get("Position") or None,
            "connected_on": dt.date() if dt else None,
        }
        if key in P.contacts:
            P.stats["contacts_duplicate_in_file"] += 1
            for k, v in fields.items():
                if v and not P.contacts[key].get(k):
                    P.contacts[key][k] = v
        else:
            P.contacts[key] = fields
    P.stats["contacts_malformed"] = bad["n"]
    if bad["no_header"]:
        P.warnings.append("Connections.csv header row not found")


def parse_messages(zf, P):
    m = find_member(zf, "messages.csv")
    if not m:
        P.warnings.append("messages.csv not found")
        return
    bad = Counter()
    rows = list(read_table(zf, m, ["CONVERSATION ID", "DATE"], bad))
    P.stats["messages_total"] = len(rows)
    P.stats["messages_malformed"] = bad["n"]
    convs = defaultdict(set)
    for r in rows:
        for u in [r.get("SENDER PROFILE URL", "")] + urls_in(r.get("RECIPIENT PROFILE URLS", "")):
            s = slug_of(u)
            if s:
                convs[s].add(r["CONVERSATION ID"])
    if not convs:
        return
    P.me_slug = max(convs, key=lambda s: len(convs[s]))
    for r in rows:
        if r.get("FOLDER") == "SPAM":
            P.stats["messages_spam_skipped"] += 1
            continue
        if not r.get("CONTENT"):
            P.stats["messages_empty_skipped"] += 1
            continue
        sender = slug_of(r.get("SENDER PROFILE URL", ""))
        people = {sender, *(slug_of(u) for u in urls_in(r.get("RECIPIENT PROFILE URLS", "")))} - {None, P.me_slug}
        if not people:
            P.stats["messages_no_counterpart"] += 1
            continue
        dt = parse_dt(r.get("DATE"), MESSAGE_FMTS)
        if dt is None:
            P.stats["message_date_errors"] += 1
        P.messages.append({"conv": r["CONVERSATION ID"], "dir": "out" if sender == P.me_slug else "in",
                           "at": dt, "content": r["CONTENT"], "folder": r.get("FOLDER") or None,
                           "people": sorted(people), "sender": sender})


def parse_invites(zf, P):
    m = find_member(zf, "Invitations.csv")
    if not m:
        return
    for r in read_table(zf, m, ["From", "To", "Direction"]):
        out = r.get("Direction", "").upper() == "OUTGOING"
        at = parse_dt(r.get("Sent At"), INVITE_FMTS)
        if at is None:
            P.stats["invite_date_errors"] += 1
        P.invites.append({"slug": slug_of(r.get("inviteeProfileUrl" if out else "inviterProfileUrl", "")),
                          "out": out, "at": at, "text": r.get("Message") or None})
    P.stats["invites_total"] = len(P.invites)


def parse_own(zf, P):
    own = P.own
    m = find_member(zf, "Profile.csv")
    if m:
        for r in read_table(zf, m, ["First Name", "Headline"]):
            own["headline"], own["summary"] = r.get("Headline") or None, r.get("Summary") or None
            break
    m = find_member(zf, "Positions.csv")
    if m:
        own["positions"] = [{"company": r["Company Name"], "title": r.get("Title") or None,
                             "location": r.get("Location") or None, "started_on": r.get("Started On") or None,
                             "finished_on": r.get("Finished On") or None}
                            for r in read_table(zf, m, ["Company Name", "Title"]) if r.get("Company Name")]
    m = find_member(zf, "Education.csv")
    if m:
        own["education"] = [{"school": r["School Name"], "degree": r.get("Degree Name") or None}
                            for r in read_table(zf, m, ["School Name"]) if r.get("School Name")]
    m = find_member(zf, "Skills.csv")
    if m:
        own["skills"] = [r["Name"] for r in read_table(zf, m, ["Name"]) if r.get("Name")]


def parse_signals(zf, P):
    specs = [("applied", r"jobs/job applications(_\d+)?\.csv", "Company Name"),
             ("saved", r"jobs/saved jobs(_\d+)?\.csv", "Company Name"),
             ("followed", r"company follows\.csv", "Organization")]
    for kind, pattern, col in specs:
        for member in find_members(zf, pattern):
            for r in read_table(zf, member, [col]):
                norm = norm_company(r.get(col))
                if norm:
                    s = P.signals.setdefault((kind, norm), {"company": r[col], "count": 0})
                    s["count"] += 1


def parse_export(zf) -> Parsed:
    P = Parsed()
    for fn in (parse_contacts, parse_messages, parse_invites, parse_own, parse_signals):
        fn(zf, P)
    return P


def build_preview(db, P) -> dict:
    existing = {c.dedupe_key: c for c in db.scalars(select(Contact))}
    known = {k[3:] for k in set(P.contacts) | set(existing) if k.startswith("in:")}
    new_keys = [k for k in P.contacts if k not in existing]
    changed = sum(1 for k, f in P.contacts.items() if k in existing
                  and any(v and getattr(existing[k], a) != v for a, v in f.items()))
    have_msg = set(db.scalars(select(Message.source_hash)))
    have_act = set(db.scalars(select(Activity.source_key).where(Activity.source_key.is_not(None))))
    matched = msgs_new = 0
    for m in P.messages:
        hit = known.intersection(m["people"])
        matched += bool(hit)
        for slug in hit:
            if _h("msg", m["conv"], str(m["at"]), m["sender"] or "", m["content"], slug) not in have_msg:
                msgs_new += 1
    inv = invs_new = 0
    for i in P.invites:
        if i["slug"] in known:
            inv += 1
            if _h("inv", i["slug"], str(i["out"]), str(i["at"])) not in have_act:
                invs_new += 1
    stats = dict(P.stats) | {
        "contacts_parsed": len(P.contacts), "contacts_new": len(new_keys),
        "contacts_existing": len(P.contacts) - len(new_keys), "contacts_changed": changed,
        "messages_importable": len(P.messages), "messages_matched": matched,
        "messages_unmatched": len(P.messages) - matched, "messages_new": msgs_new,
        "invites_matched": inv, "invites_unmatched": len(P.invites) - inv, "invites_new": invs_new,
        "own_positions": len(P.own["positions"]), "own_education": len(P.own["education"]),
        "own_skills": len(P.own["skills"]), "company_signals": len(P.signals),
        "changes_total": len(new_keys) + changed + msgs_new + invs_new,
    }
    sample = [{"name": P.contacts[k]["full_name"], "company": P.contacts[k]["company"],
               "position": P.contacts[k]["position"]} for k in new_keys[:8]]
    return {"stats": stats, "warnings": P.warnings, "sample_contacts": sample}


def _stage(db, batch, stage, pct):
    batch.stage, batch.progress = stage, pct
    db.commit()


def _commit_contacts(db, P, batch_id):
    existing = {c.dedupe_key: c for c in db.scalars(select(Contact))}
    new = upd = 0
    for key, f in P.contacts.items():
        c = existing.get(key)
        if c is None:
            c = Contact(dedupe_key=key, **f)
            c.activities.append(Activity(type="Contact imported", detail=f"Import #{batch_id}",
                                         source_key=_h("imported", key)))
            db.add(c)
            existing[key] = c
            new += 1
        else:
            changed = False
            for k, v in f.items():
                if v and getattr(c, k) != v:
                    setattr(c, k, v)
                    changed = True
            upd += changed
    db.flush()
    return new, upd, {k[3:]: c.id for k, c in existing.items() if k.startswith("in:")}


def _commit_messages(db, P, by_slug):
    have = set(db.scalars(select(Message.source_hash)))
    added = 0
    for m in P.messages:
        for slug in m["people"]:
            cid = by_slug.get(slug)
            if not cid:
                continue
            h = _h("msg", m["conv"], str(m["at"]), m["sender"] or "", m["content"], slug)
            if h in have:
                continue
            have.add(h)
            db.add(Message(contact_id=cid, source_hash=h, direction=m["dir"], sent_at=m["at"],
                           content=m["content"], conversation_id=m["conv"], folder=m["folder"]))
            added += 1
    return added


def _commit_invites(db, P, by_slug):
    have = set(db.scalars(select(Activity.source_key).where(Activity.source_key.is_not(None))))
    added = 0
    for i in P.invites:
        cid = by_slug.get(i["slug"])
        if not cid:
            continue
        key = _h("inv", i["slug"], str(i["out"]), str(i["at"]))
        if key in have:
            continue
        have.add(key)
        db.add(Activity(contact_id=cid, type="Invitation sent" if i["out"] else "Invitation received",
                        detail=i["text"], occurred_at=i["at"] or now(), source_key=key))
        added += 1
    return added


def _commit_own(db, P):
    own = P.own
    prof = db.get(Profile, 1)
    if prof is None:
        prof = Profile(id=1)
        db.add(prof)
    prof.headline = prof.headline or own.get("headline")
    prof.summary = prof.summary or own.get("summary")
    prof.key_skills = prof.key_skills or (", ".join(own["skills"]) or None)
    if not db.scalar(select(OwnPosition.id).limit(1)):
        db.add_all(OwnPosition(**p) for p in own["positions"])
    if not db.scalar(select(OwnEducation.id).limit(1)):
        db.add_all(OwnEducation(**e) for e in own["education"])
    sigs = {(s.kind, s.company_norm): s for s in db.scalars(select(CompanySignal))}
    for (kind, norm), v in P.signals.items():
        s = sigs.get((kind, norm))
        if s:
            s.company, s.count = v["company"], v["count"]
        else:
            db.add(CompanySignal(kind=kind, company_norm=norm, company=v["company"], count=v["count"]))


def run_commit(batch_id: int):
    """Runs in a background thread. Each stage commits and is safe to re-run."""
    db = SessionLocal()
    try:
        batch = db.get(ImportBatch, batch_id)
        with open_validated(Path(batch.zip_path)) as zf:
            P = parse_export(zf)
        _stage(db, batch, "contacts", 10)
        new, upd, by_slug = _commit_contacts(db, P, batch.id)
        _stage(db, batch, "messages", 45)
        msgs = _commit_messages(db, P, by_slug)
        _stage(db, batch, "invitations", 75)
        invs = _commit_invites(db, P, by_slug)
        _stage(db, batch, "profile", 90)
        _commit_own(db, P)
        data = json.loads(batch.preview_json or "{}")
        data["result"] = {"contacts_new": new, "contacts_updated": upd, "messages_added": msgs, "invites_added": invs}
        batch.preview_json = json.dumps(data)
        batch.rows_new, batch.rows_updated = new, upd
        batch.status, batch.stage, batch.progress, batch.finished_at = "committed", "done", 100, now()
        db.commit()
    except Exception as e:
        db.rollback()
        log.error("import %s failed: %s\n%s", batch_id, type(e).__name__, "".join(traceback.format_tb(e.__traceback__)))
        batch = db.get(ImportBatch, batch_id)
        batch.status, batch.error_log = "failed", f"{type(e).__name__} (see backend log)"
        db.commit()
    finally:
        db.close()
