"use client";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { JSON_HEADERS, request } from "@/lib/format";

const OUTCOMES: [string, string][] = [
  ["replied", "They replied"], ["in_discussion", "We are talking"], ["referral", "Referral is possible"],
  ["followed_up", "I sent a follow-up"], ["meeting", "We had a call or meeting"], ["not_interested", "Not interested, close it"],
];
const INPUT = "h-9 rounded-md border bg-transparent px-3 text-sm outline-none focus:ring-2 focus:ring-ring/50";

type Props = { contactId: number; onDone: () => Promise<void> | void; onCancel: () => void };

export function ResponseForm({ contactId, onDone, onCancel }: Props) {
  const [outcome, setOutcome] = useState("replied");
  const [notes, setNotes] = useState("");
  const [date, setDate] = useState("");
  const [none, setNone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await request(`/api/contacts/${contactId}/interactions`, {
        method: "POST", headers: JSON_HEADERS,
        body: JSON.stringify({ outcome, notes: notes.trim() || null, next_follow_up: date || null, clear_follow_up: none }),
      });
      await onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 space-y-3 rounded-lg border bg-accent/30 p-3 text-sm">
      <div className="flex flex-wrap gap-2">
        <select className={INPUT} value={outcome} onChange={(e) => setOutcome(e.target.value)} aria-label="Outcome">
          {OUTCOMES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <input type="date" className={INPUT} value={date} disabled={none} onChange={(e) => setDate(e.target.value)} aria-label="Next follow-up date" />
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          <input type="checkbox" checked={none} onChange={(e) => setNone(e.target.checked)} /> No follow-up needed
        </label>
      </div>
      <textarea
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        placeholder="What did they say? (optional)"
        className="min-h-16 w-full rounded-md border bg-transparent p-2 outline-none focus:ring-2 focus:ring-ring/50"
      />
      <p className="text-xs text-muted-foreground">Leave the date empty and the next follow-up is scheduled by the rules.</p>
      {error && <div className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2">{error}</div>}
      <div className="flex gap-2">
        <button onClick={save} disabled={busy} className="flex items-center gap-2 rounded-md bg-primary px-3 py-1.5 font-medium text-primary-foreground disabled:opacity-50">
          {busy && <Loader2 className="size-4 animate-spin" />} Save
        </button>
        <button onClick={onCancel} className="rounded-md border px-3 py-1.5 hover:bg-accent">Cancel</button>
      </div>
    </div>
  );
}
