import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { useChats, type UseChats } from "../../hooks/useChats";
import { useDocuments, type UseDocuments } from "../../hooks/useDocuments";
import { Sidebar } from "./Sidebar";

/** What the pages inside the shell can use (via useOutletContext). */
export interface AppShellContext {
  chats: UseChats;
  documents: UseDocuments;
  openSidebar: () => void;
}

/** Sidebar (a drawer on phones) + the page area. Owns the chat and document lists. */
export function AppShell() {
  const chats = useChats();
  const documents = useDocuments();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => setDrawerOpen(false), [pathname]);

  const context: AppShellContext = { chats, documents, openSidebar: () => setDrawerOpen(true) };

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      <Sidebar chats={chats} documents={documents} open={drawerOpen} onClose={() => setDrawerOpen(false)} />
      <main className="flex min-w-0 flex-1 flex-col">
        <Outlet context={context} />
      </main>
    </div>
  );
}
