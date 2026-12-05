"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { JSON_HEADERS, STATUS_STYLE, fmtDate, request } from "@/lib/format";
import { ResponseForm } from "@/components/response-form";
import { cn } from "@/lib/utils";

const TODAY = new Date().toLocaleDateString("en-CA");

type Row = {
  id: number; full_name: string; company: string | null; position: string | null; status: string;
  next_action: string | null; next_follow_up: string; days_overdue: number; last_activity: string | null;
  interactions: number; priority: string | null;
};
type Data = { overdue: Row[]; today: Row[]; week: Row[]; later: Row[]; total: number };

function when(r: Row) {
  if (r.days_overdue > 0) return `${r.days_overdue} day${r.days_overdue === 1 ? "" : "s"} overdue`;
  if (r.days_overdue === 0) return "Due today";
  const n = Math.round((new Date(`${r.next_follow_up}T00:00:00`).getTime() - new Date(`${TODAY}T00:00:00`).getTime()) / 86400000);
  return `In ${n} day${n === 1 ? "" : "s"}`;
}

function FollowupRow({ row, onChanged }: { row: Row; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  async function snooze(days: number) {
    setBusy(true);
    try {
      await request(`/api/contacts/${row.id}/snooze`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ days }) });
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-lg border p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <Link href={`/contacts/${row.id}`} className="font-medium hover:underline">{row.full_name}</Link>
          <span className="text-muted-foreground"> · {[row.position, row.company].filter(Boolean).join(" at ") || "No details"}</span>
          {row.next_action && <div className="text-muted-foreground">{row.next_action}</div>}
          <div className="mt-1 text-xs text-muted-foreground">
            {row.interactions} interaction{row.interactions === 1 ? "" : "s"}
            {row.last_activity ? ` · last activity ${fmtDate(row.last_activity)}` : ""}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className={cn("rounded-full px-2 py-0.5 text-xs", STATUS_STYLE[row.status])}>{row.status}</span>
          <span className={cn("text-xs", row.days_overdue > 0 ? "text-red-400" : "text-muted-foreground")}>{when(row)}</span>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        <select
          disabled={busy}
          defaultValue=""
          onChange={(e) => { if (e.target.value) snooze(Number(e.target.value)); e.target.value = ""; }}
          className="h-8 rounded-md border bg-transparent px-2 text-xs"
          aria-label="Snooze"
        >
          <option value="">Snooze…</option>
          <option value="1">1 day</option>
          <option value="3">3 days</option>
          <option value="7">1 week</option>
          <option value="14">2 weeks</option>
        </select>
        <button onClick={() => setOpen((v) => !v)} className="h-8 rounded-md border px-3 text-xs hover:bg-accent">Record response</button>
      </div>
      {open && <ResponseForm contactId={row.id} onCancel={() => setOpen(false)} onDone={() => { setOpen(false); onChanged(); }} />}
    </li>
  );
}

function Group({ title, rows, tone, onChanged }: { title: string; rows: Row[]; tone?: string; onChanged: () => void }) {
  if (rows.length === 0) return null;
  return (
    <section>
      <h2 className={cn("mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground", tone)}>{title} · {rows.length}</h2>
      <ul className="space-y-2">{rows.map((r) => <FollowupRow key={r.id} row={r} onChanged={onChanged} />)}</ul>
    </section>
  );
}

export default function FollowupsPage() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rev, setRev] = useState(0);

  useEffect(() => {
    request<Data>("/api/followups").then(setData).catch((e: Error) => setError(e.message));
  }, [rev]);

  const reload = () => setRev((v) => v + 1);
  const empty = data && data.total === 0;

  return (
    <div className="mx-auto max-w-4xl">
      <h1 className="text-xl font-semibold tracking-tight">Follow-ups</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        {data ? `${data.total.toLocaleString()} scheduled` : "Loading…"} · Messages marked Message Sent become Follow-up Due when their date arrives.
      </p>
      {error && <div className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}
      {empty && (
        <div className="mt-8 rounded-xl border border-dashed p-10 text-center text-sm text-muted-foreground">
          Nothing scheduled. Set a follow-up on a contact, or mark a draft as sent to get one automatically.
        </div>
      )}
      {data && (
        <div className="mt-6 space-y-6">
          <Group title="Overdue" rows={data.overdue} tone="text-red-400" onChanged={reload} />
          <Group title="Today" rows={data.today} onChanged={reload} />
          <Group title="Next 7 days" rows={data.week} onChanged={reload} />
          <Group title="Later" rows={data.later} onChanged={reload} />
        </div>
      )}
    </div>
  );
}
