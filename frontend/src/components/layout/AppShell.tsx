import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { useChats, type UseChats } from "../../hooks/useChats";
import { Sidebar } from "./Sidebar";

/** What the pages inside the shell can use (via useOutletContext). */
export interface AppShellContext {
  chats: UseChats;
  openSidebar: () => void;
}

/** Sidebar (a drawer on phones) + the page area. Owns the chat list. */
export function AppShell() {
  const chats = useChats();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => setDrawerOpen(false), [pathname]);

  const context: AppShellContext = { chats, openSidebar: () => setDrawerOpen(true) };

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      <Sidebar chats={chats} open={drawerOpen} onClose={() => setDrawerOpen(false)} />
      <main className="flex min-w-0 flex-1 flex-col">
        <Outlet context={context} />
      </main>
    </div>
  );
}
