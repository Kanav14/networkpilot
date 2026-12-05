"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronsLeft, ChevronsRight, Compass } from "lucide-react";
import { Avatar } from "@/components/avatar";
import { cn } from "@/lib/utils";
import { NAV, isActive } from "./nav";
import { useProfileName } from "./use-profile";

type Props = { collapsed: boolean; onToggle: () => void };

function Frame({ path, collapsed, onToggle }: Props & { path: string | null }) {
  const name = useProfileName();
  return (
    <aside className={cn("sticky top-0 hidden h-screen shrink-0 flex-col border-r bg-card transition-[width] duration-150 md:flex", collapsed ? "w-14" : "w-56")}>
      <div className="flex h-12 items-center gap-2 border-b px-3">
        <span className="grid size-7 shrink-0 place-items-center rounded-md bg-primary text-primary-foreground"><Compass className="size-4" /></span>
        {!collapsed && (
          <div className="min-w-0 leading-tight">
            <div className="truncate text-[13px] font-medium">NetworkPilot</div>
            <div className="truncate text-[11px] text-muted-foreground">Job search · Local</div>
          </div>
        )}
      </div>
      <nav className="flex-1 overflow-y-auto px-2 py-3">
        {NAV.map((g) => (
          <div key={g.label} className="mb-4">
            {!collapsed && <div className="px-2 pb-1 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">{g.label}</div>}
            {g.items.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                className={cn("group relative flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] transition-colors",
                  isActive(path, href) ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground")}
              >
                {isActive(path, href) && <span className="absolute -left-2 top-1.5 h-5 w-0.5 rounded-full bg-primary" />}
                <Icon className="size-4 shrink-0" />
                {!collapsed && <span className="truncate">{label}</span>}
                {collapsed && (
                  <span className="pointer-events-none absolute left-full z-50 ml-2 whitespace-nowrap rounded-md bg-foreground px-2 py-1 text-xs text-background opacity-0 transition-opacity group-hover:opacity-100">{label}</span>
                )}
              </Link>
            ))}
          </div>
        ))}
      </nav>
      <div className="border-t p-2">
        <Link href="/settings" className="flex items-center gap-2 rounded-md p-1.5 hover:bg-muted">
          <Avatar name={name} size={24} />
          {!collapsed && (
            <div className="min-w-0 leading-tight">
              <div className="truncate text-[13px] font-medium">{name}</div>
              <div className="text-[11px] text-muted-foreground">Local · private</div>
            </div>
          )}
        </Link>
        <button onClick={onToggle} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} className="mt-1 flex h-7 w-full items-center justify-center gap-2 rounded-md text-xs text-muted-foreground hover:bg-muted">
          {collapsed ? <ChevronsRight className="size-4" /> : <><ChevronsLeft className="size-4" /> Collapse</>}
        </button>
      </div>
    </aside>
  );
}

export function Sidebar(props: Props) {
  return <Frame path={usePathname()} {...props} />;
}

export function SidebarFallback(props: Props) {
  return <Frame path={null} {...props} />;
}
