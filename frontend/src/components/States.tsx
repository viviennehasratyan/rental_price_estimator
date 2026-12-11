import type { ReactNode } from "react";

export function Loading({ label = "Loading data…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-3 py-10 text-sm text-muted">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-coral border-t-transparent" />
      {label}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="border-l-4 border-crimson bg-white px-5 py-4 text-sm">
      <p className="font-semibold text-crimson">Something went wrong</p>
      <p className="mt-1 text-slate">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="mt-3 font-semibold text-navy underline underline-offset-4">
          Try again
        </button>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="border border-dashed border-line bg-white/60 px-5 py-6 text-sm text-slate">{children}</div>;
}

export function SectionLabel({ children, light = false }: { children: ReactNode; light?: boolean }) {
  return (
    <p className={`eyebrow-rule text-[11px] font-bold uppercase tracking-[0.22em] ${light ? "text-coral" : "text-slate"}`}>
      {children}
    </p>
  );
}
