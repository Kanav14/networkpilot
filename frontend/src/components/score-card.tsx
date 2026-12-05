"use client";
import { useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { request } from "@/lib/format";
import { cn } from "@/lib/utils";

type Part = { label: string; points: number; max: number; why: string };
type Props = {
  contactId: number; score: number | null; reason: string | null; parts: Part[]; category: string | null;
  approach: string | null; strength: string | null; priority: string | null; hasResearch: boolean;
  onChanged: () => Promise<void>;
};

const PRIORITY: Record<string, string> = {
  High: "bg-emerald-500/15 text-emerald-400",
  Medium: "bg-amber-500/15 text-amber-500",
  Low: "bg-zinc-500/15 text-zinc-400",
};

export function ScoreCard({ contactId, score, reason, parts, category, approach, strength, priority, hasResearch, onChanged }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refine() {
    setBusy(true);
    setError(null);
    try {
      await request(`/api/contacts/${contactId}/score-ai`, { method: "POST" });
      await onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-xl border p-5">
      <h2 className="mb-3 font-medium">Why this person matters</h2>
      {score === null ? (
        <div className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          Not scored yet. Click <b>Score contacts</b> on the Contacts page.
        </div>
      ) : (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-2xl font-semibold tabular-nums">{score}</span>
            <span className="text-muted-foreground">/ 100</span>
            {category && <span className="rounded-full bg-accent px-2 py-0.5 text-xs">{category}</span>}
            {priority && <span className={cn("rounded-full px-2 py-0.5 text-xs", PRIORITY[priority])}>{priority} priority</span>}
            {strength && strength !== "none" && <span className="rounded-full bg-accent px-2 py-0.5 text-xs">{strength} relationship</span>}
          </div>
          {reason && <p>{reason}</p>}
          <div className="space-y-2">
            {parts.map((p) => (
              <div key={p.label}>
                <div className="flex justify-between text-xs">
                  <span className={p.points === 0 ? "text-muted-foreground" : ""}>{p.label}</span>
                  <span className={cn("tabular-nums", p.points < 0 ? "text-red-400" : "text-muted-foreground")}>{p.points > 0 && p.label === "AI adjustment" ? "+" : ""}{p.points} / {p.max}</span>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-muted">
                  <div className="h-1.5 rounded-full bg-primary/80" style={{ width: `${(Math.max(0, p.points) / p.max) * 100}%` }} />
                </div>
                <div className="mt-1 text-xs text-muted-foreground">{p.why}</div>
              </div>
            ))}
          </div>
          {approach && (
            <div>
              <div className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Recommended approach</div>
              <p>{approach}</p>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <button onClick={refine} disabled={busy || !hasResearch} className="flex items-center gap-2 rounded-md border px-3 py-2 hover:bg-accent disabled:opacity-40">
              {busy ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />} Refine with local AI
            </button>
            {!hasResearch && <span className="text-xs text-muted-foreground">Paste profile text below first.</span>}
          </div>
          {error && <div className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2">{error}</div>}
        </div>
      )}
    </section>
  );
}
