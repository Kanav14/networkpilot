"use client";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { JSON_HEADERS, request } from "@/lib/format";

const ACTIONS = [
  { key: "contacts", title: "Delete all contacts and history", path: "/api/data/delete-contacts",
    text: "Removes every contact with its messages, drafts, activity, notes and tags." },
  { key: "imports", title: "Delete uploaded export files", path: "/api/data/delete-imports",
    text: "Removes the stored LinkedIn ZIP files and import history. Contacts stay." },
  { key: "all", title: "Erase everything", path: "/api/data/erase-all",
    text: "Removes all contacts, your career profile, resume, settings and import files. Existing backups are kept until you delete them." },
];

export function DangerZone() {
  const [backupFirst, setBackupFirst] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(a: (typeof ACTIONS)[number]) {
    const typed = window.prompt(`${a.title}\n\n${a.text}\n\nThis cannot be undone. Type DELETE to confirm.`);
    if (typed !== "DELETE") return;
    setBusy(a.key);
    setError(null);
    setMsg(null);
    try {
      await request(a.path, {
        method: "POST", headers: JSON_HEADERS,
        body: JSON.stringify({ confirm: typed, backup_first: backupFirst && a.key !== "imports" }),
      });
      setMsg(`Done: ${a.title.toLowerCase()}.`);
      if (a.key !== "imports") setTimeout(() => window.location.reload(), 1200);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="rounded-xl border border-red-500/30 p-5">
      <h2 className="font-medium">Delete data</h2>
      <p className="mt-1 text-xs text-muted-foreground">Each action asks you to type DELETE. The database file is compacted afterwards so the data is physically removed.</p>
      <label className="mt-4 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={backupFirst} onChange={(e) => setBackupFirst(e.target.checked)} />
        Make a safety backup first (it keeps a copy until you delete it from Backups)
      </label>
      <div className="mt-4 space-y-3">
        {ACTIONS.map((a) => (
          <div key={a.key} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm">
            <div className="max-w-md">
              <div className="font-medium">{a.title}</div>
              <div className="text-xs text-muted-foreground">{a.text}</div>
            </div>
            <button onClick={() => run(a)} disabled={busy !== null} className="flex items-center gap-2 rounded-md border border-red-500/40 px-3 py-1.5 text-red-400 hover:bg-red-500/10 disabled:opacity-50">
              {busy === a.key && <Loader2 className="size-4 animate-spin" />} Delete
            </button>
          </div>
        ))}
      </div>
      {msg && <div className="mt-3 text-sm text-emerald-500">{msg}</div>}
      {error && <div className="mt-3 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}
    </section>
  );
}
