"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { JSON_HEADERS, STATUS_STYLE, request } from "@/lib/format";
import { cn } from "@/lib/utils";

const TODAY = new Date().toLocaleDateString("en-CA");

type Card = {
  id: number; full_name: string; company: string | null; position: string | null;
  relevance_score: number | null; category: string | null; next_follow_up: string | null;
};
type Column = { status: string; count: number; items: Card[] };

function scoreStyle(n: number) {
  return n >= 70 ? "bg-emerald-500/15 text-emerald-400" : n >= 45 ? "bg-amber-500/15 text-amber-500" : "bg-zinc-500/15 text-zinc-400";
}

export default function PipelinePage() {
  const [cols, setCols] = useState<Column[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState<{ id: number; from: string } | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [rev, setRev] = useState(0);

  useEffect(() => {
    request<Column[]>("/api/pipeline?limit=25").then(setCols).catch((e: Error) => setError(e.message));
  }, [rev]);

  async function drop(to: string) {
    setOver(null);
    if (!drag || drag.from === to || !cols) return;
    const moved = cols.find((c) => c.status === drag.from)?.items.find((i) => i.id === drag.id);
    if (!moved) return;
    const from = drag.from;
    setCols(cols.map((c) =>
      c.status === from ? { ...c, count: c.count - 1, items: c.items.filter((i) => i.id !== moved.id) }
      : c.status === to ? { ...c, count: c.count + 1, items: [moved, ...c.items] } : c));
    setDrag(null);
    try {
      await request(`/api/contacts/${moved.id}`, { method: "PATCH", headers: JSON_HEADERS, body: JSON.stringify({ status: to }) });
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not move the contact");
    }
    setRev((v) => v + 1);
  }

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight">Pipeline</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Drag a card to change its status. Each column shows the top 25 by score. You can also change status on a contact page.
      </p>
      {error && <div className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}

      <div className="mt-6 flex gap-3 overflow-x-auto pb-4">
        {(cols ?? []).map((col) => (
          <div
            key={col.status}
            onDragOver={(e) => { e.preventDefault(); setOver(col.status); }}
            onDragLeave={() => setOver((o) => (o === col.status ? null : o))}
            onDrop={() => drop(col.status)}
            className={cn("flex max-h-[75vh] w-72 shrink-0 flex-col rounded-xl border", over === col.status && "ring-2 ring-primary/50")}
          >
            <div className="flex items-center justify-between p-3">
              <span className={cn("rounded-full px-2 py-0.5 text-xs", STATUS_STYLE[col.status])}>{col.status}</span>
              <span className="text-xs tabular-nums text-muted-foreground">{col.count.toLocaleString()}</span>
            </div>
            <div className="flex-1 space-y-2 overflow-y-auto px-3 pb-3">
              {col.items.map((c) => (
                <div
                  key={c.id}
                  draggable
                  onDragStart={(e) => { e.dataTransfer.setData("text/plain", String(c.id)); setDrag({ id: c.id, from: col.status }); }}
                  onDragEnd={() => { setDrag(null); setOver(null); }}
                  className="cursor-grab rounded-lg border bg-background p-3 text-sm active:cursor-grabbing"
                >
                  <div className="flex items-start justify-between gap-2">
                    <Link href={`/contacts/${c.id}`} className="font-medium hover:underline">{c.full_name}</Link>
                    {c.relevance_score !== null && (
                      <span className={cn("rounded px-1.5 py-0.5 text-xs tabular-nums", scoreStyle(c.relevance_score))}>{c.relevance_score}</span>
                    )}
                  </div>
                  <div className="mt-1 truncate text-xs text-muted-foreground">{[c.position, c.company].filter(Boolean).join(" · ") || "No details"}</div>
                  {c.next_follow_up && (
                    <div className={cn("mt-2 text-xs", c.next_follow_up < TODAY ? "text-red-400" : "text-muted-foreground")}>
                      Follow-up {c.next_follow_up}
                    </div>
                  )}
                </div>
              ))}
              {col.items.length === 0 && <div className="py-6 text-center text-xs text-muted-foreground">Empty</div>}
              {col.count > col.items.length && (
                <Link href="/contacts" className="block py-2 text-center text-xs text-muted-foreground hover:text-foreground">
                  Showing {col.items.length} of {col.count.toLocaleString()}. See all in Contacts
                </Link>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
