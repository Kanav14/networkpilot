"use client";
import { Suspense, useEffect, useState } from "react";
import { DemoBanner } from "@/components/demo-banner";
import { SetupBanner } from "@/components/setup-banner";
import { CommandPalette } from "./command-palette";
import { NewContactDialog } from "./new-contact-dialog";
import { Sidebar, SidebarFallback } from "./sidebar";
import { ToastProvider } from "./toast";
import { Topbar, TopbarFallback } from "./topbar";

export function AppShell({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [palette, setPalette] = useState(false);
  const [newContact, setNewContact] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return;
      if (e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((v) => !v); }
      if (e.key.toLowerCase() === "b") { e.preventDefault(); setCollapsed((v) => !v); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggle = () => setCollapsed((v) => !v);
  const bar = { onSearch: () => setPalette(true), onNewContact: () => setNewContact(true) };
  return (
    <ToastProvider>
      <div className="flex min-h-screen">
        <Suspense fallback={<SidebarFallback collapsed={collapsed} onToggle={toggle} />}>
          <Sidebar collapsed={collapsed} onToggle={toggle} />
        </Suspense>
        <div className="flex min-w-0 flex-1 flex-col">
          <Suspense fallback={<TopbarFallback {...bar} />}>
            <Topbar {...bar} />
          </Suspense>
          <main className="flex-1 px-4 py-6 lg:px-8">
            <DemoBanner />
            <Suspense fallback={null}>
              <SetupBanner />
            </Suspense>
            {children}
          </main>
        </div>
      </div>
      <CommandPalette open={palette} onOpenChange={setPalette} onNewContact={() => setNewContact(true)} />
      <NewContactDialog open={newContact} onOpenChange={setNewContact} />
    </ToastProvider>
  );
}
