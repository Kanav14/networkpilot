"use client";
import { useEffect, useState } from "react";

type Health = { status: string; contacts: number; ollama: boolean; model: string };
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function Tile({ label, value, ok }: { label: string; value: string; ok: boolean | null }) {
  const dot = ok === null ? "bg-muted-foreground" : ok ? "bg-emerald-500" : "bg-red-500";
  return (
    <div className="rounded-xl border p-4">
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <span className={`size-2 rounded-full ${dot}`} />
        {label}
      </div>
      <div className="mt-2 text-lg font-medium">{value}</div>
    </div>
  );
}

export function ApiStatus() {
  const [h, setH] = useState<Health | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    fetch(`${API}/api/health`)
      .then((r) => r.json())
      .then(setH)
      .catch(() => setFailed(true));
  }, []);

  return (
    <div className="mt-8 grid gap-4 sm:grid-cols-3">
      <Tile label="Backend" value={failed ? "Offline" : h ? "Online" : "Checking…"} ok={failed ? false : h ? true : null} />
      <Tile label="Database" value={h ? `${h.contacts} contacts` : "—"} ok={h ? true : failed ? false : null} />
      <Tile label="Local AI" value={h ? (h.ollama ? h.model : "Ollama not running") : "—"} ok={h ? h.ollama : failed ? false : null} />
    </div>
  );
}
