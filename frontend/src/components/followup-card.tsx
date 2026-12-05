"use client";
import { useEffect, useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { JSON_HEADERS, fmtDate, request } from "@/lib/format";
import { ResponseForm } from "./response-form";

type Plan = { action: string; rule: string; due_on: string | null; stop: boolean };
type Props = { contactId: number; status: string; nextFollowUp: string | null; onChanged: () => Promise<void> };

export function FollowupCard({ contactId, status, nextFollowUp, onChanged }: Props) {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    request<Plan>(`/api/contacts/${contactId}/follow-up-plan`)
      .then((p) => alive && setPlan(p))
      .catch(() => alive && setPlan(null));
    return () => {
      alive = false;
    };
  }, [contactId, status, nextFollowUp]);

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

  const useDate = () => act("date", () => request(`/api/contacts/${contactId}`, {
    method: "PATCH", headers: JSON_HEADERS, body: JSON.stringify({ next_follow_up: plan?.due_on }),
  }));
  const draft = () => act("draft", () => request(`/api/contacts/${contactId}/follow-up-draft`, { method: "POST" }));

  return (
    <section className="rounded-xl border p-5">
      <h2 className="mb-3 font-medium">Follow-up plan</h2>
      {plan && (
        <div className="space-y-2 text-sm">
          <div className="font-medium">{plan.action}</div>
          <div className="text-muted-foreground">{plan.rule}</div>
          {plan.due_on && <div>Suggested date: <b>{fmtDate(plan.due_on)}</b></div>}
          {nextFollowUp && <div className="text-muted-foreground">Scheduled: {fmtDate(nextFollowUp)}</div>}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2 text-sm">
        {plan?.due_on && plan.due_on !== nextFollowUp && (
          <button onClick={useDate} disabled={busy !== null} className="rounded-md border px-3 py-1.5 hover:bg-accent disabled:opacity-40">Use suggested date</button>
        )}
        <button onClick={() => setOpen((v) => !v)} className="rounded-md border px-3 py-1.5 hover:bg-accent">Record response</button>
        <button onClick={draft} disabled={busy !== null} className="flex items-center gap-2 rounded-md border px-3 py-1.5 hover:bg-accent disabled:opacity-40">
          {busy === "draft" ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />} Draft follow-up with AI
        </button>
      </div>
      {busy === "draft" && <div className="mt-2 text-xs text-muted-foreground">Writing locally, 10 to 30 seconds…</div>}
      {error && <div className="mt-3 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}
      {open && <ResponseForm contactId={contactId} onCancel={() => setOpen(false)} onDone={async () => { setOpen(false); await onChanged(); }} />}
    </section>
  );
}
