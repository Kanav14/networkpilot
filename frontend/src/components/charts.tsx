export function Spark({ values, className = "text-primary", fill = false }: { values: (number | null)[]; className?: string; fill?: boolean }) {
  const nums = values.map((v) => v ?? 0);
  const max = Math.max(1e-9, ...nums);
  const step = values.length > 1 ? 200 / (values.length - 1) : 200;
  const pts = nums.map((v, i) => `${(i * step).toFixed(1)},${(46 - (v / max) * 42).toFixed(1)}`);
  return (
    <svg viewBox="0 0 200 48" preserveAspectRatio="none" className={`h-12 w-full ${className}`} aria-hidden>
      {fill && <polygon points={`0,48 ${pts.join(" ")} 200,48`} fill="currentColor" opacity="0.12" />}
      <polyline points={pts.join(" ")} fill="none" stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export function ChartCard({ title, value, hint, children }: { title: string; value: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border p-4">
      <div className="flex items-baseline justify-between">
        <div className="text-sm text-muted-foreground">{title}</div>
        <div className="text-lg font-semibold tabular-nums">{value}</div>
      </div>
      <div className="mt-2">{children}</div>
      {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
    </div>
  );
}

export function BarList({ rows }: { rows: { name: string; count: number; note?: string }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <ul className="space-y-1.5">
      {rows.map((r) => (
        <li key={r.name} className="flex items-center gap-3 text-xs">
          <span className="w-40 shrink-0 truncate text-muted-foreground" title={r.name}>{r.name}</span>
          <div className="h-1.5 flex-1 rounded-full bg-muted"><div className="h-1.5 rounded-full bg-primary" style={{ width: `${(r.count / max) * 100}%` }} /></div>
          <span className="w-12 text-right tabular-nums">{r.note ?? r.count.toLocaleString()}</span>
        </li>
      ))}
      {rows.length === 0 && <li className="text-xs text-muted-foreground">No data yet.</li>}
    </ul>
  );
}

export function Columns({ items, height = 110 }: { items: { label: string; value: number }[]; height?: number }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <div>
      <div className="flex items-end gap-[3px]" style={{ height }}>
        {items.map((i) => (
          <div key={i.label} className="flex flex-1 items-end" title={`${i.label}: ${i.value.toLocaleString()}`} style={{ height: "100%" }}>
            <div className="w-full rounded-t-sm bg-primary/80" style={{ height: `${(i.value / max) * 100}%`, minHeight: i.value ? 2 : 0 }} />
          </div>
        ))}
      </div>
      {items.length > 0 && (
        <div className="mt-1 flex justify-between text-[10px] text-muted-foreground"><span>{items[0].label}</span><span>{items[items.length - 1].label}</span></div>
      )}
    </div>
  );
}

export function Heat({ rows, cols, cell }: { rows: string[]; cols: string[]; cell: (r: number, c: number) => { rate: number | null; sent: number; title: string } }) {
  return (
    <div className="grid gap-1 text-[11px]" style={{ gridTemplateColumns: `3rem repeat(${cols.length}, minmax(0, 1fr))` }}>
      <div />
      {cols.map((c) => <div key={c} className="text-center text-muted-foreground">{c}</div>)}
      {rows.map((r, i) => (
        <div key={r} className="contents">
          <div className="flex items-center text-muted-foreground">{r}</div>
          {cols.map((c, j) => {
            const x = cell(i, j);
            const strength = x.rate === null ? 0 : Math.min(1, x.rate / 60);
            return (
              <div key={c} title={x.title} className="grid h-8 place-items-center rounded-sm border"
                   style={{ background: x.sent >= 3 ? `color-mix(in oklab, var(--primary) ${Math.round(12 + strength * 70)}%, transparent)` : "transparent", opacity: x.sent >= 3 ? 1 : 0.5 }}>
                <span className="tabular-nums">{x.sent ? (x.rate === null ? "" : `${Math.round(x.rate)}%`) : ""}</span>
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}
