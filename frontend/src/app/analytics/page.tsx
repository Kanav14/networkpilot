"use client";
import { useEffect, useState } from "react";
import { BarList, Columns, Heat } from "@/components/charts";
import { request } from "@/lib/format";

type Row = { name: string; count: number };
type Marg = { label: string; sent: number; replied: number; rate: number | null; low: number | null; high: number | null };
type Analytics = {
  network: { total: number; growth: { month: string; count: number }[]; companies: Row[]; categories: Row[]; scores: { bucket: string; count: number }[]; unscored: number };
  conversations: {
    monthly: { month: string; sent: number; received: number }[];
    grid: { day: string; blocks: { label: string; sent: number; replied: number; rate: number | null }[] }[];
    marginals: { weekday: Marg[]; block: Marg[]; overall: number | null };
    outreach: { first_messages: number; replied: number; reply_rate: number | null; median_reply_hours: number | null };
  };
  opportunities: { hiring: Row[]; coverage: { applied_companies: number; with_contacts: number; with_strong_contacts: number } };
  highlights: string[];
};
type Dash = { funnel: { stage: string; reached: number; rate: number | null }[] };

function Panel({ title, hint, how, children }: { title: string; hint?: string; how?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border bg-card">
      <div className="border-b px-4 py-2.5"><h2 className="text-[13px] font-medium">{title}</h2>{hint && <p className="text-xs text-muted-foreground">{hint}</p>}</div>
      <div className="p-4">
        {children}
        {how && (
          <details className="mt-3 text-xs text-muted-foreground">
            <summary className="cursor-pointer hover:text-foreground">How this is calculated</summary>
            <p className="mt-1.5 leading-relaxed">{how}</p>
          </details>
        )}
      </div>
    </section>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return <div><div className="text-xs text-muted-foreground">{label}</div><div className="text-xl font-semibold tabular-nums">{value}</div></div>;
}

const marg = (rows: Marg[]) => rows.map((m) => ({ name: m.label, count: m.rate ?? 0, note: m.rate === null ? "n=0" : `${Math.round(m.rate)}% (${Math.round(m.low ?? 0)}–${Math.round(m.high ?? 0)}) n=${m.sent}` }));

export default function AnalyticsPage() {
  const [a, setA] = useState<Analytics | null>(null);
  const [d, setD] = useState<Dash | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    request<Analytics>("/api/analytics").then(setA).catch((e: Error) => setError(e.message));
    request<Dash>("/api/dashboard").then(setD).catch(() => undefined);
  }, []);

  const o = a?.conversations.outreach;
  const cov = a?.opportunities.coverage;
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Analytics</h1>
        <p className="mt-0.5 text-[13px] text-muted-foreground">Your network, your conversation history and your opportunities, computed on this machine. Open &quot;How this is calculated&quot; under any chart.</p>
      </div>
      {error && <div className="rounded-md border border-red-600/40 px-3 py-2 text-[13px]">{error}</div>}

      {a && a.highlights.length > 0 && (
        <section className="rounded-lg border bg-accent/50 px-4 py-3">
          <h2 className="text-[13px] font-medium">What stands out</h2>
          <ul className="mt-1.5 list-inside list-disc space-y-0.5 text-[13px]">{a.highlights.map((h) => <li key={h}>{h}</li>)}</ul>
        </section>
      )}

      {a && (
        <>
          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Connections added per month" hint={`${a.network.total.toLocaleString()} connections in total`}
                   how="Counts the Connected On date of each row in Connections.csv, grouped by month. Only people you are still connected to are included, so older months are undercounted.">
              <Columns items={a.network.growth.slice(-48).map((g) => ({ label: g.month, value: g.count }))} />
            </Panel>
            <Panel title="Top companies in your network"
                   how="Counts the Company column of Connections.csv after normalizing names (Inc, LLC and punctuation removed). Companies are self-reported, so variants such as Amazon and Amazon Web Services are not merged.">
              <BarList rows={a.network.companies} />
            </Panel>
            <Panel title="Who is in your network" hint="By category"
                   how="Categories come from rules that read each job title (recruiter, manager, director, cloud practitioner and so on). It is a heuristic, not a verified label. Unscored means you have not clicked Score contacts yet.">
              <BarList rows={a.network.categories} />
            </Panel>
            <Panel title="Score distribution" hint={`${a.network.unscored.toLocaleString()} contacts not scored yet`}
                   how="Each contact gets 0 to 100 from role fit, domain match, employer signal, hiring signal, relationship and shared employer. The weights are my defaults, so treat the score as a way to sort, not as a measurement.">
              <Columns height={96} items={a.network.scores.map((s) => ({ label: s.bucket, value: s.count }))} />
            </Panel>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Your messaging history" hint="Messages per month from your LinkedIn export"
                   how="Counts rows in messages.csv by month. Only conversations with current connections are kept. Messages in the spam folder and attachment-only messages are skipped.">
              <Columns items={a.conversations.monthly.map((m) => ({ label: m.month, value: m.sent + m.received }))} />
              <div className="mt-4 grid grid-cols-3 gap-4">
                <Stat label="Conversations you started" value={(o?.first_messages ?? 0).toLocaleString()} />
                <Stat label="Got a reply within 2 weeks" value={o?.reply_rate == null ? "n/a" : `${o.reply_rate}%`} />
                <Stat label="Median time to reply" value={o?.median_reply_hours == null ? "n/a" : `${o.median_reply_hours} h`} />
              </div>
            </Panel>
            <Panel title="Best time to message" hint="Share of conversations you started that got a reply, by when you sent the first message"
                   how={`For each conversation, the first message is yours if you wrote first. It counts as replied if they wrote back within 14 days. Times are converted from UTC to this Mac's local time. Ranges in brackets are 95% confidence intervals: wide ranges mean too few conversations to conclude anything, and a day or time is only called best when its whole range is above your overall rate (${a.conversations.marginals.overall ?? "n/a"}%). This shows correlation, not cause.`}>
              <Heat rows={a.conversations.grid.map((g) => g.day)} cols={a.conversations.grid[0]?.blocks.map((b) => b.label) ?? []}
                    cell={(r, c) => { const b = a.conversations.grid[r].blocks[c]; return { rate: b.rate, sent: b.sent, title: `${b.sent} sent, ${b.replied} replied` }; }} />
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <div><div className="mb-1.5 text-xs font-medium text-muted-foreground">By weekday</div><BarList rows={marg(a.conversations.marginals.weekday)} /></div>
                <div><div className="mb-1.5 text-xs font-medium text-muted-foreground">By time of day</div><BarList rows={marg(a.conversations.marginals.block)} /></div>
              </div>
            </Panel>
          </div>

          <div className="grid gap-5 lg:grid-cols-3">
            <Panel title="Open roles at your companies" hint="Matching your targets"
                   how="Postings from public job boards found on the Hiring page, kept when the title matches your target keywords and the location looks like the US. Only companies with a supported public board appear.">
              <BarList rows={a.opportunities.hiring} />
            </Panel>
            <Panel title="Referral coverage" hint="Companies you applied to"
                   how="Company names from Job Applications.csv are matched to your connections' companies after the same normalization. A contact is worth messaging when its score is 45 or more or it is a recruiter or leader.">
              <BarList rows={[
                { name: "Applied to", count: cov?.applied_companies ?? 0 },
                { name: "Know someone there", count: cov?.with_contacts ?? 0 },
                { name: "Know someone worth messaging", count: cov?.with_strong_contacts ?? 0 },
              ]} />
            </Panel>
            <Panel title="Outreach funnel" hint="Contacts that reached each stage"
                   how="Built from actions you log in this app: drafts, sends and replies. It is empty until you use the app and does not read your LinkedIn history.">
              <BarList rows={(d?.funnel ?? []).map((f) => ({ name: f.stage, count: f.reached, note: f.rate === null ? String(f.reached) : `${f.reached} · ${f.rate}%` }))} />
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
