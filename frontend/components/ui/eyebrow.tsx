import { cn } from "@/lib/utils";

export function Eyebrow({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.18em] text-neutral-500",
        className,
      )}
    >
      <span className="size-1 rounded-full bg-ember-500 shadow-[0_0_10px_2px] shadow-ember-500/40" />
      {children}
    </span>
  );
}
