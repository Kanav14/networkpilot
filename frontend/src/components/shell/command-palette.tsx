"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import { ArrowRight, Search } from "lucide-react";
import { Avatar } from "@/components/avatar";
import { JSON_HEADERS, request } from "@/lib/format";
import { cn } from "@/lib/utils";
import { NAV } from "./nav";
import { useToast } from "./toast";

type Cmd = { id: string; label: string; sub?: string; person?: string; run: () => void };
type Hit = { id: number; full_name: string; company: string | null; position: string | null };

export function CommandPalette({ open, onOpenChange, onNewContact }: { open: boolean; onOpenChange: (v: boolean) => void; onNewContact: () => void }) {
  const router = useRouter();
  const { resolvedTheme, setTheme } = useTheme();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [idx, setIdx] = useState(0);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!open || q.trim().length < 2) return;
    const t = setTimeout(() => {
      request<{ items: Hit[] }>(`/api/contacts?q=${encodeURIComponent(q.trim())}&page_size=6&sort=score&dir=desc`)
        .then((r) => setHits(r.items))
        .catch(() => setHits([]));
    }, 200);
    return () => clearTimeout(t);
  }, [q, open]);

  const close = () => {
    setQ("");
    setIdx(0);
    onOpenChange(false);
  };
  const post = (path: string, ok: string) => request(path, { method: "POST", headers: JSON_HEADERS }).then(() => toast(ok)).catch(() => toast("That did not work", "error"));

  const statics: Cmd[] = [
    ...NAV.flatMap((g) => g.items).map((i) => ({ id: i.href, label: `Go to ${i.label}`, run: () => router.push(i.href) })),
    { id: "new", label: "New contact", run: onNewContact },
    { id: "score", label: "Score contacts", run: () => void post("/api/scoring/run", "Contacts scored") },
    { id: "backup", label: "Back up now", run: () => void post("/api/backups", "Backup created") },
    { id: "setup", label: "Resume and profile setup", run: () => router.push("/setup") },
    { id: "theme", label: "Toggle light and dark theme", run: () => setTheme(resolvedTheme === "dark" ? "light" : "dark") },
  ].filter((c) => c.label.toLowerCase().includes(q.trim().toLowerCase()));

  const people: Cmd[] = q.trim().length >= 2
    ? hits.map((h) => ({ id: `c${h.id}`, label: h.full_name, person: h.full_name, sub: [h.position, h.company].filter(Boolean).join(" · "), run: () => router.push(`/contacts/${h.id}`) }))
    : [];
  const items = [...people, ...statics];

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") { e.preventDefault(); setIdx((i) => Math.min(i + 1, items.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setIdx((i) => Math.max(i - 1, 0)); }
    else if (e.key === "Enter" && items[idx]) { items[idx].run(); close(); }
    else if (e.key === "Escape") close();
  }

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[70] flex items-start justify-center bg-foreground/30 px-4 pt-[15vh]" onMouseDown={close}>
      <div className="w-full max-w-xl overflow-hidden rounded-xl border bg-popover shadow-md" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label="Command palette">
        <div className="flex items-center gap-2 border-b px-3">
          <Search className="size-4 text-muted-foreground" />
          <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setIdx(0); }} onKeyDown={onKey} placeholder="Search people, jump to a page, or run a command…" className="h-11 flex-1 bg-transparent text-[13px] outline-none placeholder:text-muted-foreground" />
        </div>
        <ul className="max-h-80 overflow-y-auto p-1">
          {items.map((c, i) => (
            <li key={c.id}>
              <button onMouseEnter={() => setIdx(i)} onClick={() => { c.run(); close(); }} className={cn("flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-[13px]", i === idx && "bg-accent")}>
                {c.person ? <Avatar name={c.person} size={22} /> : <ArrowRight className="size-4 text-muted-foreground" />}
                <span className="font-medium">{c.label}</span>
                {c.sub && <span className="truncate text-xs text-muted-foreground">{c.sub}</span>}
              </button>
            </li>
          ))}
          {items.length === 0 && <li className="px-3 py-6 text-center text-[13px] text-muted-foreground">No matches.</li>}
        </ul>
      </div>
    </div>
  );
}
