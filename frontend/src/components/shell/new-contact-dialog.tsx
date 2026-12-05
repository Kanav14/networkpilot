"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { JSON_HEADERS, request } from "@/lib/format";
import { useToast } from "./toast";

const INPUT = "h-9 w-full rounded-md border bg-card px-3 text-[13px] outline-none focus:border-primary focus:ring-1 focus:ring-primary";
const EMPTY = { full_name: "", company: "", position: "", linkedin_url: "", email: "" };

export function NewContactDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const router = useRouter();
  const toast = useToast();
  const [f, setF] = useState(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  function validate() {
    const e: Record<string, string> = {};
    if (!f.full_name.trim()) e.full_name = "Name is required";
    if (f.email.trim() && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email.trim())) e.email = "That email does not look valid";
    if (f.linkedin_url.trim() && !/linkedin\.com\/in\//i.test(f.linkedin_url)) e.linkedin_url = "Use a profile address like linkedin.com/in/name";
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  async function save() {
    if (!validate()) return;
    setBusy(true);
    try {
      const c = await request<{ id: number }>("/api/contacts", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(f) });
      toast("Contact added");
      setF(EMPTY);
      onOpenChange(false);
      router.push(`/contacts/${c.id}`);
    } catch (e) {
      setErrors({ form: e instanceof Error ? e.message : "Something went wrong" });
    } finally {
      setBusy(false);
    }
  }

  if (!open) return null;
  const field = (key: keyof typeof EMPTY, label: string, placeholder = "") => (
    <label className="block text-xs text-muted-foreground">
      {label}
      <input className={`${INPUT} mt-1`} value={f[key]} placeholder={placeholder} onChange={(e) => setF({ ...f, [key]: e.target.value })} />
      {errors[key] && <span className="mt-1 block text-red-700 dark:text-red-400">{errors[key]}</span>}
    </label>
  );
  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-foreground/30 px-4" onMouseDown={() => onOpenChange(false)}>
      <div className="w-full max-w-md rounded-xl border bg-popover p-5 shadow-md" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label="New contact">
        <h2 className="text-[15px] font-semibold">New contact</h2>
        <p className="mt-1 text-xs text-muted-foreground">For someone who is not in your LinkedIn export, such as a recruiter who contacted you.</p>
        <div className="mt-4 space-y-3">
          {field("full_name", "Full name")}
          <div className="grid grid-cols-2 gap-3">{field("company", "Company")}{field("position", "Position")}</div>
          {field("linkedin_url", "LinkedIn profile address", "https://www.linkedin.com/in/…")}
          {field("email", "Email (optional)")}
        </div>
        {errors.form && <div className="mt-3 rounded-md border border-red-600/40 px-3 py-2 text-[13px] text-red-700 dark:text-red-400">{errors.form}</div>}
        <div className="mt-5 flex justify-end gap-2">
          <button onClick={() => onOpenChange(false)} className="h-8 rounded-md border px-3 text-[13px] hover:bg-muted">Cancel</button>
          <button onClick={save} disabled={busy} className="flex h-8 items-center gap-2 rounded-md bg-primary px-3 text-[13px] font-medium text-primary-foreground disabled:opacity-60">
            {busy && <Loader2 className="size-3.5 animate-spin" />} Add contact
          </button>
        </div>
      </div>
    </div>
  );
}
