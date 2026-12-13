import type { ReactNode } from "react";
import { Sparkles } from "lucide-react";
import { Logo } from "../brand/Logo";
import { Signature } from "../brand/Signature";

/** Shared styling for the preserved authentication pages. */
export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center bg-background px-4 py-10">
      <main className="flex w-full max-w-md flex-col items-center">
        <span className="mb-5 grid h-12 w-12 place-items-center rounded-2xl border border-accent/20 bg-accent/10 text-accent">
          <Sparkles aria-hidden="true" className="h-5 w-5" />
        </span>
        <Logo />
        <section className="mt-8 w-full rounded-2xl border border-line bg-surface p-7 shadow-lift">
          <h1 className="text-xl font-semibold tracking-tight text-primary">{title}</h1>
          <p className="mb-5 mt-1 text-sm text-muted">{subtitle}</p>
          {children}
        </section>
        <div className="mt-5 text-sm text-muted">{footer}</div>
        <Signature className="mt-6" />
      </main>
    </div>
  );
}
