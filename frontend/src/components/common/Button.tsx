import type { ButtonHTMLAttributes } from "react";
import { Spinner } from "./Spinner";

const VARIANTS = {
  primary: "bg-accent text-background hover:bg-accent/90",
  secondary: "border border-line bg-surface-raised text-primary hover:border-accent/40 hover:bg-surface-raised/80",
  ghost: "text-muted hover:bg-surface-raised hover:text-primary",
  onNavy: "border border-line bg-surface-raised text-primary hover:border-accent/40 hover:bg-surface-raised/80",
  onNavyGhost: "text-muted hover:bg-surface-raised hover:text-primary",
} as const;

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof VARIANTS;
  loading?: boolean;
}

/** Rounded pill button with a little wiggle on hover. */
export function Button({ variant = "primary", loading = false, className = "", children, disabled, type = "button", ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-medium transition duration-200 disabled:pointer-events-none disabled:opacity-45 ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {loading && <Spinner className="h-4 w-4" />}
      {children}
    </button>
  );
}

/** Small round icon-only button (always give it an aria-label). */
export function IconButton({ className = "", children, type = "button", ...rest }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type={type}
      className={`inline-flex h-9 w-9 items-center justify-center rounded-lg transition duration-200 disabled:pointer-events-none disabled:opacity-50 ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}
