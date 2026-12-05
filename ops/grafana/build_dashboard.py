"""Generates the Grafana dashboard JSON. Dashboards as code: edit this file, run `make dashboards`, commit the result."""
import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
PANELS = [
    ("Requests per second by route", [("sum by (route) (rate(networkpilot_http_requests_total[5m]))", "{{route}}")], "reqps"),
    ("5xx error ratio", [('sum(rate(networkpilot_http_requests_total{status=~"5.."}[5m])) / sum(rate(networkpilot_http_requests_total[5m]))', "errors")], "percentunit"),
    ("HTTP p95 latency", [("histogram_quantile(0.95, sum by (le) (rate(networkpilot_http_request_duration_seconds_bucket[5m])))", "p95")], "s"),
    ("AI requests by task and outcome", [("sum by (task, outcome) (rate(networkpilot_ai_requests_total[15m]))", "{{task}} {{outcome}}")], "reqps"),
    ("AI p95 latency by task", [("histogram_quantile(0.95, sum by (le, task) (rate(networkpilot_ai_request_duration_seconds_bucket[30m])))", "{{task}}")], "s"),
    ("AI tokens per second (last call)", [("networkpilot_ai_tokens_per_second", "tokens/s")], "short"),
    ("Memory and swap used", [("networkpilot_memory_used_percent", "memory"), ("networkpilot_swap_used_percent", "swap")], "percent"),
    ("Ollama resident memory", [("networkpilot_ollama_rss_bytes", "ollama")], "bytes"),
    ("Free disk and database size", [("networkpilot_disk_free_bytes", "disk free"), ("networkpilot_db_size_bytes", "database")], "bytes"),
    ("Follow-ups due and contacts", [("networkpilot_followups_due", "follow-ups due"), ("networkpilot_contacts", "contacts")], "short"),
]


def panel(i: int, title: str, exprs: list, unit: str) -> dict:
    return {"id": i + 1, "title": title, "type": "timeseries", "datasource": DS,
            "gridPos": {"x": (i % 2) * 12, "y": (i // 2) * 8, "w": 12, "h": 8},
            "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
            "targets": [{"refId": chr(65 + k), "expr": e, "legendFormat": legend, "datasource": DS} for k, (e, legend) in enumerate(exprs)]}


dashboard = {"uid": "networkpilot", "title": "NetworkPilot", "tags": ["networkpilot"], "schemaVersion": 39, "version": 1,
             "refresh": "15s", "time": {"from": "now-1h", "to": "now"},
             "panels": [panel(i, t, e, u) for i, (t, e, u) in enumerate(PANELS)]}
out = Path(__file__).parent / "dashboards" / "networkpilot.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(dashboard, indent=2))
print(f"wrote {out}")
