"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Bell, ChevronRight, CircleHelp, Plus, Search } from "lucide-react";
import { Avatar } from "@/components/avatar";
import { ThemeToggle } from "@/components/theme-toggle";
import { JSON_HEADERS, request } from "@/lib/format";
import { cn } from "@/lib/utils";
import { NAV, isActive } from "./nav";
import { MENU_ITEM, Popover } from "./popover";
import { useToast } from "./toast";
import { useProfileName } from "./use-profile";

const LABELS: Record<string, string> = {
  analytics: "Analytics", contacts: "Contacts", referrals: "Companies", hiring: "Hiring", pipeline: "Pipeline", followups: "Follow-ups",
  import: "Import", system: "System", settings: "Settings", setup: "Setup",
};

function crumbs(path: string | null) {
  const segs = (path ?? "/").split("/").filter(Boolean);
  const out = [{ label: "Overview", href: "/" }];
  segs.forEach((s, i) => out.push({ label: LABELS[s] ?? (/^\d+$/.test(s) ? "Profile" : s), href: "/" + segs.slice(0, i + 1).join("/") }));
  return out;
}

function Breadcrumbs({ path }: { path: string | null }) {
  const list = crumbs(path);
  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1 text-[13px] text-muted-foreground">
      {list.map((c, i) => (
        <span key={c.href} className="flex items-center gap-1">
          {i > 0 && <ChevronRight className="size-3.5" />}
          {i === list.length - 1 ? <span className="truncate font-medium text-foreground">{c.label}</span> : <Link href={c.href} className="hover:text-foreground">{c.label}</Link>}
        </span>
      ))}
    </nav>
  );
}

type Note = { kind: string; title: string; subtitle: string; href: string };

function Notifications() {
  const [data, setData] = useState<{ count: number; items: Note[] }>({ count: 0, items: [] });
  useEffect(() => {
    const load = () => request<{ count: number; items: Note[] }>("/api/notifications").then(setData).catch(() => undefined);
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, []);
  return (
    <Popover width="w-80" trigger={
      <button aria-label="Notifications" className="relative rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground">
        <Bell className="size-4" />
        {data.count > 0 && <span className="absolute right-1 top-1 min-w-4 rounded-full bg-primary px-1 text-[10px] leading-4 text-primary-foreground">{data.count > 99 ? "99+" : data.count}</span>}
      </button>
    }>
      <div className="px-2.5 py-1.5 text-xs font-medium text-muted-foreground">Needs your attention</div>
      {data.items.map((n) => (
        <Link key={n.href + n.title} href={n.href} className={cn(MENU_ITEM, "flex-col items-start gap-0")}>
          <span className="font-medium">{n.title}</span>
          <span className="text-xs text-muted-foreground">{n.subtitle}</span>
        </Link>
      ))}
      {data.items.length === 0 && <div className="px-2.5 py-3 text-[13px] text-muted-foreground">Nothing needs you right now.</div>}
    </Popover>
  );
}

function Shortcuts() {
  const rows: [string, string][] = [["⌘ K", "Search and commands"], ["⌘ B", "Collapse the sidebar"], ["Esc", "Close dialogs and menus"]];
  return (
    <Popover width="w-72" trigger={<button aria-label="Help" className="rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground"><CircleHelp className="size-4" /></button>}>
      <div className="px-2.5 py-1.5 text-xs font-medium text-muted-foreground">Keyboard shortcuts</div>
      {rows.map(([k, d]) => (
        <div key={k} className="flex items-center justify-between px-2.5 py-1.5 text-[13px]"><span>{d}</span><kbd className="rounded border bg-muted px-1.5 text-xs">{k}</kbd></div>
      ))}
      <div className="border-t px-2.5 py-2 text-xs text-muted-foreground">Nothing is ever sent automatically. You copy a draft and send it yourself.</div>
    </Popover>
  );
}

function UserMenu() {
  const name = useProfileName();
  const toast = useToast();
  const backup = () => request("/api/backups", { method: "POST" }).then(() => toast("Backup created")).catch(() => toast("Backup failed", "error"));
  return (
    <Popover width="w-52" trigger={<button aria-label="Account" className="rounded-full"><Avatar name={name} size={28} /></button>}>
      <div className="px-2.5 py-1.5 text-[13px] font-medium">{name}</div>
      <Link href="/setup" className={MENU_ITEM}>Resume and profile setup</Link>
      <Link href="/settings" className={MENU_ITEM}>Settings</Link>
      <button onClick={backup} className={MENU_ITEM}>Back up now</button>
    </Popover>
  );
}

type Props = { onSearch: () => void; onNewContact: () => void };

function Bar({ path, onSearch, onNewContact }: Props & { path: string | null }) {
  const router = useRouter();
  const toast = useToast();
  const score = () => request("/api/scoring/run", { method: "POST", headers: JSON_HEADERS }).then(() => toast("Contacts scored")).catch(() => toast("Scoring failed", "error"));
  return (
    <>
      <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b bg-background/95 px-4 backdrop-blur-sm lg:px-6">
        <div className="min-w-0 flex-1"><Breadcrumbs path={path} /></div>
        <button onClick={onSearch} className="hidden h-8 w-64 items-center gap-2 rounded-md border bg-card px-2.5 text-[13px] text-muted-foreground hover:border-input sm:flex">
          <Search className="size-3.5" /> Search or jump to…
          <kbd className="ml-auto rounded border bg-muted px-1.5 text-[10px]">⌘K</kbd>
        </button>
        <button onClick={onSearch} aria-label="Search" className="rounded-md p-2 text-muted-foreground hover:bg-muted sm:hidden"><Search className="size-4" /></button>
        <Popover width="w-52" trigger={
          <button className="flex h-8 items-center gap-1.5 rounded-md bg-primary px-3 text-[13px] font-medium text-primary-foreground hover:opacity-90"><Plus className="size-3.5" /> New</button>
        }>
          <button onClick={onNewContact} className={MENU_ITEM}>New contact</button>
          <button onClick={() => router.push("/import")} className={MENU_ITEM}>Import LinkedIn export</button>
          <button onClick={score} className={MENU_ITEM}>Score contacts</button>
        </Popover>
        <Notifications />
        <Shortcuts />
        <ThemeToggle />
        <UserMenu />
      </header>
      <nav className="flex gap-1 overflow-x-auto border-b bg-card px-3 py-1.5 md:hidden" aria-label="Sections">
        {NAV.flatMap((g) => g.items).map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className={cn("flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[13px]", isActive(path, href) ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground")}>
            <Icon className="size-3.5" /> {label}
          </Link>
        ))}
      </nav>
    </>
  );
}

export function Topbar(props: Props) {
  return <Bar path={usePathname()} {...props} />;
}

export function TopbarFallback(props: Props) {
  return <Bar path={null} {...props} />;
}
