import { Plus, X } from "lucide-react";
import { useEffect } from "react";
import { useMatch, useNavigate } from "react-router-dom";
import type { UseChats } from "../../hooks/useChats";
import { Logo } from "../brand/Logo";
import { Signature } from "../brand/Signature";
import { Button, IconButton } from "../common/Button";
import { ChatList } from "../sidebar/ChatList";

interface SidebarProps {
  chats: UseChats;
  /** Phones only: whether the drawer is open. On wider screens the sidebar is always visible. */
  open: boolean;
  onClose: () => void;
}

export function Sidebar({ chats, open, onClose }: SidebarProps) {
  const navigate = useNavigate();
  const activeChatId = useMatch("/chat/:chatId")?.params.chatId;

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  function newChat() {
    navigate("/");
    onClose();
  }

  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-black/70 backdrop-blur-sm md:hidden" onClick={onClose} aria-hidden="true" />}
      <aside
        id="sidebar"
        aria-label="Chat history"
        className={`fixed inset-y-0 left-0 z-40 flex w-80 max-w-[86vw] flex-col border-r border-line bg-sidebar text-primary transition-[transform,visibility] duration-300 md:static md:w-72 md:max-w-none md:shrink-0 md:translate-x-0 ${
          open ? "translate-x-0" : "max-md:invisible max-md:-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-5 pb-5 pt-6">
          <Logo tone="cream" />
          <IconButton onClick={onClose} aria-label="Close menu" className="text-muted hover:bg-surface-raised hover:text-primary md:hidden">
            <X aria-hidden="true" className="h-5 w-5" />
          </IconButton>
        </div>

        <div className="px-4 pb-6">
          <Button variant="onNavy" onClick={newChat} className="w-full">
            <Plus aria-hidden="true" className="h-4 w-4 text-accent" />
            New chat
          </Button>
        </div>

        <nav aria-label="Your chats" className="flex min-h-0 flex-1 flex-col">
          <h2 className="px-5 pb-2 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-muted">Recent</h2>
          <div className="min-h-0 flex-1 overflow-y-auto pb-2">
            <ChatList chats={chats} activeChatId={activeChatId} onNavigate={onClose} onActiveChatDeleted={() => navigate("/")} />
          </div>
        </nav>

        <div className="border-t border-line px-5 py-4">
          <Signature tone="cream" className="text-left" />
        </div>
      </aside>
    </>
  );
}
