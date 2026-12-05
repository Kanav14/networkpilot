"""Synthetic demo workspace. Every person, company and message here is invented."""
import random
from datetime import date, timedelta

from sqlalchemy.orm import Session

from .ai.context import ensure_starter, set_setting
from .config import settings
from .importer.parsers import norm_company
from .models import (Activity, CompanyBoard, CompanySignal, Contact, JobPosting, Message, OwnEducation, OwnPosition,
                     Profile, now)
from .scoring.engine import run_scoring

FIRST = ("Aarav Ben Carla Dmitri Elena Farah Gabe Hana Ibrahim Jules Kiran Lena Mateo Nia Omar Priya Quinn Rosa Sam Tara "
         "Umar Vera Wen Xavier Yara Zane Amara Bruno Chloe Dev Esme Felix Gia Hugo Ines Jon Kofi Lucia Milo").split()
LAST = ("Adler Bianchi Castillo Dang Eriksson Fontaine Grewal Hartmann Ito Jensen Khan Lindqvist Moreau Nakamura Okafor "
        "Petrov Quintero Rahman Silva Tanaka Usman Varga Whitfield Xu Yilmaz Zhao Abbott Brandt Cruz Dube Evans Fischer "
        "Gomez Haddad Iyer Jovanovic Kowalski Lopez Mbeki Novak").split()
COMPANIES = ["Alder Systems", "Brightline Cloud", "Cobalt Harbor", "Driftwood Labs", "Evergreen Payments", "Fathom Data",
             "Granite Networks", "Harbor and Pine", "Ironbark Software", "Kestrel Logistics", "Lumen Freight", "Maple Quay",
             "Northgate Retail", "Oakhill Bank", "Pinecrest Media", "Quarry Analytics", "Redwood Mobility", "Saltmarsh AI",
             "Tidewater Insurance", "Upland Energy", "Vantage Robotics", "Willow Health", "Yarrow Security", "Zenith Telecom"]
TITLES = [("Technical Recruiter", 14), ("Talent Acquisition Partner", 8), ("DevOps Engineer", 14), ("Senior Site Reliability Engineer", 10),
          ("Platform Engineer", 10), ("Engineering Manager", 8), ("Director of Platform Engineering", 4), ("Cloud Solutions Architect", 6),
          ("Software Engineer", 12), ("Product Manager", 5), ("Account Executive", 4), ("Head of Infrastructure", 2), ("DevSecOps Engineer", 3)]
OUT = ["Thanks for connecting. I'm looking at platform roles and would value your view.", "Do you have a few minutes this week to talk about your team?",
       "I saw your team is growing. Is there anything open that fits DevOps work?"]
IN = ["Happy to chat. Send me a few details.", "Thanks for reaching out. We might have something soon.", "Sure, can you share your resume?"]
RESUME = """Alex Demo
Platform and DevOps engineer with 7+ years of experience.
Built a Terraform module library used across 40 AWS accounts, cutting new account setup from days to hours.
Cut Kubernetes cluster costs by 32 percent with right-sizing and autoscaling on EKS.
Reduced deployment time from 45 minutes to 8 minutes by moving pipelines to Argo CD and GitHub Actions.
Set up Prometheus and Grafana monitoring that halved incident detection time.
"""
PROOFS = ["Built a Terraform module library used across 40 AWS accounts.", "Cut Kubernetes cluster costs by 32 percent with right-sizing and autoscaling.",
          "Reduced deployment time from 45 minutes to 8 minutes with Argo CD.", "Set up Prometheus and Grafana monitoring that halved incident detection time."]


def seed_demo(db: Session) -> None:
    rng = random.Random(7)
    ensure_starter(db)
    today = date.today()
    stamp = now().replace(tzinfo=None)
    prof = db.get(Profile, 1)
    prof.headline, prof.key_skills = "Platform and DevOps engineer", "AWS, Kubernetes, Terraform, Argo CD, Prometheus, Grafana, Python"
    for key, value in {"career.first_name": "Alex", "career.experience": "7+ years", "career.ask_phrase": "DevOps, platform and SRE",
                       "career.proof_points": "\n".join(PROOFS), "resume.filename": "demo-resume.txt", "resume.text": RESUME,
                       "resume.uploaded_at": stamp.isoformat()}.items():
        set_setting(db, key, value)
    db.add_all([OwnPosition(company="Alder Systems", title="Senior Platform Engineer", started_on="Mar 2022", finished_on=None),
                OwnPosition(company="Cobalt Harbor", title="DevOps Engineer", started_on="Jun 2019", finished_on="Feb 2022"),
                OwnEducation(school="Northgate University", degree="BSc Computer Science")])

    contacts: list[Contact] = []
    titles, weights = [t for t, _ in TITLES], [w for _, w in TITLES]
    for i in range(settings.demo_size):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        slug = f"demo-{first}-{last}-{i}".lower()
        c = Contact(dedupe_key=f"in:{slug}", full_name=f"{first} {last}", linkedin_url=f"https://www.linkedin.com/in/{slug}",
                    company=rng.choice(COMPANIES), position=rng.choices(titles, weights=weights)[0],
                    connected_on=today - timedelta(days=rng.randint(5, 2900)))
        db.add(c)
        contacts.append(c)
    db.flush()

    for c in rng.sample(contacts, max(90, len(contacts) // 5)):  # a messaging history whose reply pattern depends on weekday and hour
        t = stamp - timedelta(days=rng.randint(20, 700), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        conv = f"demo-conv-{c.id}"
        c.messages.append(Message(source_hash=f"demo-{c.id}-0", conversation_id=conv, direction="out", sent_at=t, content=rng.choice(OUT)))
        p = 0.55 if t.weekday() in (1, 2, 3) and 8 <= t.hour <= 11 else 0.30 if t.weekday() < 5 else 0.12
        if rng.random() < p:
            c.messages.append(Message(source_hash=f"demo-{c.id}-1", conversation_id=conv, direction="in",
                                      sent_at=t + timedelta(hours=rng.randint(1, 40)), content=rng.choice(IN)))

    def log(c: Contact, kind: str, days: int) -> None:
        c.activities.append(Activity(type=kind, occurred_at=stamp - timedelta(days=days, hours=rng.randint(0, 8))))

    pool = [c for c in contacts if c.company != "Alder Systems"]
    rng.shuffle(pool)
    start = 0
    for status, n in [("Drafted", 4), ("Message Sent", 9), ("Replied", 4), ("In Discussion", 3), ("Referral Opportunity", 2),
                      ("To Approach", 6), ("Reviewed", 10)]:
        for c in pool[start:start + n]:
            c.status = status
            if status in ("Drafted", "Message Sent", "Replied", "In Discussion", "Referral Opportunity"):
                log(c, "Message drafted", rng.randint(20, 55))
            if status in ("Message Sent", "Replied", "In Discussion", "Referral Opportunity"):
                log(c, "Message sent", rng.randint(8, 50))
            if status == "Message Sent":
                c.next_follow_up = today + timedelta(days=rng.randint(-4, 6))
            if status in ("Replied", "In Discussion", "Referral Opportunity"):
                log(c, "Reply received", rng.randint(2, 25))
            if status in ("In Discussion", "Referral Opportunity"):
                log(c, "Conversation update", rng.randint(1, 10))
            if status == "Referral Opportunity":
                log(c, "Referral discussed", rng.randint(0, 5))
        start += n

    for k, comp in enumerate(rng.sample(COMPANIES, 14)):
        kind = "applied" if k < 7 else "saved" if k < 11 else "followed"
        db.add(CompanySignal(kind=kind, company=comp, company_norm=norm_company(comp), count=rng.randint(1, 4)))

    titles_open = ["Senior Platform Engineer", "Site Reliability Engineer", "DevOps Engineer", "Cloud Infrastructure Engineer",
                   "Account Executive", "Technical Recruiter"]
    for k, comp in enumerate(rng.sample(COMPANIES, 6)):
        board = CompanyBoard(company_norm=norm_company(comp), company=comp, vendor="greenhouse", slug=norm_company(comp).replace(" ", ""),
                             board_name=comp, status="confirmed", verified=True)
        db.add(board)
        db.flush()
        for j, title in enumerate(rng.sample(titles_open, rng.randint(3, 5))):
            db.add(JobPosting(board_id=board.id, company_norm=board.company_norm, external_id=f"demo-{k}-{j}", title=title,
                              location=rng.choice(["Remote - US", "Austin, TX", "New York, NY"]), url=f"https://example.com/jobs/{k}-{j}",
                              matches_target=title not in ("Account Executive", "Technical Recruiter"), us_ok=True))
    db.commit()
    run_scoring(db)

    from .outreach.drafts import generate
    from .routers.overview import pick_queue
    for c in pick_queue(db, 5):
        generate(db, c)
    db.commit()
