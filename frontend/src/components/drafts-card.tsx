"use client";
import Link from "next/link";
import { useState } from "react";
import { Check, Copy, ExternalLink, Loader2, Mail, PenLine, Sparkles, Trash2 } from "lucide-react";
import { JSON_HEADERS, fmtDateTime, request } from "@/lib/format";

type Draft = { id: number; approach: string; body: string; created_at: string | null };
type Props = { contactId: number; category: string | null; drafts: Draft[]; linkedinUrl?: string | null; email?: string | null; onChanged: () => Promise<void> | void };

const APPROACHES: [string, string][] = [
  ["recruiter", "Recruiter"], ["hiring_manager", "Hiring manager"], ["engineering_leader", "Engineering leader"],
  ["former_colleague", "Former colleague"], ["referral", "Referral or peer"],
];
const DEFAULT_FOR: Record<string, string> = {
  "Recruiter": "recruiter", "Hiring Manager": "hiring_manager", "Engineering Leader": "engineering_leader",
  "Cloud/DevOps Leader": "engineering_leader", "Former Colleague": "former_colleague",
};
const INPUT = "h-8 rounded-md border bg-card px-2.5 text-[13px] outline-none focus:border-primary";
const BTN = "flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-xs hover:bg-muted disabled:opacity-40";

export function DraftsCard({ contactId, category, drafts, linkedinUrl, email, onChanged }: Props) {
  const [approach, setApproach] = useState(DEFAULT_FOR[category ?? ""] ?? "referral");
  const [note, setNote] = useState("");
  const [variant, setVariant] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<number, string>>({});
  const [copied, setCopied] = useState<number | null>(null);

  async function act(name: string, fn: () => Promise<unknown>) {
    setBusy(name);
    setError(null);
    try {
      await fn();
      await onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  }

  const base = `/api/contacts/${contactId}/drafts`;
  const text = (d: Draft) => edits[d.id] ?? d.body;
  const generate = (v: number) => act("gen", () => request(`${base}/generate`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ approach, note: note.trim() || null, variant: v }) }));
  const another = () => { const v = variant + 1; setVariant(v); return generate(v); };
  const polish = (d: Draft) => act(`polish${d.id}`, () => request(`${base}/${d.id}/polish`, { method: "POST" }));
  const save = (d: Draft) => act(`save${d.id}`, async () => {
    await request(`${base}/${d.id}`, { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify({ body: edits[d.id] }) });
    setEdits((e) => { const n = { ...e }; delete n[d.id]; return n; });
  });
  const remove = (d: Draft) => act(`del${d.id}`, () => request(`${base}/${d.id}`, { method: "DELETE" }));
  const sent = (d: Draft) => {
    if (!window.confirm("Mark as sent? Only confirm if you already sent it. NetworkPilot never sends anything itself.")) return;
    return act(`sent${d.id}`, () => request(`${base}/${d.id}/mark-sent`, { method: "POST" }));
  };

  async function copy(d: Draft, open: boolean) {
    await navigator.clipboard.writeText(text(d));
    setCopied(d.id);
    setTimeout(() => setCopied(null), 1500);
    if (open && linkedinUrl) window.open(linkedinUrl, "_blank", "noopener,noreferrer");
  }

  return (
    <section className="rounded-lg border bg-card p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-[13px] font-medium">Outreach drafts</h2>
        <Link href="/setup" className="text-xs text-muted-foreground hover:text-foreground">Resume and proof points</Link>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">Built instantly from your proof points. Copy one and send it yourself. Check every fact first.</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input className={`${INPUT} w-72`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} placeholder="Optional: a sentence to include, e.g. I enjoyed your talk" aria-label="Sentence to include" />
        <select className={INPUT} value={approach} onChange={(e) => setApproach(e.target.value)} aria-label="Approach">
          {APPROACHES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <button onClick={() => generate(variant)} disabled={busy !== null} className="flex h-8 items-center gap-2 rounded-md bg-primary px-3 text-[13px] font-medium text-primary-foreground disabled:opacity-50">
          {busy === "gen" ? <Loader2 className="size-3.5 animate-spin" /> : <PenLine className="size-3.5" />} Generate
        </button>
        {drafts.length > 0 && <button onClick={another} disabled={busy !== null} className={BTN}>Another version</button>}
      </div>
      {error && <div className="mt-3 rounded-md border border-red-600/40 px-3 py-2 text-[13px] text-red-700 dark:text-red-400">{error}</div>}

      <div className="mt-4 space-y-3">
        {drafts.map((d) => {
          const dirty = edits[d.id] !== undefined && edits[d.id] !== d.body;
          return (
            <div key={d.id} className="rounded-md border p-3">
              <div className="mb-2 flex items-center justify-between text-xs text-muted-foreground">
                <span>{d.approach} · {fmtDateTime(d.created_at)}</span>
                <button onClick={() => remove(d)} aria-label="Delete draft"><Trash2 className="size-3.5 hover:text-red-600" /></button>
              </div>
              <textarea value={text(d)} onChange={(e) => setEdits((x) => ({ ...x, [d.id]: e.target.value }))} className="min-h-28 w-full resize-y rounded-md border bg-card p-2 text-[13px] leading-relaxed outline-none focus:border-primary" />
              <div className="mt-2 flex flex-wrap gap-1.5">
                <button onClick={() => copy(d, false)} className={BTN}>{copied === d.id ? <Check className="size-3 text-emerald-600" /> : <Copy className="size-3" />} {copied === d.id ? "Copied" : "Copy"}</button>
                {linkedinUrl && <button onClick={() => copy(d, true)} className={BTN}><ExternalLink className="size-3" /> Copy and open LinkedIn</button>}
                {email && <a href={`mailto:${email}?subject=${encodeURIComponent("Quick question")}&body=${encodeURIComponent(text(d))}`} className={BTN}><Mail className="size-3" /> Open in Mail</a>}
                <button onClick={() => polish(d)} disabled={busy !== null} className={BTN} title="Optional. Refused if the rewrite drops any name or number.">
                  {busy === `polish${d.id}` ? <Loader2 className="size-3 animate-spin" /> : <Sparkles className="size-3" />} Polish with AI
                </button>
                <button onClick={() => save(d)} disabled={!dirty || busy !== null} className={BTN}>Save edit</button>
                <button onClick={() => sent(d)} disabled={busy !== null} className={BTN}>I sent this</button>
              </div>
            </div>
          );
        })}
        {drafts.length === 0 && <div className="rounded-md border border-dashed p-4 text-[13px] text-muted-foreground">No drafts yet. Click Generate.</div>}
      </div>
    </section>
  );
}
