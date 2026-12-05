"use client";
import { useEffect, useState } from "react";
import { request } from "@/lib/format";

export function DemoBanner() {
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    request<{ demo?: boolean }>("/api/health").then((h) => setDemo(!!h.demo)).catch(() => undefined);
  }, []);
  if (!demo) return null;
  return (
    <div className="mb-5 rounded-lg border bg-accent px-4 py-2 text-[13px] text-accent-foreground">
      Demo workspace. Every person, company and message here is synthetic. Imports, backups and bulk deletion are disabled.
    </div>
  );
}
