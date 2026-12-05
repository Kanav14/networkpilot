"use client";
import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Avatar } from "@/components/avatar";
import { ContactDrawer } from "@/components/contact-drawer";
import { useToast } from "@/components/shell/toast";
import { STATUS_STYLE, fmtDate, fmtDateTime, fmtShort, request } from "@/lib/format";
import { cn } from "@/lib/utils";

type Metric = { key: string; label: string; value: number | null; prev: number | null; unit: string };
type QueueItem = { id: number; full_name: string; company: string | null; position: string | null; score: number | null; category: string | null; why: string; draft: string | null };
type Person = { id: number; full_name: string; company: string | null; position: string | null };
type Overview = { first_name: string; metrics: Metric[]; queue: QueueItem[]; replies: Person[]; recent: { type: string; full_name: string; contact_id: number; at: string }[] };
type Followup = { id: number; full_name: string; company: string | null; next_follow_up: string };
type Dash = { followups: { overdue: Followup[]; today: Followup[]; week: Followup[] }; pipeline: { status: string; count: number }[]; outreach_weekly: { week: string; sent: number; replies: number }[] };

function Greeting({ name }: { name: string }) {
  const now = new Date();
  const hour = now.getHours();
  const greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight">{greet}{name ? `, ${name}` : ""}</h1>
      <p className="mt-0.5 text-[13px] text-muted-foreground">{now.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })} · Job search · Local workspace</p>
    </div>
  );
}

function Panel({ title, action, children }: { title: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border bg-card">
      <div className="flex items-center justify-between border-b px-4 py-2.5">
        <h2 className="text-[13px] font-medium">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function Delta({ value, prev }: { value: number | null; prev: number | null }) {
  if (value === null || prev === null) return <span className="text-xs text-muted-foreground">&nbsp;</span>;
  const d = Math.round((value - prev) * 10) / 10;
  if (d === 0) return <span className="text-xs text-muted-foreground">No change</span>;
  return <span className={cn("text-xs", d > 0 ? "text-emerald-700 dark:text-emerald-400" : "text-red-700 dark:text-red-400")}>{d > 0 ? "▲" : "▼"} {Math.abs(d)} vs previous</span>;
}

const scoreStyle = (n: number) =>
  n >= 70 ? "bg-emerald-700/10 text-emerald-800 dark:text-emerald-400" : n >= 45 ? "bg-amber-600/10 text-amber-800 dark:text-amber-400" : "bg-stone-500/10 text-stone-600";

export default function Overview() {
  const toast = useToast();
  const [days, setDays] = useState(7);
  const [o, setO] = useState<Overview | null>(null);
  const [d, setD] = useState<Dash | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [tab, setTab] = useState<"followups" | "replies">("followups");

  const load = useCallback(() => {
    request<Overview>(`/api/overview?days=${days}`).then(setO).catch(() => toast("Could not load the overview. Is the backend running?", "error"));
  }, [days, toast]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    request<Dash>("/api/dashboard").then(setD).catch(() => undefined);
  }, []);

  const followups = d ? [...d.followups.overdue, ...d.followups.today, ...d.followups.week].slice(0, 8) : [];
  const pipeline = (d?.pipeline ?? []).filter((p) => p.status !== "Not Reviewed" && p.count > 0);
  const maxBar = Math.max(1, ...pipeline.map((p) => p.count));
  const weeks = d?.outreach_weekly ?? [];
  const maxWeek = Math.max(1, ...weeks.flatMap((w) => [w.sent, w.replies]));
  const placeholders = Array.from({ length: 6 }, (_, i) => ({ key: String(i), label: "", value: null, prev: null, unit: "" }));

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Suspense fallback={<div><h1 className="text-xl font-semibold tracking-tight">Welcome back</h1></div>}>
          <Greeting name={o?.first_name ?? ""} />
        </Suspense>
        <div className="flex rounded-md border bg-card p-0.5 text-[13px]" role="group" aria-label="Period">
          {[7, 30, 90].map((n) => (
            <button key={n} onClick={() => setDays(n)} className={cn("rounded px-3 py-1", days === n ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:text-foreground")}>{n} days</button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-3 lg:grid-cols-6">
        {(o?.metrics ?? placeholders).map((m) => (
          <div key={m.key} className="bg-card px-4 py-3">
            <div className="text-xs text-muted-foreground">{m.label || "\u00a0"}</div>
            <div className="mt-0.5 text-xl font-semibold tabular-nums">{m.value === null ? "–" : `${m.value.toLocaleString()}${m.unit}`}</div>
            <Delta value={m.value} prev={m.prev} />
          </div>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Panel title="Today's outreach" action={<span className="text-xs text-muted-foreground">Click a person to review the message</span>}>
            <ul className="divide-y">
              {(o?.queue ?? []).map((q) => (
                <li key={q.id}>
                  <button onClick={() => setOpen(q.id)} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-muted">
                    <Avatar name={q.full_name} size={32} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="text-[13px] font-medium">{q.full_name}</span>
                        {q.score !== null && <span className={cn("rounded px-1.5 text-xs tabular-nums", scoreStyle(q.score))}>{q.score}</span>}
                      </div>
                      <div className="truncate text-xs text-muted-foreground">{[q.position, q.company].filter(Boolean).join(" · ")}</div>
                      {q.why && <div className="mt-0.5 truncate text-xs">{q.why}</div>}
                    </div>
                    <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-xs", q.draft ? "bg-emerald-700/10 text-emerald-800 dark:text-emerald-400" : "bg-muted text-muted-foreground")}>{q.draft ? "Draft ready" : "Write draft"}</span>
                  </button>
                </li>
              ))}
              {o && o.queue.length === 0 && <li className="px-4 py-8 text-center text-[13px] text-muted-foreground">Nobody queued. Use New, then Score contacts.</li>}
            </ul>
          </Panel>
        </div>

        <Panel title="Needs attention" action={
          <div className="flex rounded-md border p-0.5 text-xs" role="tablist">
            <button role="tab" aria-selected={tab === "followups"} onClick={() => setTab("followups")} className={cn("rounded px-2 py-0.5", tab === "followups" && "bg-accent font-medium")}>Follow-ups {followups.length}</button>
            <button role="tab" aria-selected={tab === "replies"} onClick={() => setTab("replies")} className={cn("rounded px-2 py-0.5", tab === "replies" && "bg-accent font-medium")}>Replies {o?.replies.length ?? 0}</button>
          </div>
        }>
          {tab === "followups" ? (
            <ul className="divide-y">
              {followups.map((f) => (
                <li key={f.id}>
                  <Link href={`/contacts/${f.id}`} className="flex items-center justify-between gap-2 px-4 py-2 text-[13px] hover:bg-muted">
                    <span className="min-w-0 truncate"><span className="font-medium">{f.full_name}</span>{f.company && <span className="text-muted-foreground"> · {f.company}</span>}</span>
                    <span className="shrink-0 text-xs text-muted-foreground">{fmtDate(f.next_follow_up)}</span>
                  </Link>
                </li>
              ))}
              {d && followups.length === 0 && <li className="px-4 py-6 text-center text-[13px] text-muted-foreground">Nothing due this week.</li>}
              <li className="px-4 py-2 text-right text-xs"><Link href="/followups" className="text-muted-foreground hover:text-foreground">View all</Link></li>
            </ul>
          ) : (
            <ul className="divide-y">
              {(o?.replies ?? []).map((r) => (
                <li key={r.id}>
                  <Link href={`/contacts/${r.id}#reply`} className="flex items-center gap-2.5 px-4 py-2 text-[13px] hover:bg-muted">
                    <Avatar name={r.full_name} size={22} />
                    <span className="min-w-0 flex-1 truncate font-medium">{r.full_name}</span>
                    <span className="text-xs text-muted-foreground">Handle</span>
                  </Link>
                </li>
              ))}
              {o && o.replies.length === 0 && <li className="px-4 py-6 text-center text-[13px] text-muted-foreground">No replies waiting.</li>}
            </ul>
          )}
        </Panel>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Panel title="Outreach, last 8 weeks" action={<Link href="/analytics" className="text-xs text-muted-foreground hover:text-foreground">More in Analytics</Link>}>
            <div className="flex h-32 items-end gap-3 px-4 pb-3 pt-4">
              {weeks.map((w) => (
                <div key={w.week} className="flex flex-1 flex-col items-center gap-1">
                  <div className="flex h-20 w-full items-end justify-center gap-1">
                    <div className="w-2.5 rounded-t-sm bg-primary" style={{ height: `${(w.sent / maxWeek) * 100}%` }} title={`${w.sent} sent`} />
                    <div className="w-2.5 rounded-t-sm bg-foreground/40" style={{ height: `${(w.replies / maxWeek) * 100}%` }} title={`${w.replies} replies`} />
                  </div>
                  <div className="text-[10px] text-muted-foreground">{fmtShort(w.week)}</div>
                </div>
              ))}
            </div>
            {weeks.every((w) => w.sent === 0 && w.replies === 0) && <div className="border-t px-4 py-2 text-xs text-muted-foreground">Nothing logged yet. Messages you mark as sent appear here.</div>}
          </Panel>
        </div>
        <Panel title="Pipeline">
          <div className="space-y-2 px-4 py-3">
            {pipeline.map((p) => (
              <div key={p.status} className="text-xs">
                <div className="mb-1 flex justify-between"><span className={cn("rounded-full px-2", STATUS_STYLE[p.status])}>{p.status}</span><span className="tabular-nums text-muted-foreground">{p.count}</span></div>
                <div className="h-1 rounded-full bg-muted"><div className="h-1 rounded-full bg-primary" style={{ width: `${(p.count / maxBar) * 100}%` }} /></div>
              </div>
            ))}
            {d && pipeline.length === 0 && <div className="py-2 text-center text-[13px] text-muted-foreground">No one in the pipeline yet.</div>}
          </div>
        </Panel>
      </div>

      <details className="rounded-lg border bg-card">
        <summary className="cursor-pointer px-4 py-2.5 text-[13px] font-medium">Recent activity</summary>
        <ul className="divide-y border-t">
          {(o?.recent ?? []).map((a, i) => (
            <li key={i}><Link href={`/contacts/${a.contact_id}`} className="flex justify-between px-4 py-2 text-xs hover:bg-muted"><span><span className="font-medium">{a.type}</span> · {a.full_name}</span><span className="text-muted-foreground">{fmtDateTime(a.at)}</span></Link></li>
          ))}
          {o && o.recent.length === 0 && <li className="px-4 py-4 text-center text-xs text-muted-foreground">No activity yet.</li>}
        </ul>
      </details>

      {open !== null && <ContactDrawer id={open} onClose={() => setOpen(null)} onChanged={load} />}
    </div>
  );
}
