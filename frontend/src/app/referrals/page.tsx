"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { EyeOff } from "lucide-react";
import { Avatar } from "@/components/avatar";
import { JSON_HEADERS, STATUS_STYLE, request } from "@/lib/format";
import { cn } from "@/lib/utils";

type Person = { id: number; full_name: string; position: string | null; relevance_score: number | null; category: string | null; status: string };
type Item = {
  company: string; norm: string; applied: number; saved: number; followed: number; connections: number;
  actionable: number; rank: number; hidden: boolean; top: Person[];
};

const scoreStyle = (n: number) =>
  n >= 70 ? "bg-emerald-500/15 text-emerald-500" : n >= 45 ? "bg-amber-500/15 text-amber-500" : "bg-zinc-500/15 text-zinc-500";

export default function ReferralsPage() {
  const [items, setItems] = useState<Item[] | null>(null);
  const [kinds, setKinds] = useState<string[]>(["applied", "saved"]);
  const [showHidden, setShowHidden] = useState(false);
  const [rev, setRev] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    request<Item[]>(`/api/referrals?kinds=${kinds.join(",")}&include_hidden=${showHidden}`)
      .then(setItems)
      .catch((e: Error) => setError(e.message));
  }, [kinds, showHidden, rev]);

  const toggle = (k: string) => setKinds((v) => (v.includes(k) ? v.filter((x) => x !== k) : [...v, k]));
  const hide = (norm: string, hidden: boolean) =>
    request("/api/referrals/hide", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ company_norm: norm, hidden }) }).then(() => setRev((v) => v + 1));

  return (
    <div className="mx-auto max-w-4xl">
      <h1 className="text-xl font-semibold tracking-tight">Referral radar</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Companies you applied to, saved a job at, or follow, and the people you know there. Ranked by how strong your best three contacts are,
        plus how much you engaged with the company. LinkedIn does not export locations, so hide companies that are not relevant to you.
      </p>
      {error && <div className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}

      <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
        {[["applied", "Applied"], ["saved", "Saved"], ["followed", "Followed"]].map(([k, l]) => (
          <button key={k} onClick={() => toggle(k)} className={cn("rounded-full border px-3 py-1 text-xs transition-colors", kinds.includes(k) ? "border-primary bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent")}>{l}</button>
        ))}
        <label className="ml-2 flex items-center gap-2 text-xs text-muted-foreground"><input type="checkbox" checked={showHidden} onChange={(e) => setShowHidden(e.target.checked)} /> Show hidden</label>
        {items && <span className="ml-auto text-xs text-muted-foreground">{items.length} companies</span>}
      </div>

      <ul className="mt-5 space-y-4">
        {(items ?? []).map((it) => (
          <li key={it.norm} className={cn("rounded-2xl border bg-card p-5 shadow-sm", it.hidden && "opacity-60")}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-lg font-semibold">{it.company}</span>
                {it.applied > 0 && <span className="rounded-full bg-sky-500/15 px-2 py-0.5 text-xs text-sky-500">applied ×{it.applied}</span>}
                {it.saved > 0 && <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-xs text-amber-500">saved ×{it.saved}</span>}
                {it.followed > 0 && <span className="rounded-full bg-teal-500/15 px-2 py-0.5 text-xs text-teal-500">following</span>}
              </div>
              <div className="flex items-center gap-3 text-xs text-muted-foreground">
                <span>{it.connections} connections · {it.actionable} worth messaging</span>
                <button onClick={() => hide(it.norm, !it.hidden)} className="flex items-center gap-1 hover:text-foreground"><EyeOff className="size-3.5" /> {it.hidden ? "Unhide" : "Hide"}</button>
              </div>
            </div>
            <ul className="mt-3 divide-y">
              {it.top.map((p) => (
                <li key={p.id} className="flex items-center gap-3 py-2 text-sm">
                  <Avatar name={p.full_name} size={32} />
                  <div className="min-w-0 flex-1">
                    <Link href={`/contacts/${p.id}`} className="font-medium hover:underline">{p.full_name}</Link>
                    <div className="truncate text-xs text-muted-foreground">{p.position ?? "No position"}</div>
                  </div>
                  {p.category && <span className="hidden rounded-full bg-accent px-2 py-0.5 text-xs text-accent-foreground sm:inline">{p.category}</span>}
                  <span className={cn("rounded-full px-2 py-0.5 text-xs", STATUS_STYLE[p.status])}>{p.status}</span>
                  <span className={cn("w-9 rounded px-1.5 py-0.5 text-center text-xs tabular-nums", scoreStyle(p.relevance_score ?? 0))}>{p.relevance_score ?? 0}</span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
      {items && items.length === 0 && (
        <div className="mt-8 rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
          Nothing here yet. Import your export, then click Score contacts on the Contacts page.
        </div>
      )}
    </div>
  );
}
