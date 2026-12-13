import type { ReactNode } from "react";
import { CircleAlert } from "lucide-react";
import { Button } from "./Button";

interface ErrorStateProps {
  title: string;
  message: string;
  retryLabel?: string;
  onRetry?: () => void;
  children?: ReactNode;
  compact?: boolean;
}

/** Clear, compact error state with an optional retry action. */
export function ErrorState({ title, message, retryLabel = "Try again", onRetry, children, compact = false }: ErrorStateProps) {
  return (
    <div role="alert" className={`flex flex-col items-center text-center ${compact ? "gap-2 py-3" : "gap-3 px-6 py-10"}`}>
      <span className={`grid place-items-center rounded-2xl border border-line bg-surface text-muted ${compact ? "h-11 w-11" : "h-14 w-14"}`}>
        <CircleAlert aria-hidden="true" className={compact ? "h-5 w-5" : "h-6 w-6"} />
      </span>
      <h2 className={`font-semibold tracking-tight text-primary ${compact ? "text-xl" : "text-3xl"}`}>{title}</h2>
      <p className="max-w-md text-sm leading-relaxed text-muted">{message}</p>
      <div className="mt-1 flex flex-wrap justify-center gap-2">
        {onRetry && <Button onClick={onRetry}>{retryLabel}</Button>}
        {children}
      </div>
    </div>
  );
}
