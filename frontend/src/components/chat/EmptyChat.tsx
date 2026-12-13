import type { ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";
import { PandaAvatar } from "../brand/PandaAvatar";

const SUGGESTIONS = ["Summarise my document in a few lines", "What are the key points?", "Which topics does it cover?"];

interface EmptyChatProps {
  hasDocuments: boolean;
  documentsLoading: boolean;
  uploadAction: ReactNode;
  onPickSuggestion: (text: string) => void;
}

/** The welcome screen of a brand-new chat. */
export function EmptyChat({ hasDocuments, documentsLoading, uploadAction, onPickSuggestion }: EmptyChatProps) {
  return (
    <div className="mx-auto flex min-h-full max-w-3xl flex-col items-center justify-center px-6 py-14 text-center">
      <PandaAvatar size="lg" className="mb-7" />
      <p className="mb-3 text-xs font-medium uppercase tracking-[0.2em] text-accent">Your private knowledge space</p>
      <h2 className="text-4xl font-semibold tracking-[-0.045em] text-primary sm:text-5xl">What would you like to know?</h2>
      <p className="mt-4 max-w-lg text-base leading-7 text-muted">
        Ask a question about your documents. NovaChat finds the relevant passages and shows you exactly where they came from.
      </p>

      {documentsLoading ? null : hasDocuments ? (
        <div className="mt-9 flex flex-wrap justify-center gap-2.5" aria-label="Question ideas">
          {SUGGESTIONS.map((text) => (
            <button
              key={text}
              type="button"
              onClick={() => onPickSuggestion(text)}
              className="group inline-flex items-center gap-2 rounded-xl border border-line bg-surface px-4 py-3 text-left text-sm text-muted transition duration-200 hover:border-accent/40 hover:bg-surface-raised hover:text-primary"
            >
              {text}
              <ArrowUpRight aria-hidden="true" className="h-3.5 w-3.5 text-accent opacity-0 transition group-hover:opacity-100" />
            </button>
          ))}
        </div>
      ) : (
        <div className="mt-9 w-full max-w-md rounded-2xl border border-line bg-surface p-6">
          <p className="mb-1 font-medium text-primary">Start with a document</p>
          <p className="mb-5 text-sm text-muted">Upload a PDF to make it searchable and ask questions about its contents.</p>
          {uploadAction}
        </div>
      )}
    </div>
  );
}
