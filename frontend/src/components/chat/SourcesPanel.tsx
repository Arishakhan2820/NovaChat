import { BookOpen, ChevronDown, FileText } from "lucide-react";
import { useId, useState } from "react";
import type { Source } from "../../services/types";

interface SourcesPanelProps {
  sources: Source[];
  defaultOpen?: boolean;
}

const SOURCE_PREVIEW_LIMIT = 240;

function sourcePreview(snippet: string): string {
  const trimmed = snippet.trim();
  if (trimmed.length <= SOURCE_PREVIEW_LIMIT) return trimmed;
  return `${trimmed.slice(0, SOURCE_PREVIEW_LIMIT - 1).trimEnd()}…`;
}

/** "Where did this answer come from?": file name, page and the exact passage that was used. */
export function SourcesPanel({ sources, defaultOpen = false }: SourcesPanelProps) {
  const [open, setOpen] = useState(defaultOpen);
  const listId = useId();
  if (sources.length === 0) return null;

  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={listId}
        className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-muted transition hover:border-accent/40 hover:text-primary"
      >
        <BookOpen aria-hidden="true" className="h-4 w-4" />
        Sources ({sources.length})
        <ChevronDown aria-hidden="true" className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <ul id={listId} className="mt-3 space-y-2">
          {sources.map((source) => (
            <li key={`${source.document_id}-${source.chunk_index}`} className="animate-pop rounded-lg border border-line bg-surface p-3 text-xs">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-primary">
                <span className="grid h-6 min-w-6 place-items-center rounded-md bg-accent/15 px-1.5 text-xs font-semibold text-accent" aria-label={`Source ${source.ref}`}>
                  {source.ref}
                </span>
                <FileText aria-hidden="true" className="h-4 w-4 shrink-0" />
                <span className="font-semibold break-all">{source.document_name}</span>
                <span className="text-muted">· page {source.page_number}</span>
                <span className="ml-auto text-xs text-muted">match {Math.round(source.relevance * 100)}%</span>
              </div>
              <blockquote className="mt-2 border-l-2 border-accent/50 pl-3 text-xs leading-5 text-muted [overflow-wrap:anywhere]">
                {sourcePreview(source.snippet)}
              </blockquote>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
