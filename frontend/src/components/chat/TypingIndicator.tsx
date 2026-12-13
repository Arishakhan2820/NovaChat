import { PandaAvatar } from "../brand/PandaAvatar";

/** Three staggered dots show the active answer request. */
export function TypingIndicator({ seconds }: { seconds: number }) {
  return (
    <div role="status" aria-label="NovaChat is generating a response" aria-live="polite" className="flex items-start gap-3 animate-pop">
      <PandaAvatar className="mt-1" />
      <div className="rounded-2xl border border-line bg-surface px-4 py-3 shadow-soft">
        <div className="flex h-6 items-center gap-1.5" aria-hidden="true">
          {[0, 1, 2].map((index) => (
            <span
              key={index}
              className="typing-dot h-2 w-2 rounded-full bg-accent"
              style={{ animationDelay: `${index * 0.18}s` }}
            />
          ))}
        </div>
        <p className="mt-1 text-xs text-muted">
          Thinking… {seconds}s{seconds >= 8 ? " · this may take a little while" : ""}
        </p>
      </div>
    </div>
  );
}
