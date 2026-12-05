"""Independent re-check of the "Best time to message" numbers. Prints counts and a sample of conversations (no names, no text).
Compare a few of them with your LinkedIn inbox: who wrote first, and did they reply?"""
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB = Path(__file__).resolve().parents[2] / "data" / "networkpilot.db"
rows = sqlite3.connect(str(DB)).execute(
    "SELECT conversation_id, direction, sent_at FROM messages WHERE sent_at IS NOT NULL ORDER BY conversation_id, sent_at").fetchall()
convs: dict = defaultdict(set)
for cid, direction, at in rows:
    convs[cid or ""].add((datetime.fromisoformat(at), direction))

started = replied = by_them = 0
sample = []
for cid, events in convs.items():
    ordered = sorted(events)
    t0, d0 = ordered[0]
    if d0 != "out":
        by_them += 1
        continue
    started += 1
    reply = next((t for t, d in ordered[1:] if d == "in" and t - t0 <= timedelta(days=14)), None)
    replied += bool(reply)
    if len(sample) < 15:
        local = t0.replace(tzinfo=timezone.utc).astimezone()
        outcome = f"replied after {(reply - t0).total_seconds() / 3600:.1f} h" if reply else "no reply within 14 days"
        sample.append(f"{local:%a %Y-%m-%d %H:%M}  {outcome}  ({len(ordered)} messages)")

print(f"messages: {len(rows)}   conversations: {len(convs)}")
print(f"started by you: {started}   started by them: {by_them}   your reply rate: {100 * replied / max(started, 1):.1f}%")
print("\nsample of conversations you started (local time):")
print("\n".join(sample))
