interface LogoProps {
  tone?: "navy" | "cream";
  className?: string;
}

export function Logo({ tone = "navy", className = "" }: LogoProps) {
  return (
    <span className={`inline-flex items-center gap-2 text-[1.05rem] font-semibold tracking-[-0.035em] ${tone === "cream" ? "text-primary" : "text-primary"} ${className}`}>
      <span aria-hidden="true" className="grid h-7 w-7 place-items-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
        <span className="h-2 w-2 rounded-full bg-accent" />
      </span>
      <span>Nova<span className="font-normal text-muted">Chat</span></span>
    </span>
  );
}
