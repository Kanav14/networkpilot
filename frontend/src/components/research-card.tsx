"use client";
import { useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { JSON_HEADERS, fmtDateTime, request } from "@/lib/format";
import { cn } from "@/lib/utils";

export type Analysis = {
  current_role: string; current_company: string; seniority: string; background_summary: string;
  skills: string[]; overlap: string[]; why_approach: string; evidence: string[]; confidence: string;
  missing_info: string[];
  meta?: { model: string; analyzed_at: string; had_profile_text: boolean; dropped_unverified: number; tokens_per_second: number | null };
};

const CONF: Record<string, string> = {
  high: "bg-emerald-500/15 text-emerald-400",
  medium: "bg-amber-500/15 text-amber-500",
  low: "bg-zinc-500/15 text-zinc-400",
};

type Props = {
  contactId: number;
  researchText: string | null;
  analysis: Analysis | null;
  researchedAt: string | null;
  onChanged: () => Promise<void>;
};

export function ResearchCard({ contactId, researchText, analysis, researchedAt, onChanged }: Props) {
  const [text, setText] = useState(researchText ?? "");
  const [busy, setBusy] = useState<"save" | "analyze" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const dirty = text.trim() !== (researchText ?? "").trim();

  async function run(kind: "save" | "analyze", override?: string) {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "save") {
        await request(`/api/contacts/${contactId}/research`, { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify({ text: override ?? text }) });
      } else {
        await request(`/api/contacts/${contactId}/analyze`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ text: override ?? text }) });
      }
      await onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  }

  async function pasteAnalyze() {
    try {
      const clip = await navigator.clipboard.readText();
      if (!clip.trim()) {
        setError("The clipboard is empty. Copy the profile text first.");
        return;
      }
      setText(clip);
      await run("analyze", clip);
    } catch {
      setError("Clipboard access was blocked. Paste into the box instead.");
    }
  }

  return (
    <section className="rounded-xl border p-5">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-medium">Profile research</h2>
        {researchedAt && <span className="text-xs text-muted-foreground">Analyzed {fmtDateTime(researchedAt)}</span>}
      </div>
      <p className="mb-2 text-xs text-muted-foreground">
        Open their profile with the button above, copy the About and Experience text, and paste it here. It is analyzed locally and nothing leaves this machine.
      </p>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Paste profile text here…"
        className="min-h-32 w-full rounded-md border bg-transparent p-3 text-sm outline-none focus:ring-2 focus:ring-ring/50"
      />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          onClick={() => run("analyze")}
          disabled={busy !== null}
          className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
        >
          {busy === "analyze" ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
          {analysis ? "Re-analyze" : "Analyze with local AI"}
        </button>
        <button onClick={pasteAnalyze} disabled={busy !== null} className="rounded-md border px-4 py-2 text-sm hover:bg-accent disabled:opacity-40">Paste clipboard and analyze</button>
        <button onClick={() => run("save")} disabled={busy !== null || !dirty} className="rounded-md border px-4 py-2 text-sm hover:bg-accent disabled:opacity-40">
          Save text only
        </button>
        {busy === "analyze" && <span className="text-xs text-muted-foreground">Running on your Mac, usually 10 to 30 seconds…</span>}
      </div>
      {error && <div className="mt-3 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}

      {analysis && (
        <div className="mt-5 space-y-4 border-t pt-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{analysis.current_role || "Role unknown"}</span>
            {analysis.current_company && <span className="text-muted-foreground">at {analysis.current_company}</span>}
            <span className="rounded-full bg-accent px-2 py-0.5 text-xs">{analysis.seniority}</span>
            <span className={cn("rounded-full px-2 py-0.5 text-xs", CONF[analysis.confidence])}>{analysis.confidence} confidence</span>
          </div>
          {analysis.background_summary && <p>{analysis.background_summary}</p>}
          {analysis.why_approach && (
            <div>
              <div className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Why approach</div>
              <p>{analysis.why_approach}</p>
            </div>
          )}
          {analysis.overlap.length > 0 && (
            <div>
              <div className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Overlap with your experience</div>
              <ul className="list-inside list-disc space-y-0.5">{analysis.overlap.map((o) => <li key={o}>{o}</li>)}</ul>
            </div>
          )}
          {analysis.skills.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {analysis.skills.map((s) => <span key={s} className="rounded bg-accent px-1.5 py-0.5 text-xs">{s}</span>)}
            </div>
          )}
          {analysis.evidence.length > 0 && (
            <div>
              <div className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Evidence from the text</div>
              <ul className="space-y-0.5 text-muted-foreground">{analysis.evidence.map((e) => <li key={e}>“{e}”</li>)}</ul>
            </div>
          )}
          {analysis.missing_info.length > 0 && (
            <div className="text-xs text-muted-foreground">Missing: {analysis.missing_info.join("; ")}</div>
          )}
          {analysis.meta && (
            <div className="text-xs text-muted-foreground">
              {analysis.meta.model}
              {analysis.meta.tokens_per_second ? ` · ${analysis.meta.tokens_per_second} tok/s` : ""}
              {analysis.meta.dropped_unverified > 0 ? ` · ${analysis.meta.dropped_unverified} unverified items removed` : ""}
              {!analysis.meta.had_profile_text ? " · based on LinkedIn export data only" : ""}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
