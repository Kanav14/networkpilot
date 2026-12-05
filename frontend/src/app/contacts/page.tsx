"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, ExternalLink, Filter, Gauge, Search, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { Avatar } from "@/components/avatar";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TODAY = new Date().toLocaleDateString("en-CA");

type Contact = {
  id: number; full_name: string; linkedin_url: string | null; company: string | null;
  position: string | null; location: string | null; connected_on: string | null;
  relevance_score: number | null; category: string | null; status: string;
  last_interaction: string | null; next_follow_up: string | null; tags: string[];
};
type PageData = { items: Contact[]; total: number; page: number; page_size: number };
type Facet = { name: string; count: number };
type Facets = { statuses: Facet[]; categories: Facet[]; tags: Facet[] };
type Filters = {
  q: string; company: string; position: string; location: string; tag: string; minScore: string;
  followFrom: string; followTo: string; status: string[]; category: string[]; unscored: boolean; dupes: boolean;
};

const EMPTY: Filters = {
  q: "", company: "", position: "", location: "", tag: "", minScore: "", followFrom: "", followTo: "",
  status: [], category: [], unscored: false, dupes: false,
};

const COLS = [
  { key: "name", label: "Name" }, { key: "company", label: "Company" }, { key: "position", label: "Position" },
  { key: "location", label: "Location" }, { key: "score", label: "Score" }, { key: "category", label: "Category" },
  { key: "status", label: "Status" }, { key: "last_interaction", label: "Last interaction" },
  { key: "next_follow_up", label: "Next follow-up" }, { key: "connected_on", label: "Connected" },
];
const TEXT_COLS = new Set(["name", "company", "position", "location", "category", "status"]);

const STATUS_STYLE: Record<string, string> = {
  "Not Reviewed": "bg-zinc-500/15 text-zinc-400",
  "Reviewed": "bg-blue-500/15 text-blue-400",
  "To Approach": "bg-emerald-500/15 text-emerald-400",
  "Drafted": "bg-amber-500/15 text-amber-500",
  "Message Sent": "bg-sky-500/15 text-sky-400",
  "Replied": "bg-emerald-500/15 text-emerald-400",
  "Follow-up Due": "bg-red-500/15 text-red-400",
  "In Discussion": "bg-teal-500/15 text-teal-400",
  "Referral Opportunity": "bg-amber-500/15 text-amber-400",
  "Closed": "bg-zinc-500/10 text-zinc-500",
  "Not Relevant": "bg-zinc-500/10 text-zinc-500",
};

const INPUT = "h-9 rounded-md border bg-transparent px-3 text-sm outline-none placeholder:text-muted-foreground focus:ring-2 focus:ring-ring/50";

function qs(f: Filters, extra: Record<string, string | number> = {}) {
  const p = new URLSearchParams();
  const simple: [string, string][] = [["q", f.q], ["company", f.company], ["position", f.position],
    ["location", f.location], ["tag", f.tag], ["min_score", f.minScore],
    ["followup_from", f.followFrom], ["followup_to", f.followTo]];
  simple.forEach(([k, v]) => v && p.set(k, v));
  f.status.forEach((s) => p.append("status", s));
  f.category.forEach((c) => p.append("category", c));
  if (f.unscored) p.set("unscored", "true");
  if (f.dupes) p.set("dupes", "true");
  Object.entries(extra).forEach(([k, v]) => p.set(k, String(v)));
  return p.toString();
}

function fmt(s: string | null) {
  if (!s) return "—";
  const d = s.length === 10 ? new Date(`${s}T00:00:00`) : new Date(s.endsWith("Z") ? s : `${s}Z`);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={cn("rounded-full border px-3 py-1 text-xs transition-colors",
        active ? "border-primary bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent")}
    >
      {children}
    </button>
  );
}

export default function ContactsPage() {
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [showFilters, setShowFilters] = useState(false);
  const [sort, setSort] = useState("score");
  const [dir, setDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [data, setData] = useState<PageData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [facets, setFacets] = useState<Facets | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [tagInput, setTagInput] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  const [scoring, setScoring] = useState(false);

  const query = qs(filters, { sort, dir, page, page_size: pageSize });

  useEffect(() => {
    const ctl = new AbortController();
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const r = await fetch(`${API}/api/contacts?${query}`, { signal: ctl.signal });
        if (!r.ok) throw new Error(String(r.status));
        setData(await r.json());
        setError(null);
      } catch (e) {
        if ((e as Error).name !== "AbortError") setError("Could not load contacts. Is the backend running?");
      } finally {
        if (!ctl.signal.aborted) setLoading(false);
      }
    }, 250);
    return () => {
      clearTimeout(t);
      ctl.abort();
    };
  }, [query, rev]);

  useEffect(() => {
    fetch(`${API}/api/contacts/facets`).then((r) => r.json()).then(setFacets).catch(() => setFacets(null));
  }, [rev]);

  async function scoreAll() {
    setScoring(true);
    try {
      const r = await fetch(`${API}/api/scoring/run`, { method: "POST" });
      if (!r.ok) throw new Error(String(r.status));
      const j = await r.json();
      setNotice(`Scored ${j.scored.toLocaleString()} contacts: ${j.high.toLocaleString()} high, ${j.medium.toLocaleString()} medium, ${j.low.toLocaleString()} low.`);
      setRev((v) => v + 1);
    } catch {
      setNotice("Scoring failed. Is the backend running?");
    } finally {
      setScoring(false);
    }
  }

  async function bulkDelete() {
    const n = selected.size;
    if (n === 0 || !window.confirm(`Delete ${n.toLocaleString()} contacts and all their messages, drafts and history? This cannot be undone.`)) return;
    const r = await fetch(`${API}/api/contacts/bulk-delete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids: Array.from(selected) }),
    });
    if (!r.ok) {
      setNotice("Delete failed.");
      return;
    }
    setNotice(`Deleted ${n.toLocaleString()} contacts.`);
    setSelected(new Set());
    setRev((v) => v + 1);
  }

  function update(patch: Partial<Filters>) {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(1);
    setSelected(new Set());
  }

  function sortBy(key: string) {
    if (sort === key) setDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSort(key);
      setDir(TEXT_COLS.has(key) ? "asc" : "desc");
    }
    setPage(1);
  }

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const allOnPage = items.length > 0 && items.every((c) => selected.has(c.id));
  const activeCount =
    [filters.company, filters.position, filters.location, filters.tag, filters.minScore, filters.followFrom, filters.followTo]
      .filter(Boolean).length + filters.status.length + filters.category.length + (filters.unscored ? 1 : 0) + (filters.dupes ? 1 : 0);

  function togglePage() {
    setSelected((s) => {
      const n = new Set(s);
      items.forEach((c) => (allOnPage ? n.delete(c.id) : n.add(c.id)));
      return n;
    });
  }

  async function selectAllMatching() {
    const r = await fetch(`${API}/api/contacts/ids?${qs(filters)}`);
    const j = await r.json();
    setSelected(new Set<number>(j.ids));
    if (j.truncated) setNotice("Selection limited to the first 10,000 matches.");
  }

  async function bulk(action: "add" | "remove") {
    const name = tagInput.trim();
    if (!name || selected.size === 0) return;
    const r = await fetch(`${API}/api/contacts/bulk-tag`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids: Array.from(selected), [action]: [name] }),
    });
    if (!r.ok) {
      setNotice("Tagging failed.");
      return;
    }
    setNotice(`${action === "add" ? "Added tag to" : "Removed tag from"} ${selected.size.toLocaleString()} contacts.`);
    setTagInput("");
    setRev((v) => v + 1);
  }

  return (
    <div className="mx-auto max-w-[1400px]">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Contacts</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {data ? `${total.toLocaleString()} contacts` : "Loading…"}
            {loading && data ? " · updating…" : ""}
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={scoreAll} disabled={scoring} className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm hover:bg-accent disabled:opacity-50">
            <Gauge className="size-4" /> {scoring ? "Scoring…" : "Score contacts"}
          </button>
          <a
          href={`${API}/api/contacts/export.csv?${qs(filters)}`}
          className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm hover:bg-accent"
        >
          <Download className="size-4" /> Export CSV
        </a>
        </div>
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        <div className="relative min-w-64 flex-1">
          <Search className="absolute left-3 top-2.5 size-4 text-muted-foreground" />
          <input
            value={filters.q}
            onChange={(e) => update({ q: e.target.value })}
            placeholder="Search name, company, position…"
            className={cn(INPUT, "w-full pl-9")}
          />
        </div>
        <button
          onClick={() => setShowFilters((v) => !v)}
          className={cn("flex items-center gap-2 rounded-md border px-3 text-sm hover:bg-accent", showFilters && "bg-accent")}
        >
          <Filter className="size-4" /> Filters
          {activeCount > 0 && <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground">{activeCount}</span>}
        </button>
        {activeCount + (filters.q ? 1 : 0) > 0 && (
          <button onClick={() => update(EMPTY)} className="flex items-center gap-1 px-2 text-sm text-muted-foreground hover:text-foreground">
            <X className="size-4" /> Clear
          </button>
        )}
      </div>

      {showFilters && (
        <div className="mt-3 space-y-4 rounded-xl border p-4">
          <div className="grid gap-3 md:grid-cols-4">
            <input className={INPUT} placeholder="Company" value={filters.company} onChange={(e) => update({ company: e.target.value })} />
            <input className={INPUT} placeholder="Position" value={filters.position} onChange={(e) => update({ position: e.target.value })} />
            <input className={INPUT} placeholder="Location" value={filters.location} onChange={(e) => update({ location: e.target.value })} />
            <input className={INPUT} placeholder="Min score (0-100)" type="number" min={0} max={100} value={filters.minScore} onChange={(e) => update({ minScore: e.target.value })} />
            <label className="flex items-center gap-2 text-xs text-muted-foreground">
              Follow-up from
              <input type="date" className={cn(INPUT, "flex-1")} value={filters.followFrom} onChange={(e) => update({ followFrom: e.target.value })} />
            </label>
            <label className="flex items-center gap-2 text-xs text-muted-foreground">
              to
              <input type="date" className={cn(INPUT, "flex-1")} value={filters.followTo} onChange={(e) => update({ followTo: e.target.value })} />
            </label>
            <select className={INPUT} value={filters.tag} onChange={(e) => update({ tag: e.target.value })}>
              <option value="">Any tag</option>
              {facets?.tags.map((t) => (
                <option key={t.name} value={t.name}>{t.name} ({t.count})</option>
              ))}
            </select>
          </div>
          <div className="flex flex-wrap gap-2">
            {facets?.statuses.map((s) => (
              <Chip key={s.name} active={filters.status.includes(s.name)} onClick={() => update({ status: toggle(filters.status, s.name) })}>
                {s.name} · {s.count.toLocaleString()}
              </Chip>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            {facets?.categories.map((c) => (
              <Chip key={c.name} active={filters.category.includes(c.name)} onClick={() => update({ category: toggle(filters.category, c.name) })}>
                {c.name} · {c.count.toLocaleString()}
              </Chip>
            ))}
            <Chip active={filters.unscored} onClick={() => update({ unscored: !filters.unscored })}>Unscored only</Chip>
            <Chip active={filters.dupes} onClick={() => update({ dupes: !filters.dupes })}>Possible duplicates</Chip>
          </div>
        </div>
      )}

      {notice && (
        <div className="mt-3 flex items-center justify-between rounded-md bg-accent px-3 py-2 text-sm">
          {notice}
          <button onClick={() => setNotice(null)} aria-label="Dismiss"><X className="size-4" /></button>
        </div>
      )}
      {error && <div className="mt-3 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}

      {selected.size > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border bg-accent/40 px-4 py-3 text-sm">
          <span className="font-medium">{selected.size.toLocaleString()} selected</span>
          <input className={cn(INPUT, "w-48")} placeholder="Tag name" value={tagInput} onChange={(e) => setTagInput(e.target.value)} />
          <button onClick={() => bulk("add")} disabled={!tagInput.trim()} className="rounded-md bg-primary px-3 py-1.5 text-primary-foreground disabled:opacity-40">Add tag</button>
          <button onClick={() => bulk("remove")} disabled={!tagInput.trim()} className="rounded-md border px-3 py-1.5 hover:bg-accent disabled:opacity-40">Remove tag</button>
          <button onClick={bulkDelete} className="rounded-md border border-red-500/40 px-3 py-1.5 text-red-400 hover:bg-red-500/10">Delete</button>
          <button onClick={() => setSelected(new Set())} className="ml-auto text-muted-foreground hover:text-foreground">Clear selection</button>
        </div>
      )}
      {allOnPage && total > items.length && selected.size < total && (
        <div className="mt-2 text-sm text-muted-foreground">
          All {items.length} on this page are selected.{" "}
          <button onClick={selectAllMatching} className="text-foreground underline">Select all {total.toLocaleString()} matching</button>
        </div>
      )}

      <div className={cn("mt-4 overflow-x-auto rounded-xl border", loading && "opacity-70")}>
        <table className="w-full min-w-[1100px] text-sm">
          <thead className="bg-accent/40 text-left text-xs text-muted-foreground">
            <tr>
              <th className="w-10 px-3 py-2"><input type="checkbox" checked={allOnPage} onChange={togglePage} aria-label="Select page" /></th>
              {COLS.map((c) => (
                <th key={c.key} className="px-3 py-2 font-medium">
                  <button onClick={() => sortBy(c.key)} className="flex items-center gap-1 hover:text-foreground">
                    {c.label}
                    {sort === c.key && (dir === "asc" ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />)}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((c) => (
              <tr key={c.id} className="border-t hover:bg-accent/30">
                <td className="px-3 py-2"><input type="checkbox" checked={selected.has(c.id)} onChange={() => setSelected((s) => { const n = new Set(s); if (n.has(c.id)) n.delete(c.id); else n.add(c.id); return n; })} aria-label={`Select ${c.full_name}`} /></td>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2 font-medium">
                    <Avatar name={c.full_name} />
                    <Link href={`/contacts/${c.id}`} className="hover:underline">{c.full_name}</Link>
                    {c.linkedin_url && (
                      <a href={c.linkedin_url} target="_blank" rel="noopener noreferrer" aria-label="Open LinkedIn profile" className="text-muted-foreground hover:text-foreground">
                        <ExternalLink className="size-3.5" />
                      </a>
                    )}
                  </div>
                  {c.tags.length > 0 && (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {c.tags.map((t) => <span key={t} className="rounded bg-accent px-1.5 py-0.5 text-[10px] text-muted-foreground">{t}</span>)}
                    </div>
                  )}
                </td>
                <td className="px-3 py-2 text-muted-foreground">{c.company ?? "—"}</td>
                <td className="max-w-64 truncate px-3 py-2 text-muted-foreground">{c.position ?? "—"}</td>
                <td className="px-3 py-2 text-muted-foreground">{c.location ?? "—"}</td>
                <td className="px-3 py-2">{c.relevance_score === null ? "—" : <span className={cn("rounded px-1.5 py-0.5 text-xs tabular-nums", c.relevance_score >= 70 ? "bg-emerald-500/15 text-emerald-400" : c.relevance_score >= 45 ? "bg-amber-500/15 text-amber-500" : "bg-zinc-500/15 text-zinc-400")}>{c.relevance_score}</span>}</td>
                <td className="px-3 py-2 text-muted-foreground">{c.category ?? "—"}</td>
                <td className="px-3 py-2"><span className={cn("rounded-full px-2 py-0.5 text-xs", STATUS_STYLE[c.status] ?? "bg-accent")}>{c.status}</span></td>
                <td className="px-3 py-2 text-muted-foreground">{fmt(c.last_interaction)}</td>
                <td className={cn("px-3 py-2", c.next_follow_up && c.next_follow_up < TODAY ? "text-red-400" : "text-muted-foreground")}>{fmt(c.next_follow_up)}</td>
                <td className="px-3 py-2 text-muted-foreground">{fmt(c.connected_on)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && items.length === 0 && (
          <div className="p-10 text-center text-sm text-muted-foreground">
            {activeCount === 0 && !filters.q ? (
              <>No contacts yet. <Link href="/import" className="underline">Import your LinkedIn export</Link>.</>
            ) : "No contacts match these filters."}
          </div>
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground">
        <span>
          {total === 0 ? "0" : `${((page - 1) * pageSize + 1).toLocaleString()}–${Math.min(page * pageSize, total).toLocaleString()}`} of {total.toLocaleString()}
        </span>
        <div className="flex items-center gap-2">
          <select className={INPUT} value={pageSize} onChange={(e) => { setPageSize(Number(e.target.value)); setPage(1); }}>
            {[25, 50, 100].map((n) => <option key={n} value={n}>{n} / page</option>)}
          </select>
          <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="rounded-md border p-2 hover:bg-accent disabled:opacity-40" aria-label="Previous page"><ChevronLeft className="size-4" /></button>
          <span>Page {page} of {pages}</span>
          <button disabled={page >= pages} onClick={() => setPage((p) => p + 1)} className="rounded-md border p-2 hover:bg-accent disabled:opacity-40" aria-label="Next page"><ChevronRight className="size-4" /></button>
        </div>
      </div>
    </div>
  );
}
