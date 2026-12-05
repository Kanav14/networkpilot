"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { X } from "lucide-react";
import { Avatar } from "./avatar";
import { DraftsCard } from "./drafts-card";
import { request } from "@/lib/format";

type Detail = {
  id: number; full_name: string; position: string | null; company: string | null; category: string | null;
  linkedin_url: string | null; email: string | null; relevance_score: number | null; score_reason: string | null;
  drafts: { id: number; approach: string; body: string; created_at: string | null }[];
};

export function ContactDrawer({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const [c, setC] = useState<Detail | null>(null);
  const load = useCallback(() => request<Detail>(`/api/contacts/${id}`).then(setC).catch(() => undefined), [id]);
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-[65] flex justify-end bg-foreground/20" onMouseDown={onClose}>
      <aside className="flex h-full w-full max-w-lg flex-col border-l bg-background shadow-md" onMouseDown={(e) => e.stopPropagation()} aria-label="Message review">
        <div className="flex items-start gap-3 border-b bg-card px-5 py-4">
          {c && <Avatar name={c.full_name} size={36} />}
          <div className="min-w-0 flex-1">
            <div className="truncate text-[15px] font-semibold">{c?.full_name ?? "Loading…"}</div>
            {c && <div className="truncate text-xs text-muted-foreground">{[c.position, c.company].filter(Boolean).join(" · ")}</div>}
            {c?.score_reason && <p className="mt-2 text-xs">{c.score_reason}</p>}
          </div>
          <button onClick={onClose} aria-label="Close" className="rounded-md p-1 hover:bg-muted"><X className="size-4" /></button>
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {c && (
            <DraftsCard contactId={c.id} category={c.category} drafts={c.drafts} linkedinUrl={c.linkedin_url} email={c.email}
                        onChanged={async () => { await load(); onChanged(); }} />
          )}
        </div>
        {c && <div className="border-t bg-card px-5 py-3 text-xs"><Link href={`/contacts/${c.id}`} className="text-primary hover:underline">Open full profile</Link></div>}
      </aside>
    </div>
  );
}
