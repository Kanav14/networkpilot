"use client";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

export function Popover({ trigger, children, align = "right", up = false, width = "w-64" }: {
  trigger: React.ReactNode; children: React.ReactNode; align?: "left" | "right"; up?: boolean; width?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <div onClick={() => setOpen((v) => !v)}>{trigger}</div>
      {open && (
        <div
          onClick={() => setOpen(false)}
          className={cn("absolute z-50 rounded-lg border bg-popover p-1 shadow-md", width, align === "right" ? "right-0" : "left-0", up ? "bottom-full mb-2" : "top-full mt-2")}
        >
          {children}
        </div>
      )}
    </div>
  );
}

export const MENU_ITEM = "flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] hover:bg-muted";
