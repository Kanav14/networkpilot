"use client";
import { useEffect, useRef, useState } from "react";
import { Download, Loader2, RotateCcw, Trash2, Upload } from "lucide-react";
import { API, JSON_HEADERS, fmtDateTime, request } from "@/lib/format";

type Backup = { name: string; kind: string; size_mb: number; created_at: string };

export function BackupsCard() {
  const [items, setItems] = useState<Backup[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  const file = useRef<HTMLInputElement>(null);

  useEffect(() => {
    request<Backup[]>("/api/backups").then(setItems).catch((e: Error) => setError(e.message));
  }, [rev]);

  async function act(name: string, fn: () => Promise<void>) {
    setBusy(name);
    setError(null);
    setMsg(null);
    try {
      await fn();
      setRev((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  }

  const create = () => act("create", async () => {
    await request("/api/backups", { method: "POST" });
    setMsg("Backup created.");
  });

  const restore = (b: Backup) => {
    const typed = window.prompt(`Replace ALL current data with "${b.name}"? A safety backup is made first.\n\nType RESTORE to continue.`);
    if (typed !== "RESTORE") return;
    return act(`restore-${b.name}`, async () => {
      await request(`/api/backups/${b.name}/restore`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ confirm: typed }) });
      window.location.reload();
    });
  };

  const remove = (b: Backup) => {
    if (!window.confirm(`Delete the backup "${b.name}"?`)) return;
    return act(`del-${b.name}`, async () => {
      await request(`/api/backups/${b.name}`, { method: "DELETE" });
    });
  };

  const upload = (f: File) => {
    const typed = window.prompt("Restoring from a file replaces ALL current data. A safety backup is made first.\n\nType RESTORE to continue.");
    if (typed !== "RESTORE") return;
    return act("upload", async () => {
      const fd = new FormData();
      fd.append("file", f);
      fd.append("confirm", typed);
      await request("/api/backups/restore-upload", { method: "POST", body: fd });
      window.location.reload();
    });
  };

  return (
    <section className="rounded-xl border p-5">
      <h2 className="font-medium">Backups</h2>
      <p className="mt-1 text-xs text-muted-foreground">
        A copy of your database and resume. A weekly backup is made automatically. Backups are not encrypted, so turn on FileVault.
      </p>
      <div className="mt-4 flex flex-wrap gap-2 text-sm">
        <button onClick={create} disabled={busy !== null} className="flex items-center gap-2 rounded-md bg-primary px-3 py-2 font-medium text-primary-foreground disabled:opacity-50">
          {busy === "create" && <Loader2 className="size-4 animate-spin" />} Back up now
        </button>
        <input ref={file} type="file" accept=".zip" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
        <button onClick={() => file.current?.click()} disabled={busy !== null} className="flex items-center gap-2 rounded-md border px-3 py-2 hover:bg-accent disabled:opacity-50">
          <Upload className="size-4" /> Restore from file
        </button>
      </div>
      {msg && <div className="mt-3 text-sm text-emerald-500">{msg}</div>}
      {error && <div className="mt-3 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}
      <ul className="mt-4 divide-y rounded-lg border text-sm">
        {(items ?? []).map((b) => (
          <li key={b.name} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
            <div>
              <div className="font-medium">{b.kind} backup</div>
              <div className="text-xs text-muted-foreground">{fmtDateTime(b.created_at)} · {b.size_mb} MB</div>
            </div>
            <div className="flex items-center gap-1">
              <a href={`${API}/api/backups/${b.name}/download`} className="rounded-md p-2 hover:bg-accent" aria-label="Download backup"><Download className="size-4" /></a>
              <button onClick={() => restore(b)} disabled={busy !== null} className="rounded-md p-2 hover:bg-accent disabled:opacity-40" aria-label="Restore backup"><RotateCcw className="size-4" /></button>
              <button onClick={() => remove(b)} disabled={busy !== null} className="rounded-md p-2 hover:bg-accent disabled:opacity-40" aria-label="Delete backup"><Trash2 className="size-4" /></button>
            </div>
          </li>
        ))}
        {items && items.length === 0 && <li className="px-3 py-4 text-center text-muted-foreground">No backups yet.</li>}
      </ul>
    </section>
  );
}
