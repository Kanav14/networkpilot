"""Daily prep: refresh signals, re-score, schedule follow-ups, draft messages for the top people.
Never sends anything. Usage: python scripts/daily.py [--drafts 5] [--no-hiring]"""
import argparse
import logging
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.ai.context import get_setting  # noqa: E402
from app.ai.provider import AIError  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.followups.engine import sweep_followups  # noqa: E402
from app.logging_setup import setup_logging  # noqa: E402
from app.models import Draft, now  # noqa: E402
from app.outreach.drafts import generate  # noqa: E402
from app.routers.overview import pick_queue  # noqa: E402
from app.scoring.engine import run_scoring  # noqa: E402

log = logging.getLogger("networkpilot.daily")


def notify(message: str) -> None:
    safe = message.replace('"', "")
    subprocess.run(["osascript", "-e", f'display notification "{safe}" with title "NetworkPilot"'], check=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", type=int, default=5)
    ap.add_argument("--no-hiring", action="store_true")
    args = ap.parse_args()
    setup_logging()
    init_db()
    made = 0
    with SessionLocal() as db:
        if not args.no_hiring and get_setting(db, "hiring.enabled") == "1":
            from app.hiring import service
            service.refresh(db, 50)
        run_scoring(db)
        due = sweep_followups(db)
        cutoff = now() - timedelta(days=14)
        for c in pick_queue(db, args.drafts):
            if db.scalar(select(Draft.id).where(Draft.contact_id == c.id, Draft.created_at >= cutoff).limit(1)):
                continue
            try:
                generate(db, c)
                db.commit()
                made += 1
            except AIError as e:
                db.rollback()
                log.warning("daily drafting stopped: %s", type(e).__name__)
                break
    message = f"{made} drafts ready, {due} follow-ups became due. Open NetworkPilot to review."
    log.info(message)
    print(message)
    notify(message)


if __name__ == "__main__":
    main()
