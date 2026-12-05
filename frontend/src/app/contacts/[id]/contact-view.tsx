"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, ExternalLink, Loader2, Plus, Trash2 } from "lucide-react";
import { API, STATUSES, STATUS_STYLE, fmtDate, fmtDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Avatar } from "@/components/avatar";
import { ResearchCard, type Analysis } from "@/components/research-card";
import { ScoreCard } from "@/components/score-card";
import { DraftsCard } from "@/components/drafts-card";
import { ReplyCard } from "@/components/reply-card";
import { FollowupCard } from "@/components/followup-card";

type Msg = { id: number; direction: string; sent_at: string | null; content: string | null };
type Act = { id: number; type: string; detail: string | null; occurred_at: string | null; manual: boolean };
type Draft = { id: number; approach: string; body: string; created_at: string | null };
type Detail = {
  id: number; full_name: string; linkedin_url: string | null; email: string | null; company: string | null;
  position: string | null; location: string | null; connected_on: string | null; relevance_score: number | null;
  category: string | null; status: string; priority: string | null; score_reason: string | null;
  recommended_approach: string | null; next_action: string | null; next_follow_up: string | null;
  notes: string | null; tags: string[]; research_text: string | null; analysis: Analysis | null; score_parts: { label: string; points: number; max: number; why: string }[]; priority_effective: string | null; relationship_strength: string | null; researched_at: string | null; message_total: number; messages: Msg[]; activities: Act[]; drafts: Draft[];
};

const ACTIVITY_TYPES = ["Note", "Message sent", "Reply received", "Call", "Meeting", "Referral discussed", "Other"];
const JSON_HEADERS = { "Content-Type": "application/json" };
const INPUT = "h-9 rounded-md border bg-transparent px-3 text-sm outline-none placeholder:text-muted-foreground focus:ring-2 focus:ring-ring/50";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API}${path}`, init);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((j as { detail?: string }).detail ?? `Request failed (${r.status})`);
  return j as T;
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border p-5">
      <h2 className="mb-3 font-medium">{title}</h2>
      {children}
    </section>
  );
}

export function ContactView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [c, setC] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [nextAction, setNextAction] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [notes, setNotes] = useState("");
  const [actType, setActType] = useState("Note");
  const [actText, setActText] = useState("");

  function apply(j: Detail) {
    setC(j);
    setNextAction(j.next_action ?? "");
    setFollowUp(j.next_follow_up ?? "");
    setNotes(j.notes ?? "");
  }

  useEffect(() => {
    let alive = true;
    request<Detail>(`/api/contacts/${id}`)
      .then((j) => {
        if (!alive) return;
        setC(j);
        setNextAction(j.next_action ?? "");
        setFollowUp(j.next_follow_up ?? "");
        setNotes(j.notes ?? "");
      })
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [id]);

  async function run(fn: () => Promise<void>) {
    setSaving(true);
    setError(null);
    try {
      await fn();
      setSaved(true);
      setTimeout(() => setSaved(false), 1500);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setSaving(false);
    }
  }

  const patch = (body: Record<string, unknown>, planner = false) =>
    run(async () => {
      const j = await request<Detail>(`/api/contacts/${id}`, { method: "PATCH", headers: JSON_HEADERS, body: JSON.stringify(body) });
      if (planner) apply(j);
      else setC(j);
    });

  const addActivity = () =>
    run(async () => {
      const j = await request<Detail>(`/api/contacts/${id}/activities`, {
        method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ type: actType, detail: actText.trim() || null }),
      });
      setC(j);
      setActText("");
    });

  const removeActivity = (aid: number) =>
    run(async () => {
      await request(`/api/contacts/${id}/activities/${aid}`, { method: "DELETE" });
      setC(await request<Detail>(`/api/contacts/${id}`));
    });

  async function deleteContact() {
    if (!window.confirm("Delete this contact and all of their messages, drafts and history? This cannot be undone.")) return;
    try {
      await request(`/api/contacts/${id}`, { method: "DELETE" });
      router.push("/contacts");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  }

  if (!c) {
    return (
      <div className="mx-auto max-w-6xl">
        <Link href="/contacts" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" /> Contacts
        </Link>
        <div className="mt-8 text-sm text-muted-foreground">
          {error ?? <span className="flex items-center gap-2"><Loader2 className="size-4 animate-spin" /> Loading…</span>}
        </div>
      </div>
    );
  }

  const dirty = nextAction !== (c.next_action ?? "") || followUp !== (c.next_follow_up ?? "") || notes !== (c.notes ?? "");
  const details: [string, string | null][] = [
    ["Company", c.company], ["Position", c.position], ["Location", c.location], ["Email", c.email],
    ["Connected", c.connected_on ? fmtDate(c.connected_on) : null], ["Category", c.category],
  ];

  return (
    <div className="mx-auto max-w-6xl">
      <Link href="/contacts" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" /> Contacts
      </Link>

      <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <Avatar name={c.full_name} size={44} />
            <h1 className="text-xl font-semibold tracking-tight">{c.full_name}</h1>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {[c.position, c.company].filter(Boolean).join(" · ") || "No position or company on file"}
          </p>
          {c.tags.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1">
              {c.tags.map((t) => <span key={t} className="rounded bg-accent px-1.5 py-0.5 text-xs text-muted-foreground">{t}</span>)}
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {saving && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
          {saved && <span className="text-xs text-emerald-500">Saved</span>}
          <select className={cn(INPUT, STATUS_STYLE[c.status])} value={c.status} onChange={(e) => patch({ status: e.target.value })} aria-label="Status">
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select className={INPUT} value={c.priority ?? ""} onChange={(e) => patch({ priority: e.target.value || null })} aria-label="Priority">
            <option value="">No priority</option>
            {["High", "Medium", "Low"].map((p) => <option key={p} value={p}>{p} priority</option>)}
          </select>
          {c.linkedin_url && (
            <a href={c.linkedin_url} target="_blank" rel="noopener noreferrer" className="flex h-9 items-center gap-2 rounded-md border px-3 text-sm hover:bg-accent">
              <ExternalLink className="size-4" /> Open LinkedIn
            </a>
          )}
        </div>
      </div>

      {error && <div className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm">{error}</div>}

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <ScoreCard
            contactId={c.id}
            score={c.relevance_score}
            reason={c.score_reason}
            parts={c.score_parts}
            category={c.category}
            approach={c.recommended_approach}
            strength={c.relationship_strength}
            priority={c.priority_effective}
            hasResearch={!!c.research_text}
            onChanged={async () => setC(await request<Detail>(`/api/contacts/${id}`))}
          />

          <ResearchCard
            contactId={c.id}
            researchText={c.research_text}
            analysis={c.analysis}
            researchedAt={c.researched_at}
            onChanged={async () => setC(await request<Detail>(`/api/contacts/${id}`))}
          />

          <Card title={`Conversation history${c.message_total ? ` · ${c.message_total}` : ""}`}>
            {c.messages.length === 0 ? (
              <div className="text-sm text-muted-foreground">No LinkedIn messages with this person in your export.</div>
            ) : (
              <>
                {c.message_total > c.messages.length && (
                  <div className="mb-2 text-xs text-muted-foreground">Showing the latest {c.messages.length} of {c.message_total}.</div>
                )}
                <div className="max-h-[480px] space-y-2 overflow-y-auto pr-1">
                  {c.messages.map((m) => (
                    <div key={m.id} className={cn("max-w-[80%] rounded-2xl px-3 py-2 text-sm", m.direction === "out" ? "ml-auto bg-primary/15" : "bg-accent")}>
                      <div className="whitespace-pre-wrap break-words">{m.content}</div>
                      <div className="mt-1 text-[10px] text-muted-foreground">{m.direction === "out" ? "You" : c.full_name} · {fmtDateTime(m.sent_at)}</div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </Card>

          <div id="reply">
            <ReplyCard contactId={c.id} onChanged={async () => setC(await request<Detail>(`/api/contacts/${id}`))} />
          </div>

          <DraftsCard
            contactId={c.id}
            category={c.category}
            drafts={c.drafts}
            linkedinUrl={c.linkedin_url}
            email={c.email}
            onChanged={async () => setC(await request<Detail>(`/api/contacts/${id}`))}
          />
        </div>

        <div className="space-y-4">
          <FollowupCard
            contactId={c.id}
            status={c.status}
            nextFollowUp={c.next_follow_up}
            onChanged={async () => {
              const j = await request<Detail>(`/api/contacts/${id}`);
              setC(j);
              setFollowUp(j.next_follow_up ?? "");
            }}
          />

          <Card title="Next steps">
            <div className="space-y-3">
              <label className="block text-xs text-muted-foreground">
                Next action
                <input className={cn(INPUT, "mt-1 w-full")} value={nextAction} onChange={(e) => setNextAction(e.target.value)} placeholder="e.g. Send intro message" />
              </label>
              <label className="block text-xs text-muted-foreground">
                Follow-up date
                <input type="date" className={cn(INPUT, "mt-1 w-full")} value={followUp} onChange={(e) => setFollowUp(e.target.value)} />
              </label>
              <label className="block text-xs text-muted-foreground">
                Personal notes
                <textarea className="mt-1 min-h-28 w-full rounded-md border bg-transparent p-3 text-sm outline-none focus:ring-2 focus:ring-ring/50" value={notes} onChange={(e) => setNotes(e.target.value)} />
              </label>
              <button
                disabled={!dirty || saving}
                onClick={() => patch({ next_action: nextAction, next_follow_up: followUp || null, notes }, true)}
                className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-40"
              >
                Save changes
              </button>
            </div>
          </Card>

          <Card title="Details">
            <dl className="space-y-2 text-sm">
              {details.map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="truncate text-right">{v ?? "—"}</dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card title="Activity">
            <div className="mb-4 space-y-2">
              <div className="flex gap-2">
                <select className={INPUT} value={actType} onChange={(e) => setActType(e.target.value)} aria-label="Activity type">
                  {ACTIVITY_TYPES.map((t) => <option key={t}>{t}</option>)}
                </select>
                <input className={cn(INPUT, "min-w-0 flex-1")} value={actText} onChange={(e) => setActText(e.target.value)} placeholder="Add a detail" onKeyDown={(e) => e.key === "Enter" && addActivity()} />
                <button onClick={addActivity} className="rounded-md border px-2 hover:bg-accent" aria-label="Add activity"><Plus className="size-4" /></button>
              </div>
            </div>
            <ol className="max-h-96 space-y-3 overflow-y-auto border-l pl-4">
              {c.activities.map((a) => (
                <li key={a.id} className="group relative text-sm">
                  <span className="absolute -left-[21px] top-1.5 size-2 rounded-full bg-primary" />
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-medium">{a.type}</div>
                      {a.detail && <div className="text-muted-foreground">{a.detail}</div>}
                      <div className="text-xs text-muted-foreground">{fmtDateTime(a.occurred_at)}</div>
                    </div>
                    {a.manual && (
                      <button onClick={() => removeActivity(a.id)} className="opacity-0 transition-opacity group-hover:opacity-100" aria-label="Delete activity">
                        <Trash2 className="size-3.5 text-muted-foreground hover:text-red-400" />
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>

      <div className="mt-8 border-t pt-4">
        <button onClick={deleteContact} className="text-sm text-red-400 hover:underline">Delete this contact</button>
      </div>
    </div>
  );
}
