import shutil
import urllib.request
import threading
import time
from collections import deque

import psutil
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

from .config import settings

REGISTRY = CollectorRegistry()
HTTP_REQUESTS = Counter("networkpilot_http_requests_total", "HTTP requests", ["method", "route", "status"], registry=REGISTRY)
HTTP_LATENCY = Histogram("networkpilot_http_request_duration_seconds", "HTTP request latency", ["route"],
                         buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60), registry=REGISTRY)
AI_REQUESTS = Counter("networkpilot_ai_requests_total", "Local AI requests", ["task", "outcome"], registry=REGISTRY)
AI_LATENCY = Histogram("networkpilot_ai_request_duration_seconds", "Local AI latency", ["task"],
                       buckets=(1, 2, 5, 10, 20, 30, 60, 120), registry=REGISTRY)
AI_RETRIES = Counter("networkpilot_ai_validation_retries_total", "Model replies that failed validation", registry=REGISTRY)
AI_TPS = Gauge("networkpilot_ai_tokens_per_second", "Tokens per second of the last AI call", registry=REGISTRY)
RAM_USED = Gauge("networkpilot_memory_used_percent", "System memory used", registry=REGISTRY)
SWAP_USED = Gauge("networkpilot_swap_used_percent", "Swap used", registry=REGISTRY)
OLLAMA_RSS = Gauge("networkpilot_ollama_rss_bytes", "Resident memory of Ollama processes", registry=REGISTRY)
DISK_FREE = Gauge("networkpilot_disk_free_bytes", "Free disk where data lives", registry=REGISTRY)
DB_SIZE = Gauge("networkpilot_db_size_bytes", "SQLite database size", registry=REGISTRY)
OLLAMA_UP = Gauge("networkpilot_ollama_up", "1 if the model server answers", registry=REGISTRY)
CONTACTS = Gauge("networkpilot_contacts", "Contacts in the database", registry=REGISTRY)
FOLLOWUPS_DUE = Gauge("networkpilot_followups_due", "Follow-ups due today or overdue", registry=REGISTRY)
BACKUP_AGE = Gauge("networkpilot_last_backup_age_seconds", "Age of the newest backup", registry=REGISTRY)

REQS: deque = deque(maxlen=20000)   # (timestamp, route, status, seconds). No personal data is ever stored here
AI_CALLS: deque = deque(maxlen=500)
RES: deque = deque(maxlen=480)      # resource samples every 15 seconds
_started = False
_lock = threading.Lock()


def _ollama_reachable() -> bool:
    if settings.ai_provider == "mock":
        return True
    try:
        urllib.request.urlopen(settings.ollama_url, timeout=1)
        return True
    except Exception:
        return False


def record_request(method: str, route: str, status: int, seconds: float) -> None:
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    HTTP_LATENCY.labels(route).observe(seconds)
    REQS.append((time.time(), route, status, seconds))


def record_ai(task: str, model: str, outcome: str, seconds: float, tps: float | None, retries: int) -> None:
    AI_REQUESTS.labels(task, outcome).inc()
    if outcome != "busy":
        AI_LATENCY.labels(task).observe(seconds)
    if retries:
        AI_RETRIES.inc(retries)
    if tps:
        AI_TPS.set(tps)
    AI_CALLS.append({"at": time.time(), "task": task, "model": model, "outcome": outcome,
                     "seconds": round(seconds, 1), "tps": tps, "retries": retries})


def resources() -> dict:
    vm, sw = psutil.virtual_memory(), psutil.swap_memory()
    ollama = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            if "ollama" in (p.info["name"] or "").lower():
                ollama += p.info["memory_info"].rss
        except (psutil.Error, TypeError, AttributeError):
            continue
    db = settings.data_dir / "networkpilot.db"
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return {"ram_pct": vm.percent, "ram_total_gb": round(vm.total / 1e9, 1), "swap_pct": sw.percent,
            "swap_used_mb": round(sw.used / 1e6), "cpu_pct": psutil.cpu_percent(interval=None),
            "ollama_mb": round(ollama / 1e6), "disk_free_gb": round(shutil.disk_usage(settings.data_dir).free / 1e9, 1),
            "db_mb": round(db.stat().st_size / 1e6, 1) if db.exists() else 0}


def sample_once() -> dict:
    r = resources()
    RAM_USED.set(r["ram_pct"])
    SWAP_USED.set(r["swap_pct"])
    OLLAMA_RSS.set(r["ollama_mb"] * 1e6)
    DISK_FREE.set(r["disk_free_gb"] * 1e9)
    DB_SIZE.set(r["db_mb"] * 1e6)
    OLLAMA_UP.set(1 if _ollama_reachable() else 0)
    RES.append({**r, "t": time.time()})
    return r


def start_sampler() -> None:
    global _started
    with _lock:
        if _started:
            return
        _started = True

    def loop() -> None:
        while True:
            try:
                sample_once()
            except Exception:
                pass
            time.sleep(15)

    threading.Thread(target=loop, daemon=True).start()


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def request_series(minutes: int = 60) -> list[dict]:
    start = time.time() - minutes * 60
    buckets: list[list] = [[] for _ in range(minutes)]
    for ts, _route, status, sec in list(REQS):
        if ts >= start:
            buckets[min(minutes - 1, int((ts - start) // 60))].append((status, sec))
    out = []
    for i, b in enumerate(buckets):
        lat = [s for _, s in b]
        p95 = percentile(lat, 0.95)
        out.append({"t": start + i * 60, "count": len(b), "errors": sum(1 for st, _ in b if st >= 500),
                    "p95_ms": round(p95 * 1000) if p95 is not None else None})
    return out


def slowest_routes(minutes: int = 60, n: int = 5) -> list[dict]:
    start = time.time() - minutes * 60
    by_route: dict[str, list[float]] = {}
    for ts, route, _status, sec in list(REQS):
        if ts >= start:
            by_route.setdefault(route, []).append(sec)
    rows = [{"route": r, "count": len(v), "p95_ms": round(percentile(v, 0.95) * 1000)} for r, v in by_route.items()]
    return sorted(rows, key=lambda x: -x["p95_ms"])[:n]


def ai_summary() -> dict:
    calls = list(AI_CALLS)
    ok = [c for c in calls if c["outcome"] == "ok"]
    secs = [c["seconds"] for c in ok]
    tps = [c["tps"] for c in ok if c["tps"]]
    return {"calls": len(calls), "ok": len(ok), "failed": sum(1 for c in calls if c["outcome"] in ("invalid", "error")),
            "busy": sum(1 for c in calls if c["outcome"] == "busy"), "retries": sum(c["retries"] for c in calls),
            "avg_seconds": round(sum(secs) / len(secs), 1) if secs else None,
            "avg_tps": round(sum(tps) / len(tps), 1) if tps else None}
