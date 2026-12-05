import { Activity, Briefcase, Building2, CalendarClock, Kanban, LayoutDashboard, Settings, TrendingUp, Upload, Users, type LucideIcon } from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };

export const NAV: { label: string; items: NavItem[] }[] = [
  { label: "Workspace", items: [
    { href: "/", label: "Overview", icon: LayoutDashboard },
    { href: "/contacts", label: "Contacts", icon: Users },
    { href: "/referrals", label: "Companies", icon: Building2 },
    { href: "/hiring", label: "Hiring", icon: Briefcase },
    { href: "/pipeline", label: "Pipeline", icon: Kanban },
    { href: "/followups", label: "Follow-ups", icon: CalendarClock },
  ] },
  { label: "Insights", items: [{ href: "/analytics", label: "Analytics", icon: TrendingUp }] },
  { label: "Management", items: [
    { href: "/import", label: "Import", icon: Upload },
    { href: "/system", label: "System", icon: Activity },
    { href: "/settings", label: "Settings", icon: Settings },
  ] },
];

export const isActive = (path: string | null, href: string) =>
  path !== null && (href === "/" ? path === "/" : path.startsWith(href));
