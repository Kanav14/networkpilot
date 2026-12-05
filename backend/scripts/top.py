"""Top-N scored contacts WITHOUT names, for reviewing scoring. Usage: python scripts/top.py [N] [--q text]"""
import sys

import httpx

args = sys.argv[1:]
q = ""
if "--q" in args:
    i = args.index("--q")
    q = args[i + 1]
    del args[i:i + 2]
n = int(args[0]) if args else 25
with httpx.Client(base_url="http://localhost:8000", timeout=60) as c:
    items = c.get("/api/contacts", params={"sort": "score", "dir": "desc", "page_size": min(n, 200), "q": q}).json()["items"]
    for rank, it in enumerate(items, 1):
        d = c.get(f"/api/contacts/{it['id']}").json()
        print(f"#{rank:<3} {it['relevance_score']:>3}  {it['category'] or '-':<22} {it['position'] or '-'} @ {it['company'] or '-'}")
        print("      " + " | ".join(f"{p['label']} {p['points']}" for p in d["score_parts"] if p["points"]))
