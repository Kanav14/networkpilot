"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { FileText, X } from "lucide-react";
import { request } from "@/lib/format";

export function SetupBanner() {
  const path = usePathname();
  const [needs, setNeeds] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  useEffect(() => {
    request<{ resume: unknown; proof_points: string[] }>("/api/settings/career")
      .then((c) => setNeeds(!c.resume || c.proof_points.length === 0))
      .catch(() => setNeeds(false));
  }, [path]);
  if (!needs || dismissed || path === "/setup") return null;
  return (
    <div className="mb-5 flex items-center gap-3 rounded-lg border border-amber-600/30 bg-amber-500/10 px-4 py-2.5 text-[13px]">
      <FileText className="size-4 shrink-0 text-amber-700 dark:text-amber-400" />
      <span className="flex-1">Add your resume so drafts use your real experience and sound like you.</span>
      <Link href="/setup" className="rounded-md bg-primary px-3 py-1 text-xs font-medium text-primary-foreground">Set up now</Link>
      <button onClick={() => setDismissed(true)} aria-label="Dismiss"><X className="size-4 text-muted-foreground" /></button>
    </div>
  );
}
