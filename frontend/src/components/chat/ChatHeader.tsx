import { Menu, SquarePen } from "lucide-react";
import { Logo } from "../brand/Logo";
import { IconButton } from "../common/Button";

interface ChatHeaderProps {
  title: string;
  onOpenSidebar: () => void;
  onNewChat: () => void;
}

/** Slim bar above the conversation. On phones it holds the button that opens the sidebar drawer. */
export function ChatHeader({ title, onOpenSidebar, onNewChat }: ChatHeaderProps) {
  return (
    <header className="flex items-center gap-3 border-b border-line/80 bg-background/90 px-4 py-3 backdrop-blur-xl sm:px-7">
      <IconButton onClick={onOpenSidebar} aria-label="Open menu" className="text-muted hover:bg-surface-raised hover:text-primary md:hidden">
        <Menu aria-hidden="true" className="h-5 w-5" />
      </IconButton>
      <Logo className="md:hidden" />
      <h1 className="min-w-0 flex-1 truncate text-center text-sm font-medium tracking-wide text-muted md:text-left">
        <span className="md:hidden sr-only">{title}</span>
        <span className="hidden md:inline">{title}</span>
      </h1>
      <IconButton onClick={onNewChat} aria-label="New chat" className="text-muted hover:bg-surface-raised hover:text-primary md:hidden">
        <SquarePen aria-hidden="true" className="h-4 w-4" />
      </IconButton>
    </header>
  );
}
