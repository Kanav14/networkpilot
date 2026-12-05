"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ExternalLink, Loader2, RefreshCw } from "lucide-react";
import { JSON_HEADERS, fmtDateTime, request } from "@/lib/format";
import { cn } from "@/lib/utils";

type Job = { title: string; location: string | null; url: string | null; us_ok: boolean };
type Top = { id: number; full_name: string; position: string | null; relevance_score: number | null; category: string | null };
type Item = {
  board_id: number; company: string; vendor: string; slug: string; status: string; verified: boolean;
  board_name: string | null; match_count: number; open_total: number; matches: Job[]; other_titles: string[];
  connections: number; top: Top[];
};
type Coverage = { found: number; not_found: number; rejected: number; by_vendor: Record<string, number>; jobs: number; matching: number };
type Status = {
  enabled: boolean; running: boolean; done: number; total: number; error: string | null; last_run: string | null;
  keywords: string; coverage: Coverage;
};

const INPUT = "h-9 rounded-md border bg-transparent px-3 text-sm outline-none focus:ring-2 focus:ring-ring/50";

function CompanyCard({ item, onChanged }: { item: Item; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(kind: "confirm" | "reject") {
    setBusy(true);
    setError(null);
    try {
      await request(`/api/hiring/boards/${item.board_id}/${kind}`, { method: "POST" });
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-xl border p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-base font-medium">{item.company}</span>
          <span className="rounded bg-accent px-1.5 py-0.5 text-xs">{item.vendor}</span>
          <span className={cn("rounded-full px-2 py-0.5 text-xs", item.verified ? "bg-emerald-500/15 text-emerald-400" : "bg-amber-500/15 text-amber-500")}>
            {item.verified ? "verified" : "unverified"}
          </span>
        </div>
        <span className="text-xs text-muted-foreground">{item.match_count} matching of {item.open_total} open</span>
      </div>
      {!item.verified && (
        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg bg-amber-500/10 p-3 text-xs">
          Matched by company name only. Is this the right company?
          <button onClick={() => act("confirm")} disabled={busy} className="rounded-md border px-2 py-1 hover:bg-accent">Yes, correct</button>
          <button onClick={() => act("reject")} disabled={busy} className="rounded-md border px-2 py-1 hover:bg-accent">Wrong company</button>
        </div>
      )}
      <ul className="mt-3 space-y-1">
        {item.matches.map((j) => (
          <li key={j.title + (j.url ?? "")} className="flex items-center justify-between gap-3">
            <span>{j.title} <span className="text-muted-foreground">· {j.location ?? "Location not listed"}</span></span>
            {j.url && <a href={j.url} target="_blank" rel="noopener noreferrer" className="text-muted-foreground hover:text-foreground" aria-label="Open job posting"><ExternalLink className="size-3.5" /></a>}
          </li>
        ))}
      </ul>
      {item.match_count === 0 && (
        <div className="mt-2 text-xs text-muted-foreground">
          The board works but no titles matched your keywords. Titles seen: {item.other_titles.join("; ") || "none"}. Add keywords above if these look relevant.
        </div>
      )}
      <div className="mt-3 border-t pt-3">
        <div className="text-xs text-muted-foreground">Your connections here: {item.connections}</div>
        <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {item.top.map((t) => (
            <Link key={t.id} href={`/contacts/${t.id}`} className="hover:underline">
              {t.full_name}<span className="text-muted-foreground"> · {t.position ?? "No position"}{t.relevance_score !== null ? ` · ${t.relevance_score}` : ""}</span>
            </Link>
          ))}
        </div>
      </div>
      {item.verified && <button onClick={() => act("reject")} disabled={busy} className="mt-3 text-xs text-muted-foreground hover:text-foreground">Wrong company</button>}
      {error && <div className="mt-2 text-xs text-red-400">{error}</div>}
    </li>
  );
}

export default function HiringPage() {
  const [status, setStatus] = useState<Status | null>(null);
  const [items, setItems] = useState<Item[] | null>(null);
  const [usOnly, setUsOnly] = useState(true);
  const [showEmpty, setShowEmpty] = useState(false);
  const [rev, setRev] = useState(0);
  const [limit, setLimit] = useState(100);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [manual, setManual] = useState({ company: "", url: "" });
  const [kw, setKw] = useState<string | null>(null);
  const running = status?.running ?? false;

  useEffect(() => {
    request<Status>("/api/hiring/status").then(setStatus).catch((e: Error) => setError(e.message));
  }, [rev]);
  useEffect(() => {
    request<Item[]>(`/api/hiring?us_only=${usOnly}&include_empty=${showEmpty}`).then(setItems).catch((e: Error) => setError(e.message));
  }, [usOnly, showEmpty, rev]);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setRev((v) => v + 1), 2000);
    return () => clearInterval(t);
  }, [running]);

  async function call(fn: () => Promise<unknown>, done?: string) {
    setError(null);
    setNote(null);
    try {
      await fn();
      if (done) setNote(done);
      setRev((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    }
  }
  const put = (path: string, body: unknown) => request(path, { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify(body) });
  const post = (path: string, body: unknown) => request(path, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) });

  const cov = status?.coverage;
  const vendors = cov ? Object.entries(cov.by_vendor).map(([k, v]) => `${v} ${k}`).join(", ") : "";

  return (
    <div className="mx-auto max-w-4xl">
      <h1 className="text-xl font-semibold tracking-tight">Hiring signals</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Open roles matching your targets, at companies where you know people. Only public job-board addresses are contacted,
        using company names only. No contact data is ever sent.
      </p>
      {error && <div className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}
      {note && <div className="mt-4 text-sm text-emerald-500">{note}</div>}

      {status && !status.enabled && (
        <div className="mt-6 rounded-xl border border-dashed p-6 text-sm">
          <div className="font-medium">Off by default</div>
          <p className="mt-1 text-muted-foreground">Turning this on lets NetworkPilot request public job boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Workday) for company names in your network.</p>
          <button onClick={() => call(() => put("/api/hiring/settings", { enabled: true }))} className="mt-4 rounded-md bg-primary px-4 py-2 font-medium text-primary-foreground">Turn on hiring signals</button>
        </div>
      )}

      {status?.enabled && (
        <>
          <div className="mt-6 flex flex-wrap items-center gap-3 text-sm">
            <select className={INPUT} value={limit} onChange={(e) => setLimit(Number(e.target.value))} aria-label="Companies to check">
              <option value={50}>Check up to 50 new companies</option><option value={100}>Check up to 100 new companies</option><option value={200}>Check up to 200 new companies</option>
            </select>
            <button onClick={() => call(() => post("/api/hiring/refresh", { max_companies: limit }))} disabled={running} className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 font-medium text-primary-foreground disabled:opacity-50">
              {running ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />} {running ? "Checking…" : "Refresh now"}
            </button>
            {running && <button onClick={() => call(() => post("/api/hiring/stop", {}))} className="rounded-md border px-3 py-2 hover:bg-accent">Stop</button>}
            <label className="flex items-center gap-2 text-muted-foreground"><input type="checkbox" checked={usOnly} onChange={(e) => setUsOnly(e.target.checked)} /> US roles only</label>
            <label className="flex items-center gap-2 text-muted-foreground"><input type="checkbox" checked={showEmpty} onChange={(e) => setShowEmpty(e.target.checked)} /> Show boards with no matching roles</label>
            <button onClick={() => call(() => put("/api/hiring/settings", { enabled: false }))} className="ml-auto text-xs text-muted-foreground hover:text-foreground">Turn off</button>
          </div>

          {cov && (
            <div className="mt-3 rounded-lg bg-accent/40 p-3 text-xs text-muted-foreground">
              {running && status.total > 0 ? `${status.done} of ${status.total} checked. ` : ""}
              Checked {cov.found + cov.not_found} companies: {cov.found} have a supported public job board{vendors ? ` (${vendors})` : ""}, {cov.not_found} use
              other career systems such as Workday or custom sites. {cov.jobs} open roles seen, {cov.matching} match your keywords.
              {status.last_run ? ` Last refresh ${fmtDateTime(status.last_run)}.` : ""}{status.error ? ` Error: ${status.error}` : ""}
            </div>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
            <span className="text-xs text-muted-foreground">Extra title keywords</span>
            <input className={cn(INPUT, "w-80")} placeholder="e.g. terraform, observability, finops" value={kw ?? status.keywords} onChange={(e) => setKw(e.target.value)} />
            <button disabled={kw === null} onClick={() => call(async () => { await put("/api/hiring/keywords", { keywords: kw ?? "" }); setKw(null); }, "Keywords saved and roles re-matched.")} className="rounded-md border px-3 py-1.5 hover:bg-accent disabled:opacity-40">Save</button>
          </div>
        </>
      )}

      {items && items.length === 0 && status?.enabled && !running && (
        <div className="mt-8 rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
          Nothing to show yet. Click Refresh now, or add a company by its careers page below.
        </div>
      )}
      <ul className="mt-6 space-y-3">{(items ?? []).map((i) => <CompanyCard key={i.board_id} item={i} onChanged={() => setRev((v) => v + 1)} />)}</ul>

      {status?.enabled && (
        <details className="mt-8 rounded-xl border p-4 text-sm" open={(cov?.not_found ?? 0) > (cov?.found ?? 0)}>
          <summary className="cursor-pointer font-medium">Add a company by its careers page</summary>
          <p className="mt-2 text-xs text-muted-foreground">
            Most large employers use Workday or a custom site. Open the company&apos;s careers page and paste its address, for example
            https://company.wd5.myworkdayjobs.com/Careers or https://boards.greenhouse.io/company. Supported: Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Workday.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <input className={INPUT} placeholder="Company name as on LinkedIn" value={manual.company} onChange={(e) => setManual({ ...manual, company: e.target.value })} />
            <input className={cn(INPUT, "w-96")} placeholder="Careers page address" value={manual.url} onChange={(e) => setManual({ ...manual, url: e.target.value })} />
            <button disabled={!manual.company.trim() || !manual.url.trim()} onClick={() => call(async () => { await post("/api/hiring/boards/manual", manual); setManual({ company: "", url: "" }); }, "Board added and verified.")} className="rounded-md border px-3 hover:bg-accent disabled:opacity-40">Add</button>
          </div>
        </details>
      )}
    </div>
  );
}
