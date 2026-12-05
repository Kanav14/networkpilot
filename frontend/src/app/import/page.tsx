"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Loader2, TriangleAlert, Upload } from "lucide-react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Sample = { name: string; company: string | null; position: string | null };
type Preview = {
  stats: Record<string, number>;
  warnings: string[];
  sample_contacts: Sample[];
  result?: Record<string, number>;
};
type Batch = {
  id: number;
  filename: string;
  status: string;
  stage: string;
  progress: number;
  error: string | null;
  preview: Preview | null;
};

const TILES: [string, string][] = [
  ["contacts_new", "New contacts"],
  ["contacts_existing", "Already imported"],
  ["contacts_duplicate_in_file", "Duplicates in file"],
  ["contacts_skipped_no_identity", "Skipped (no name or URL)"],
  ["messages_matched", "Messages matched"],
  ["messages_unmatched", "Messages from non-connections"],
  ["messages_spam_skipped", "Spam skipped"],
  ["invites_matched", "Invitations matched"],
];

export default function ImportPage() {
  const [batch, setBatch] = useState<Batch | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const running = batch?.status === "running";
  const batchId = batch?.id;

  useEffect(() => {
    if (!running || batchId === undefined) return;
    const t = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/imports/${batchId}`);
        if (r.ok) setBatch(await r.json());
      } catch {
        // backend busy, retry on the next tick
      }
    }, 1000);
    return () => clearInterval(t);
  }, [running, batchId]);

  async function call(path: string, init?: RequestInit): Promise<Batch | null> {
    setError(null);
    setBusy(true);
    try {
      const r = await fetch(`${API}${path}`, init);
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.detail ?? `Request failed (${r.status})`);
      return j as Batch;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function onFile(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    const b = await call("/api/imports", { method: "POST", body: fd });
    if (b) setBatch(b);
  }

  async function commit() {
    if (!batch) return;
    const b = await call(`/api/imports/${batch.id}/commit`, { method: "POST" });
    if (b) setBatch(b);
  }

  async function reset() {
    if (batch && batch.status === "previewed") {
      await fetch(`${API}/api/imports/${batch.id}`, { method: "DELETE" });
    }
    setBatch(null);
    setError(null);
  }

  const p = batch?.preview;
  const nothingNew = (p?.stats.changes_total ?? 0) === 0;
  const newContacts = p?.stats.contacts_new ?? 0;
  const label = nothingNew
    ? "Nothing new to import"
    : newContacts > 0
      ? `Import ${newContacts.toLocaleString()} new contacts`
      : "Import new messages and updates";
  return (
    <div className="mx-auto max-w-5xl">
      <h1 className="text-xl font-semibold tracking-tight">Import</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Upload your LinkedIn data export (ZIP). Everything stays on this machine.
      </p>

      {error && (
        <div className="mt-6 flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm">
          <TriangleAlert className="size-4 shrink-0" />
          {error}
        </div>
      )}

      <input
        ref={input}
        type="file"
        accept=".zip"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />

      {!batch && (
        <button
          onClick={() => input.current?.click()}
          disabled={busy}
          className="mt-8 flex w-full flex-col items-center gap-2 rounded-xl border border-dashed p-12 text-sm text-muted-foreground transition-colors hover:bg-accent/40"
        >
          {busy ? <Loader2 className="size-6 animate-spin" /> : <Upload className="size-6" />}
          {busy ? "Reading export…" : "Choose your LinkedIn export .zip"}
        </button>
      )}

      {batch && batch.status === "previewed" && p && (
        <div className="mt-8 space-y-6">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {TILES.map(([key, label]) => (
              <div key={key} className="rounded-xl border p-4">
                <div className="text-xl font-semibold">{(p.stats[key] ?? 0).toLocaleString()}</div>
                <div className="mt-1 text-xs text-muted-foreground">{label}</div>
              </div>
            ))}
          </div>
          {p.warnings.map((w) => (
            <div key={w} className="flex items-center gap-2 text-sm text-amber-500">
              <TriangleAlert className="size-4" />
              {w}
            </div>
          ))}
          {p.sample_contacts.length > 0 && (
            <div className="overflow-hidden rounded-xl border">
              <table className="w-full text-sm">
                <thead className="bg-accent/40 text-left text-xs text-muted-foreground">
                  <tr>
                    <th className="px-4 py-2 font-medium">Sample of new contacts</th>
                    <th className="px-4 py-2 font-medium">Company</th>
                    <th className="px-4 py-2 font-medium">Position</th>
                  </tr>
                </thead>
                <tbody>
                  {p.sample_contacts.map((c, i) => (
                    <tr key={i} className="border-t">
                      <td className="px-4 py-2">{c.name}</td>
                      <td className="px-4 py-2 text-muted-foreground">{c.company ?? "—"}</td>
                      <td className="px-4 py-2 text-muted-foreground">{c.position ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="flex gap-3">
            <button
              onClick={commit}
              disabled={busy || nothingNew}
              className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground"
            >
              {label}
            </button>
            <button onClick={reset} className="rounded-md border px-4 py-2 text-sm hover:bg-accent">
              Cancel
            </button>
          </div>
        </div>
      )}

      {batch && batch.status === "running" && (
        <div className="mt-8 rounded-xl border p-6">
          <div className="flex items-center gap-2 text-sm">
            <Loader2 className="size-4 animate-spin" />
            Importing: {batch.stage}
          </div>
          <div className="mt-4 h-2 rounded-full bg-muted">
            <div className="h-2 rounded-full bg-primary transition-all" style={{ width: `${batch.progress}%` }} />
          </div>
        </div>
      )}

      {batch && batch.status === "committed" && (
        <div className="mt-8 rounded-xl border p-6">
          <div className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="size-5 text-emerald-500" />
            Import complete
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            {batch.preview?.result?.contacts_new ?? 0} contacts added, {batch.preview?.result?.contacts_updated ?? 0} updated,{" "}
            {batch.preview?.result?.messages_added ?? 0} messages and {batch.preview?.result?.invites_added ?? 0} invitations linked.
          </p>
          <div className="mt-4 flex gap-3">
            <Link href="/contacts" className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
              View contacts
            </Link>
            <button onClick={reset} className="rounded-md border px-4 py-2 text-sm hover:bg-accent">
              Import another
            </button>
          </div>
        </div>
      )}

      {batch && batch.status === "failed" && (
        <div className="mt-8 rounded-xl border border-red-500/40 p-6 text-sm">
          Import failed: {batch.error}
          <div className="mt-4">
            <button onClick={reset} className="rounded-md border px-4 py-2 hover:bg-accent">
              Start over
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
