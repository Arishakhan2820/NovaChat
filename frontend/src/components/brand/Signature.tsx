interface SignatureProps {
  tone?: "navy" | "cream";
  className?: string;
}

export function Signature({ tone = "navy", className = "" }: SignatureProps) {
  return (
    <p
      aria-label="NovaChat"
      className={`text-xs tracking-wide ${tone === "cream" ? "text-muted" : "text-muted"} ${className}`}
    >
      Private by design
    </p>
  );
}
