"""Companies you applied to, saved or follow, with your connections there. Usage: python scripts/referral_leads.py [N] [--names]"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.importer.parsers import norm_company  # noqa: E402

DB = Path(__file__).resolve().parents[2] / "data" / "networkpilot.db"
args = [a for a in sys.argv[1:] if a != "--names"]
names = "--names" in sys.argv
limit = int(args[0]) if args else 20
RANK = {"applied": 3, "saved": 2, "followed": 1}

con = sqlite3.connect(str(DB))
signals = {}
for kind, company, norm, count in con.execute("SELECT kind, company, company_norm, count FROM company_signals"):
    cur = signals.get(norm)
    if cur is None or RANK[kind] > RANK[cur[0]]:
        signals[norm] = (kind, count, company)
people = {}
for name, company, position, score in con.execute("SELECT full_name, company, position, relevance_score FROM contacts WHERE company IS NOT NULL"):
    key = norm_company(company)
    if key in signals:
        people.setdefault(key, []).append((score or 0, name, position or "-"))
rows = sorted(people.items(), key=lambda kv: (-RANK[signals[kv[0]][0]], -len(kv[1]), -max(p[0] for p in kv[1])))
print(f"{len(people)} companies where you applied, saved or follow AND know someone\n")
for key, ppl in rows[:limit]:
    kind, count, company = signals[key]
    best = sorted(ppl, reverse=True)[:3]
    who = "; ".join((f"{nm}, " if names else "") + pos for _, nm, pos in best)
    print(f"{kind:8} x{count:<3} {company}: {len(ppl)} connections. Best: {who}")
