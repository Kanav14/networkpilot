"""Times the main endpoints against the running backend. Usage: python scripts/bench.py"""
import statistics
import time

import httpx

CASES = [
    ("health", "/api/health"), ("contacts page", "/api/contacts?page_size=50"),
    ("search", "/api/contacts?q=engineer"), ("sort by score", "/api/contacts?sort=score&dir=desc"),
    ("filters", "/api/contacts?status=Not%20Reviewed&min_score=40"), ("duplicates", "/api/contacts?dupes=true"),
    ("facets", "/api/contacts/facets"), ("dashboard", "/api/dashboard"), ("pipeline", "/api/pipeline"),
    ("followups", "/api/followups"), ("csv export", "/api/contacts/export.csv"),
]

with httpx.Client(base_url="http://localhost:8000", timeout=60) as c:
    for name, path in CASES:
        times = []
        for _ in range(5):
            t = time.perf_counter()
            r = c.get(path)
            times.append((time.perf_counter() - t) * 1000)
            if r.status_code != 200:
                print(f"{name:14} HTTP {r.status_code}")
                break
        else:
            med = statistics.median(times)
            print(f"{name:14} median {med:7.1f} ms   max {max(times):7.1f} ms   {'SLOW' if med > 500 else 'ok'}")
