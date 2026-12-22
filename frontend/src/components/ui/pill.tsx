import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

const tones = {
  green: "bg-success/10 text-success border-success/30",
  yellow: "bg-amber/15 text-[#8a5a00] border-amber/40 dark:text-amber",
  slate: "bg-slate/10 text-slate border-slate/30",
  red: "bg-danger/10 text-danger border-danger/30",
  blue: "bg-info/10 text-info border-info/30",
  ink: "bg-ink text-white border-ink",
} as const;

export type Tone = keyof typeof tones;

export function Pill({
  tone = "slate",
  children,
  className,
}: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-caption font-medium",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}
