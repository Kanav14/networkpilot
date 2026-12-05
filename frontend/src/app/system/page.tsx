"use client";
import { useEffect, useState } from "react";
import { ChartCard, Spark } from "@/components/charts";
import { request } from "@/lib/format";
import { cn } from "@/lib/utils";

type Res = { ram_pct: number; ram_total_gb: number; swap_pct: number; swap_used_mb: number; cpu_pct: number; ollama_mb: number; disk_free_gb: number; db_mb: number };
type Sys = {
  ollama: { reachable: boolean; version: string | null; loaded: { name: string; size_mb: number }[] };
  model: string;
  resources: Res;
  series: { requests: { t: number; count: number; errors: number; p95_ms: number | null }[]; resources: (Res & { t: number })[] };
  ai: {
    summary: { calls: number; ok: number; failed: number; busy: number; retries: number; avg_seconds: number | null; avg_tps: number | null };
    calls: { at: number; task: string; model: string; outcome: string; seconds: number; tps: number | null; retries: number }[];
  };
  app: { contacts: number; followups_due: number; backups: number; backup_age_seconds: number | null; log_mb: number; db_mb: number };
  slowest: { route: string; count: number; p95_ms: number }[];
};

function Tile({ label, value, tone, hint }: { label: string; value: string; tone?: "ok" | "warn" | "bad"; hint?: string }) {
  const dot = tone === "bad" ? "bg-red-500" : tone === "warn" ? "bg-amber-500" : "bg-emerald-500";
  return (
    <div className="rounded-xl border p-4">
      <div className="flex items-center gap-2 text-sm text-muted-foreground"><span className={cn("size-2 rounded-full", dot)} />{label}</div>
      <div className="mt-2 text-lg font-medium">{value}</div>
      {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
    </div>
  );
}

const time = (s: number) => new Date(s * 1000).toLocaleTimeString();

export default function SystemPage() {
  const [d, setD] = useState<Sys | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [logs, setLogs] = useState<string[] | null>(null);

  useEffect(() => {
    const load = () => request<Sys>("/api/system").then(setD).catch((e: Error) => setError(e.message));
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  const r = d?.resources;
  const reqs = d?.series.requests ?? [];
  const total = reqs.reduce((a, x) => a + x.count, 0);
  const errs = reqs.reduce((a, x) => a + x.errors, 0);
  const p95s = reqs.map((x) => x.p95_ms);
  const lastP95 = [...p95s].reverse().find((v) => v !== null);
  const aiAge = d?.app.backup_age_seconds;

  return (
    <div className="mx-auto max-w-6xl">
      <h1 className="text-xl font-semibold tracking-tight">System</h1>
      <p className="mt-1 text-sm text-muted-foreground">Live health, resources and performance. Refreshes every 5 seconds. Nothing here contains personal data.</p>
      {error && <div className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}

      {d && r && (
        <>
          <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Tile label="Ollama" value={d.ollama.reachable ? `v${d.ollama.version}` : "Not running"} tone={d.ollama.reachable ? "ok" : "bad"}
                  hint={d.ollama.loaded.length ? d.ollama.loaded.map((m) => `${m.name} in memory (${m.size_mb} MB)`).join(", ") : "No model loaded right now"} />
            <Tile label="Memory" value={`${r.ram_pct}% of ${r.ram_total_gb} GB`} tone={r.ram_pct > 90 ? "bad" : r.ram_pct > 80 ? "warn" : "ok"} hint={`Ollama uses ${r.ollama_mb} MB`} />
            <Tile label="Swap" value={`${r.swap_pct}%`} tone={r.swap_pct > 50 ? "bad" : r.swap_pct > 20 ? "warn" : "ok"} hint={`${r.swap_used_mb} MB used. High swap slows the model`} />
            <Tile label="Disk free" value={`${r.disk_free_gb} GB`} tone={r.disk_free_gb < 5 ? "bad" : r.disk_free_gb < 10 ? "warn" : "ok"} hint={`Database ${r.db_mb} MB`} />
          </div>

          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <ChartCard title="Requests, last hour" value={total.toLocaleString()} hint="Per minute">
              <Spark values={reqs.map((x) => x.count)} fill />
            </ChartCard>
            <ChartCard title="Server errors, last hour" value={`${errs}`} hint={total ? `${((errs / total) * 100).toFixed(1)}% of requests` : "No requests yet"}>
              <Spark values={reqs.map((x) => x.errors)} className="text-red-400" fill />
            </ChartCard>
            <ChartCard title="p95 latency" value={lastP95 !== undefined && lastP95 !== null ? `${lastP95} ms` : "no data"} hint="Per minute, last hour">
              <Spark values={p95s} className="text-amber-400" />
            </ChartCard>
            <ChartCard title="Memory and swap" value={`${r.ram_pct}% / ${r.swap_pct}%`} hint="Recent samples, every 15 s">
              <div className="relative">
                <Spark values={d.series.resources.map((x) => x.ram_pct)} />
                <div className="absolute inset-0"><Spark values={d.series.resources.map((x) => x.swap_pct)} className="text-red-400" /></div>
              </div>
            </ChartCard>
            <ChartCard title="Ollama memory" value={`${r.ollama_mb} MB`} hint="Resident memory of the model server">
              <Spark values={d.series.resources.map((x) => x.ollama_mb)} className="text-emerald-400" fill />
            </ChartCard>
            <ChartCard title="CPU" value={`${r.cpu_pct}%`} hint="Whole machine">
              <Spark values={d.series.resources.map((x) => x.cpu_pct)} className="text-sky-400" fill />
            </ChartCard>
          </div>

          <section className="mt-6 rounded-xl border p-5">
            <h2 className="font-medium">Local AI</h2>
            <div className="mt-3 grid grid-cols-2 gap-3 text-sm md:grid-cols-6">
              {[["Calls", d.ai.summary.calls], ["OK", d.ai.summary.ok], ["Failed", d.ai.summary.failed], ["Busy", d.ai.summary.busy],
                ["Retries", d.ai.summary.retries], ["Avg tok/s", d.ai.summary.avg_tps ?? "n/a"]].map(([k, v]) => (
                <div key={String(k)}><div className="text-xs text-muted-foreground">{k}</div><div className="text-lg font-semibold tabular-nums">{v}</div></div>
              ))}
            </div>
            <p className="mt-2 text-xs text-muted-foreground">Retries are replies that failed validation and were regenerated. Many retries or failures mean the model is struggling with the task. Try a larger model.</p>
            <table className="mt-4 w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground"><tr><th className="py-1">Time</th><th>Task</th><th>Model</th><th>Result</th><th className="text-right">Seconds</th><th className="text-right">tok/s</th></tr></thead>
              <tbody>
                {d.ai.calls.map((c, i) => (
                  <tr key={i} className="border-t">
                    <td className="py-1">{time(c.at)}</td><td>{c.task}</td><td className="text-muted-foreground">{c.model}</td>
                    <td className={c.outcome === "ok" ? "text-emerald-400" : "text-red-400"}>{c.outcome}{c.retries ? ` (${c.retries} retry)` : ""}</td>
                    <td className="text-right tabular-nums">{c.seconds}</td><td className="text-right tabular-nums">{c.tps ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {d.ai.calls.length === 0 && <div className="mt-3 text-sm text-muted-foreground">No AI calls yet in this session.</div>}
          </section>

          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <section className="rounded-xl border p-5">
              <h2 className="font-medium">Slowest endpoints (p95, last hour)</h2>
              <ul className="mt-3 space-y-1 text-sm">
                {d.slowest.map((s) => (
                  <li key={s.route} className="flex justify-between gap-3"><code className="truncate text-xs">{s.route}</code><span className="tabular-nums text-muted-foreground">{s.p95_ms} ms · {s.count}</span></li>
                ))}
                {d.slowest.length === 0 && <li className="text-muted-foreground">No requests yet.</li>}
              </ul>
            </section>
            <section className="rounded-xl border p-5">
              <h2 className="font-medium">Data and backups</h2>
              <dl className="mt-3 space-y-1 text-sm">
                {[["Contacts", d.app.contacts.toLocaleString()], ["Follow-ups due", d.app.followups_due], ["Backups", d.app.backups],
                  ["Newest backup", aiAge === null || aiAge === undefined ? "none" : `${Math.round(aiAge / 3600)} h ago`], ["Log size", `${d.app.log_mb} MB`]].map(([k, v]) => (
                  <div key={String(k)} className="flex justify-between"><dt className="text-muted-foreground">{k}</dt><dd className="tabular-nums">{v}</dd></div>
                ))}
              </dl>
            </section>
          </div>

          <section className="mt-4 rounded-xl border p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-medium">Backend log</h2>
              <button className="text-sm text-muted-foreground hover:text-foreground" onClick={() => request<{ lines: string[] }>("/api/system/logs?lines=100").then((j) => setLogs(j.lines))}>
                {logs ? "Reload" : "Show recent lines"}
              </button>
            </div>
            {logs && <pre className="mt-3 max-h-72 overflow-auto rounded-md bg-accent p-3 text-xs">{logs.join("\n") || "Log is empty."}</pre>}
          </section>

          <section className="mt-4 rounded-xl border p-5 text-sm">
            <h2 className="font-medium">Prometheus</h2>
            <p className="mt-1 text-muted-foreground">Metrics are exposed at <code>http://localhost:8000/metrics</code> with route templates only, never names or ids. To graph them in Prometheus and Grafana without Docker:</p>
            <pre className="mt-2 overflow-auto rounded-md bg-accent p-3 text-xs">{`brew install prometheus grafana
prometheus --config.file=$HOME/networkpilot/ops/prometheus.yml
brew services start grafana     # http://localhost:3001 (add Prometheus at http://localhost:9090)`}</pre>
          </section>
        </>
      )}
    </div>
  );
}
