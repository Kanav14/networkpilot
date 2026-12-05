"use client";
import { useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { JSON_HEADERS, request } from "@/lib/format";

type Proposal = { intent: string; summary: string; suggested_response: string; proposed_outcome: string; proposed_status: string; proposed_follow_up: string | null };

export function ReplyCard({ contactId, onChanged }: { contactId: number; onChanged: () => Promise<void> }) {
  const [text, setText] = useState("");
  const [p, setP] = useState<Proposal | null>(null);
  const [response, setResponse] = useState("");
  const [date, setDate] = useState("");
  const [saveDraft, setSaveDraft] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function analyze() {
    setBusy("analyze");
    setError(null);
    try {
      const r = await request<Proposal>(`/api/contacts/${contactId}/reply-assist`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ text }) });
      setP(r);
      setResponse(r.suggested_response);
      setDate(r.proposed_follow_up ?? "");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  }

  async function apply() {
    if (!p) return;
    setBusy("apply");
    setError(null);
    try {
      await request(`/api/contacts/${contactId}/interactions`, {
        method: "POST", headers: JSON_HEADERS,
        body: JSON.stringify({ outcome: p.proposed_outcome, notes: text.trim().slice(0, 1000), next_follow_up: date || null, clear_follow_up: !date }),
      });
      if (saveDraft && response.trim()) {
        await request(`/api/contacts/${contactId}/drafts`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ approach: "Reply", body: response.trim() }) });
      }
      setP(null);
      setText("");
      await onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="rounded-lg border bg-card p-4">
      <h2 className="text-[13px] font-medium">Their reply</h2>
      <p className="mt-1 text-xs text-muted-foreground">Paste what they wrote on LinkedIn. The AI proposes what to do, and nothing changes until you confirm.</p>
      <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste their reply here…" className="mt-3 min-h-20 w-full rounded-md border bg-card p-2 text-[13px] outline-none focus:border-primary" />
      <button onClick={analyze} disabled={busy !== null || text.trim().length < 3} className="mt-2 flex h-8 items-center gap-2 rounded-md border px-3 text-[13px] hover:bg-muted disabled:opacity-50">
        {busy === "analyze" ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />} Analyze reply
      </button>
      {error && <div className="mt-3 rounded-md border border-red-600/40 px-3 py-2 text-[13px] text-red-700 dark:text-red-400">{error}</div>}
      {p && (
        <div className="mt-4 space-y-3 border-t pt-4 text-[13px]">
          <div><span className="rounded-full bg-accent px-2 py-0.5 text-xs text-accent-foreground">{p.intent.replace("_", " ")}</span> <span className="ml-1">{p.summary}</span></div>
          <label className="block text-xs text-muted-foreground">Suggested response (edit freely)
            <textarea value={response} onChange={(e) => setResponse(e.target.value)} className="mt-1 min-h-24 w-full rounded-md border bg-card p-2 text-[13px] text-foreground outline-none focus:border-primary" />
          </label>
          <div className="rounded-md bg-muted p-3 text-xs">
            <div className="font-medium">If you confirm, NetworkPilot will:</div>
            <ul className="mt-1 list-inside list-disc text-muted-foreground">
              <li>Log their reply on the timeline</li>
              <li>Set the status to {p.proposed_status}</li>
              <li>{date ? "Schedule the next follow-up for the date below" : "Leave no follow-up scheduled"}</li>
              {saveDraft && <li>Save your response as a draft</li>}
            </ul>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2">Follow-up date <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="h-7 rounded-md border bg-card px-2 text-foreground" /></label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={saveDraft} onChange={(e) => setSaveDraft(e.target.checked)} /> Save response as draft</label>
            </div>
          </div>
          <div className="flex gap-2">
            <button onClick={apply} disabled={busy !== null} className="flex h-8 items-center gap-2 rounded-md bg-primary px-3 text-[13px] font-medium text-primary-foreground disabled:opacity-50">
              {busy === "apply" && <Loader2 className="size-3.5 animate-spin" />} Confirm and apply
            </button>
            <button onClick={() => setP(null)} className="h-8 rounded-md border px-3 text-[13px] hover:bg-muted">Discard</button>
          </div>
        </div>
      )}
    </section>
  );
}
