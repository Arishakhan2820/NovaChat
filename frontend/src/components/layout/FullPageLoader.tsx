import { LoaderCircle, Sparkles } from "lucide-react";

export function FullPageLoader({ label = "Preparing your workspace…" }: { label?: string }) {
  return (
    <div role="status" className="grid min-h-dvh place-items-center bg-background">
      <div className="flex flex-col items-center gap-4">
        <span className="relative grid h-14 w-14 place-items-center rounded-2xl border border-accent/20 bg-surface text-accent">
          <Sparkles aria-hidden="true" className="h-5 w-5" />
          <LoaderCircle aria-hidden="true" className="absolute -inset-1 h-16 w-16 animate-spin text-accent/40" />
        </span>
        <p className="text-sm font-medium text-muted">{label}</p>
      </div>
    </div>
  );
}
