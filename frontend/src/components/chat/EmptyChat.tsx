import { ArrowUpRight } from "lucide-react";
import { PandaAvatar } from "../brand/PandaAvatar";

const SUGGESTIONS = [
  "Explain a complex idea simply",
  "Help me brainstorm project ideas",
  "Draft a clear professional email",
];

interface EmptyChatProps {
  onPickSuggestion: (text: string) => void;
}

/** The welcome screen of a brand-new chat. */
export function EmptyChat({ onPickSuggestion }: EmptyChatProps) {
  return (
    <div className="mx-auto flex min-h-full max-w-3xl flex-col items-center justify-center px-6 py-14 text-center">
      <PandaAvatar size="lg" className="mb-7" />
      <p className="mb-3 text-xs font-medium uppercase tracking-[0.2em] text-accent">Your AI workspace</p>
      <h2 className="text-4xl font-semibold tracking-[-0.045em] text-primary sm:text-5xl">What would you like to explore?</h2>
      <p className="mt-4 max-w-lg text-base leading-7 text-muted">
        Ask NovaChat anything. Get thoughtful answers, explore ideas, and keep the conversation going.
      </p>

      <div className="mt-9 flex flex-wrap justify-center gap-2.5" aria-label="Conversation ideas">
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
    </div>
  );
}
