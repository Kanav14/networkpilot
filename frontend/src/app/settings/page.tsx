"use client";
import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Loader2, TriangleAlert, Upload } from "lucide-react";
import { JSON_HEADERS, fmtDateTime, request } from "@/lib/format";
import { cn } from "@/lib/utils";
import { BackupsCard } from "@/components/backups-card";
import { DangerZone } from "@/components/danger-zone";

type Resume = { filename: string; chars: number; uploaded_at: string | null };
type Career = {
  headline: string; summary: string; experience: string; market: string;
  target_roles: string[]; key_skills: string[]; focus_areas: string[]; proof_points: string[]; resume: Resume | null;
};
type AiStatus = {
  reachable: boolean; version: string | null; base_url: string; model: string; model_installed: boolean;
  installed: { name: string; size_gb: number }[]; suggestions: string[];
};
type TestResult = { ok: boolean; model: string; reply: string; tokens_per_second: number | null; total_seconds: number };
type Form = { headline: string; summary: string; experience: string; market: string; roles: string; skills: string; focus: string; proof: string };

const INPUT = "w-full rounded-md border bg-transparent px-3 py-2 text-sm outline-none placeholder:text-muted-foreground focus:ring-2 focus:ring-ring/50";

const toForm = (c: Career): Form => ({
  headline: c.headline, summary: c.summary, experience: c.experience, market: c.market,
  roles: c.target_roles.join("\n"), skills: c.key_skills.join(", "), focus: c.focus_areas.join("\n"), proof: c.proof_points.join("\n"),
});
const toBody = (f: Form) => ({
  headline: f.headline, summary: f.summary, experience: f.experience, market: f.market,
  target_roles: f.roles.split("\n"), key_skills: f.skills.split(","), focus_areas: f.focus.split("\n"), proof_points: f.proof.split("\n"),
});

function Section({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border p-5">
      <h2 className="font-medium">{title}</h2>
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs text-muted-foreground">
      {label}
      <div className="mt-1 text-sm text-foreground">{children}</div>
    </label>
  );
}

export default function SettingsPage() {
  const [form, setForm] = useState<Form | null>(null);
  const [saved, setSaved] = useState<string>("");
  const [resume, setResume] = useState<Resume | null>(null);
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [test, setTest] = useState<TestResult | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  useEffect(() => {
    request<Career>("/api/settings/career")
      .then((c) => {
        const f = toForm(c);
        setForm(f);
        setSaved(JSON.stringify(f));
        setResume(c.resume);
      })
      .catch((e: Error) => setError(e.message));
    request<AiStatus>("/api/settings/ai").then(setAi).catch((e: Error) => setError(e.message));
  }, []);

  async function act(name: string, fn: () => Promise<void>) {
    setBusy(name);
    setError(null);
    setNote(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  }

  const dirty = form !== null && JSON.stringify(form) !== saved;
  const edit = (patch: Partial<Form>) => setForm((f) => (f ? { ...f, ...patch } : f));

  const saveCareer = () => act("career", async () => {
    if (!form) return;
    const c = await request<Career>("/api/settings/career", { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify(toBody(form)) });
    const f = toForm(c);
    setForm(f);
    setSaved(JSON.stringify(f));
    setNote("Career profile saved.");
  });

  const upload = (f: File) => act("resume", async () => {
    const fd = new FormData();
    fd.append("file", f);
    const c = await request<Career>("/api/settings/resume", { method: "POST", body: fd });
    setResume(c.resume);
    setNote("Resume uploaded. Text was extracted locally.");
  });

  const removeResume = () => act("resume", async () => {
    const c = await request<Career>("/api/settings/resume", { method: "DELETE" });
    setResume(c.resume);
  });

  const chooseModel = (model: string) => act("model", async () => {
    await request("/api/settings/ai", { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify({ model }) });
    setAi(await request<AiStatus>("/api/settings/ai"));
    setTest(null);
    setNote(`Now using ${model}.`);
  });

  const runTest = () => act("test", async () => {
    setTest(await request<TestResult>("/api/settings/ai/test", { method: "POST" }));
  });

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">Your career context drives scoring and outreach. Edit it any time.</p>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm">
          <TriangleAlert className="size-4 shrink-0" /> {error}
        </div>
      )}
      {note && (
        <div className="flex items-center gap-2 rounded-xl border p-4 text-sm">
          <CheckCircle2 className="size-4 text-emerald-500" /> {note}
        </div>
      )}

      <Section title="Career profile" hint="Starter values were filled in once. Everything here is yours to change.">
        {form ? (
          <div className="space-y-4">
            <div className="grid gap-4 md:grid-cols-3">
              <div className="md:col-span-3"><Field label="Headline"><input className={INPUT} value={form.headline} onChange={(e) => edit({ headline: e.target.value })} /></Field></div>
              <Field label="Experience"><input className={INPUT} value={form.experience} onChange={(e) => edit({ experience: e.target.value })} /></Field>
              <Field label="Primary job market"><input className={INPUT} value={form.market} onChange={(e) => edit({ market: e.target.value })} /></Field>
            </div>
            <Field label="Summary (optional)"><textarea className={cn(INPUT, "min-h-20")} value={form.summary} onChange={(e) => edit({ summary: e.target.value })} /></Field>
            <div className="grid gap-4 md:grid-cols-2">
              <Field label="Target roles (one per line)"><textarea className={cn(INPUT, "min-h-44")} value={form.roles} onChange={(e) => edit({ roles: e.target.value })} /></Field>
              <Field label="Focus areas (one per line)"><textarea className={cn(INPUT, "min-h-44")} value={form.focus} onChange={(e) => edit({ focus: e.target.value })} /></Field>
            </div>
            <Field label="Key skills (comma separated)"><textarea className={cn(INPUT, "min-h-20")} value={form.skills} onChange={(e) => edit({ skills: e.target.value })} /></Field>
            <Field label="Proof points: 3 to 5 concrete one-liners drafts may use (one per line). Drafts stay generic without these"><textarea className={cn(INPUT, "min-h-28")} placeholder="e.g. Built a Terraform module library used across 40 AWS accounts" value={form.proof} onChange={(e) => edit({ proof: e.target.value })} /></Field>
            <button onClick={saveCareer} disabled={!dirty || busy === "career"} className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-40">
              Save career profile
            </button>
          </div>
        ) : (
          <Loader2 className="size-4 animate-spin" />
        )}
      </Section>

      <Section title="Resume" hint="PDF, DOCX, TXT or MD up to 5 MB. A short excerpt is given to the local model as context.">
        <input ref={file} type="file" accept=".pdf,.docx,.txt,.md" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
        <div className="flex flex-wrap items-center gap-3">
          <button onClick={() => file.current?.click()} disabled={busy === "resume"} className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm hover:bg-accent">
            {busy === "resume" ? <Loader2 className="size-4 animate-spin" /> : <Upload className="size-4" />}
            {resume ? "Replace resume" : "Upload resume"}
          </button>
          {resume && (
            <>
              <span className="text-sm">{resume.filename} <span className="text-muted-foreground">· {resume.chars.toLocaleString()} characters{resume.uploaded_at ? ` · ${fmtDateTime(resume.uploaded_at)}` : ""}</span></span>
              <button onClick={removeResume} className="text-sm text-muted-foreground hover:text-foreground">Remove</button>
            </>
          )}
        </div>
      </Section>

      <Section title="Local AI" hint="Runs on this Mac through Ollama. No data leaves the machine.">
        {ai ? (
          <div className="space-y-4 text-sm">
            <div className="flex items-center gap-2">
              <span className={cn("size-2 rounded-full", ai.reachable ? "bg-emerald-500" : "bg-red-500")} />
              {ai.reachable ? `Ollama ${ai.version ?? ""} is running` : "Ollama is not running. Start it with: brew services start ollama"}
            </div>
            {ai.reachable && (
              <>
                <div>
                  <div className="mb-2 text-xs text-muted-foreground">Active model</div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select className={cn(INPUT, "w-auto")} value={ai.model} onChange={(e) => chooseModel(e.target.value)} disabled={busy === "model"}>
                      {!ai.model_installed && <option value={ai.model}>{ai.model} (not installed)</option>}
                      {ai.installed.map((m) => <option key={m.name} value={m.name}>{m.name} ({m.size_gb} GB)</option>)}
                    </select>
                    <button onClick={runTest} disabled={busy === "test" || !ai.model_installed} className="flex items-center gap-2 rounded-md border px-3 py-2 hover:bg-accent disabled:opacity-40">
                      {busy === "test" && <Loader2 className="size-4 animate-spin" />} Test speed
                    </button>
                  </div>
                  {!ai.model_installed && <p className="mt-2 text-amber-500">Install it in Terminal: ollama pull {ai.model}</p>}
                </div>
                {test && (
                  <div className="rounded-md bg-accent p-3">
                    {test.model} answered “{test.reply}” in {test.total_seconds}s{test.tokens_per_second ? ` at ${test.tokens_per_second} tokens/sec` : ""}.
                  </div>
                )}
                <p className="text-xs text-muted-foreground">
                  To try a bigger model, run <code>ollama pull {ai.suggestions[1]}</code> in Terminal, refresh this page, and pick it. On 8 GB of RAM, keep other heavy apps closed while it runs.
                </p>
              </>
            )}
          </div>
        ) : (
          <Loader2 className="size-4 animate-spin" />
        )}
      </Section>

      <BackupsCard />

      <DangerZone />
    </div>
  );
}
