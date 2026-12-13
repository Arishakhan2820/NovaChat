import { SendHorizontal } from "lucide-react";
import { useLayoutEffect, useRef, type FormEvent, type KeyboardEvent } from "react";

export const MAX_QUESTION_CHARS = 1000; // matches the backend default (MAX_QUESTION_CHARS)
const COUNTER_FROM = 800;

interface MessageInputProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: (value: string) => void;
  disabled?: boolean;
  placeholder?: string;
}

export function MessageInput({ value, onChange, onSubmit, disabled = false, placeholder = "Ask about your documents…" }: MessageInputProps) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // Grow with the text (up to about 6 lines), then scroll.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  const canSend = !disabled && value.trim().length > 0;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (canSend) onSubmit(value);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter makes a new line (and never interrupt IME composition).
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-4xl px-4 pb-4 pt-3 sm:px-7">
      <div className="flex items-end gap-2 rounded-2xl border border-line bg-surface px-3 py-2 shadow-soft transition duration-200 focus-within:border-accent/60 focus-within:ring-4 focus-within:ring-accent/5">
        <label htmlFor="message-input" className="sr-only">
          Your question
        </label>
        <textarea
          id="message-input"
          ref={ref}
          rows={1}
          value={value}
          maxLength={MAX_QUESTION_CHARS}
          disabled={disabled}
          placeholder={placeholder}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
          className="max-h-40 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 text-[0.95rem] leading-6 text-primary placeholder:text-muted focus:outline-none disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={!canSend}
          aria-label="Send message"
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-background transition duration-200 hover:bg-accent/90 disabled:pointer-events-none disabled:opacity-35"
        >
          <SendHorizontal aria-hidden="true" className="h-5 w-5" />
        </button>
      </div>
      <p className="mt-2 flex justify-between px-2 text-[0.68rem] text-muted">
        <span>Enter to send · Shift+Enter for a new line</span>
        {value.length >= COUNTER_FROM && (
          <span aria-live="polite">
            {value.length}/{MAX_QUESTION_CHARS}
          </span>
        )}
      </p>
    </form>
  );
}
