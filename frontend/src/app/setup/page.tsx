"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Plus, Upload } from "lucide-react";
import { useToast } from "@/components/shell/toast";
import { JSON_HEADERS, request } from "@/lib/format";

type Career = {
  headline: string; summary: string; experience: string; market: string; target_roles: string[]; key_skills: string[];
  focus_areas: string[]; proof_points: string[]; first_name: string; voice_samples: string; ask_phrase: string;
  resume: { filename: string; chars: number } | null;
};
type Suggest = { headline: string; experience: string; skills: string[]; proof_points: string[] };
type Insights = {
  has_resume: boolean; years: number | null; ask_default: string; bullets: string[];
  timeline: { company: string; title: string | null; start: string | null; end: string }[];
  education: { school: string; degree: string | null }[];
  skill_map: { category: string; total: number; skills: { name: string; mentions: number }[] }[];
  suggested_roles: { role: string; why: string }[];
};

const INPUT = "w-full rounded-md border bg-card px-3 py-2 text-[13px] outline-none focus:border-primary focus:ring-1 focus:ring-primary";
const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
const merge = (a: string[], b: string[]) => [...a, ...b.filter((x) => !a.some((y) => y.toLowerCase() === x.toLowerCase()))];

function Card({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border bg-card p-5">
      <h2 className="text-[13px] font-medium">{title}</h2>
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

export default function SetupPage() {
  const router = useRouter();
  const toast = useToast();
  const file = useRef<HTMLInputElement>(null);
  const [career, setCareer] = useState<Career | null>(null);
  const [ins, setIns] = useState<Insights | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [first, setFirst] = useState("");
  const [headline, setHeadline] = useState("");
  const [experience, setExperience] = useState("");
  const [ask, setAsk] = useState("");
  const [skills, setSkills] = useState("");
  const [proofs, setProofs] = useState("");
  const [voice, setVoice] = useState("");

  const loadInsights = () => request<Insights>("/api/profile/insights").then(setIns).catch(() => undefined);
  useEffect(() => {
    request<Career>("/api/settings/career")
      .then((c) => {
        setCareer(c);
        setFirst(c.first_name);
        setHeadline(c.headline);
        setExperience(c.experience);
        setAsk(c.ask_phrase);
        setSkills(c.key_skills.join(", "));
        setProofs(c.proof_points.join("\n"));
        setVoice(c.voice_samples);
      })
      .catch((e: Error) => toast(e.message, "error"));
    void loadInsights();
  }, [toast]);

  async function run<T>(name: string, fn: () => Promise<T>): Promise<T | null> {
    setBusy(name);
    try {
      return await fn();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Something went wrong", "error");
      return null;
    } finally {
      setBusy(null);
    }
  }

  const upload = (f: File) => run("upload", async () => {
    const fd = new FormData();
    fd.append("file", f);
    const c = await request<Career>("/api/settings/resume", { method: "POST", body: fd });
    setCareer((prev) => (prev ? { ...prev, resume: c.resume } : c));
    await loadInsights();
    toast("Resume uploaded. The text was read on this Mac.");
  });

  const analyze = () => run("analyze", async () => {
    const s = await request<Suggest>("/api/settings/resume/extract", { method: "POST" });
    if (s.headline) setHeadline(s.headline);
    if (s.experience) setExperience(s.experience);
    setSkills((cur) => merge(cur.split(",").map((x) => x.trim()).filter(Boolean), s.skills).join(", "));
    setProofs((cur) => merge(lines(cur), s.proof_points).join("\n"));
    toast(`The AI found ${s.proof_points.length} proof points and ${s.skills.length} skills.`);
  });

  const save = () => run("save", async () => {
    if (!career) return;
    await request("/api/settings/career", {
      method: "PUT", headers: JSON_HEADERS,
      body: JSON.stringify({
        ...career, first_name: first, headline, experience, voice_samples: voice, ask_phrase: ask,
        key_skills: skills.split(",").map((x) => x.trim()).filter(Boolean), proof_points: lines(proofs).slice(0, 10),
      }),
    });
    toast("Saved. Drafts now use your proof points.");
    router.push("/");
  });

  const addProof = (b: string) => setProofs((cur) => merge(lines(cur), [b]).join("\n"));

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Set up your profile</h1>
        <p className="mt-0.5 text-[13px] text-muted-foreground">Messages are built from your own words. Upload your resume, pick the proof points worth quoting, and save. Everything stays on this Mac.</p>
      </div>

      <Card title="1. Your resume">
        <input ref={file} type="file" accept=".pdf,.docx,.txt,.md" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); e.target.value = ""; }} />
        <div className="flex flex-wrap items-center gap-3 text-[13px]">
          <button onClick={() => file.current?.click()} disabled={busy !== null} className="flex h-8 items-center gap-2 rounded-md border px-3 hover:bg-muted">
            {busy === "upload" ? <Loader2 className="size-3.5 animate-spin" /> : <Upload className="size-3.5" />} {career?.resume ? "Replace resume" : "Choose file"}
          </button>
          {career?.resume && <span>{career.resume.filename} <span className="text-muted-foreground">· {career.resume.chars.toLocaleString()} characters read</span></span>}
        </div>
      </Card>

      {ins && (
        <Card title="2. What I found in your profile" hint="Read directly from your LinkedIn export and resume, with no AI guesswork.">
          <div className="grid gap-5 md:grid-cols-2">
            <div>
              <div className="text-xs font-medium text-muted-foreground">Career timeline{ins.years ? ` · about ${ins.years} years` : ""}</div>
              <ul className="mt-2 space-y-1.5 text-[13px]">
                {ins.timeline.map((t, i) => (
                  <li key={i}><span className="font-medium">{t.title ?? "Role"}</span> at {t.company}<div className="text-xs text-muted-foreground">{t.start ?? "?"} to {t.end}</div></li>
                ))}
                {ins.timeline.length === 0 && <li className="text-xs text-muted-foreground">No positions found in your LinkedIn export.</li>}
              </ul>
              {ins.education.length > 0 && <div className="mt-3 text-xs text-muted-foreground">{ins.education.map((e) => `${e.degree ?? "Studies"}, ${e.school}`).join(" · ")}</div>}
            </div>
            <div>
              <div className="text-xs font-medium text-muted-foreground">Skill map</div>
              <ul className="mt-2 space-y-2 text-[13px]">
                {ins.skill_map.map((c) => (
                  <li key={c.category}>
                    <div className="text-xs font-medium">{c.category}</div>
                    <div className="mt-1 flex flex-wrap gap-1">{c.skills.map((s) => <span key={s.name} className="rounded bg-accent px-1.5 py-0.5 text-xs text-accent-foreground">{s.name}{s.mentions > 1 ? ` ×${s.mentions}` : ""}</span>)}</div>
                  </li>
                ))}
                {ins.skill_map.length === 0 && <li className="text-xs text-muted-foreground">Upload a resume to see your skill map.</li>}
              </ul>
              {ins.suggested_roles.length > 0 && (
                <div className="mt-4 text-xs"><span className="font-medium text-muted-foreground">Roles your skills fit</span>
                  <ul className="mt-1 space-y-0.5">{ins.suggested_roles.map((r) => <li key={r.role}><span className="font-medium">{r.role}</span> <span className="text-muted-foreground">· {r.why}</span></li>)}</ul>
                </div>
              )}
            </div>
          </div>
          {ins.bullets.length > 0 && (
            <div className="mt-5 border-t pt-4">
              <div className="text-xs font-medium text-muted-foreground">Your strongest resume lines. Add the ones worth quoting in messages.</div>
              <ul className="mt-2 space-y-1.5">
                {ins.bullets.map((b) => (
                  <li key={b} className="flex items-start gap-2 text-[13px]">
                    <button onClick={() => addProof(b)} className="mt-0.5 shrink-0 rounded-md border p-1 hover:bg-muted" aria-label="Add as proof point"><Plus className="size-3" /></button>
                    <span>{b}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="mt-4 flex items-center gap-3 border-t pt-4">
            <button onClick={analyze} disabled={busy !== null || !career?.resume} className="flex h-8 items-center gap-2 rounded-md border px-3 text-[13px] hover:bg-muted disabled:opacity-50">
              {busy === "analyze" && <Loader2 className="size-3.5 animate-spin" />} Ask the local AI for more suggestions
            </button>
            <span className="text-xs text-muted-foreground">Optional. Every line it returns must come from your resume.</span>
          </div>
        </Card>
      )}

      <Card title="3. Review and save" hint="Proof points are the only achievements your messages may mention.">
        <div className="space-y-4 text-xs text-muted-foreground">
          <div className="grid gap-4 sm:grid-cols-3">
            <label className="block">First name<input className={`${INPUT} mt-1`} value={first} onChange={(e) => setFirst(e.target.value)} /></label>
            <label className="block sm:col-span-2">What you are looking for, in a few words (used in messages)<input className={`${INPUT} mt-1`} value={ask} onChange={(e) => setAsk(e.target.value)} placeholder={ins?.ask_default ?? "DevOps, platform and SRE"} /></label>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <label className="block sm:col-span-2">Headline<input className={`${INPUT} mt-1`} value={headline} onChange={(e) => setHeadline(e.target.value)} /></label>
            <label className="block">Experience<input className={`${INPUT} mt-1`} value={experience} onChange={(e) => setExperience(e.target.value)} placeholder="e.g. 7+ years" /></label>
          </div>
          <label className="block">Skills (comma separated)<textarea className={`${INPUT} mt-1 min-h-16`} value={skills} onChange={(e) => setSkills(e.target.value)} /></label>
          <label className="block">Proof points (one per line, up to 10)<textarea className={`${INPUT} mt-1 min-h-36`} value={proofs} onChange={(e) => setProofs(e.target.value)} placeholder="Built a Terraform module library used across 40 AWS accounts" /></label>
          <label className="block">Optional: your own voice. Paste 1 to 3 messages you wrote that sound like you<textarea className={`${INPUT} mt-1 min-h-20`} value={voice} onChange={(e) => setVoice(e.target.value)} /></label>
        </div>
        <button onClick={save} disabled={busy !== null || !career} className="mt-5 flex h-8 items-center gap-2 rounded-md bg-primary px-4 text-[13px] font-medium text-primary-foreground disabled:opacity-50">
          {busy === "save" && <Loader2 className="size-3.5 animate-spin" />} Save profile
        </button>
      </Card>
    </div>
  );
}
