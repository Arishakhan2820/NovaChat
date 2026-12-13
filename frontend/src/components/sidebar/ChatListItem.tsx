import { MessageCircle, Pencil, Trash2 } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import type { ChatSummary } from "../../services/types";
import { errorMessage } from "../../utils/errors";
import { IconButton } from "../common/Button";

interface ChatListItemProps {
  chat: ChatSummary;
  active: boolean;
  onNavigate: () => void;
  onRename: (title: string) => Promise<void>;
  onDelete: () => void;
}

export function ChatListItem({ chat, active, onNavigate, onRename, onDelete }: ChatListItemProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(chat.title);
  const [error, setError] = useState<string | null>(null);

  function startEditing() {
    setDraft(chat.title);
    setError(null);
    setEditing(true);
  }

  async function save() {
    const title = draft.trim();
    if (!title || title === chat.title) {
      setEditing(false);
      return;
    }
    try {
      await onRename(title);
      setEditing(false);
    } catch (err) {
      setError(errorMessage(err, "Could not rename this chat."));
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") void save();
    if (event.key === "Escape") setEditing(false);
  }

  if (editing) {
    return (
      <li className="px-2 py-1">
        <label className="sr-only" htmlFor={`rename-${chat.id}`}>
          Chat name
        </label>
        <input
          id={`rename-${chat.id}`}
          autoFocus
          value={draft}
          maxLength={100}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
          onBlur={() => void save()}
          className="w-full rounded-lg border border-accent/50 bg-surface-raised px-3 py-2 text-sm text-primary focus:outline-none"
        />
        {error && (
          <p role="alert" className="mt-1 px-1 text-xs font-medium text-danger">
            {error}
          </p>
        )}
      </li>
    );
  }

  return (
    <li className={`group mx-2 flex items-center rounded-lg transition duration-150 ${active ? "bg-surface-raised text-primary" : "text-muted hover:bg-surface hover:text-primary"}`}>
      <Link
        to={`/chat/${chat.id}`}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        className="flex min-w-0 flex-1 items-center gap-2.5 px-3 py-2.5 text-[0.82rem]"
      >
        <MessageCircle aria-hidden="true" className="h-4 w-4 shrink-0 opacity-80" />
        <span className="truncate">{chat.title}</span>
      </Link>
      <div className="flex shrink-0 pr-1 md:opacity-0 md:transition md:group-focus-within:opacity-100 md:group-hover:opacity-100">
        <IconButton onClick={startEditing} aria-label={`Rename chat ${chat.title}`} className="h-7 w-7 text-muted hover:bg-surface-raised hover:text-primary">
          <Pencil aria-hidden="true" className="h-4 w-4" />
        </IconButton>
        <IconButton onClick={onDelete} aria-label={`Delete chat ${chat.title}`} className="h-7 w-7 text-muted hover:bg-surface-raised hover:text-danger">
          <Trash2 aria-hidden="true" className="h-4 w-4" />
        </IconButton>
      </div>
    </li>
  );
}
