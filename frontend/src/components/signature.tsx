"use client";
import * as Tooltip from "@radix-ui/react-tooltip";
import { motion, useReducedMotion } from "framer-motion";
import { Check, Shield } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { eur } from "@/lib/format";
import type { Change, Line } from "@/lib/types";
import { cn } from "@/lib/cn";
import { Button } from "./ui/button";
import { Pill, type Tone } from "./ui/pill";

export function ClassPill({ value, resolved }: { value: string | null; resolved?: boolean }) {
  if (resolved) return <Pill tone="green">Resolved</Pill>;
  if (value === "GREEN") return <Pill tone="green">Green</Pill>;
  if (value === "YELLOW") return <Pill tone="yellow">Yellow</Pill>;
  return <Pill tone="slate">{value ?? "–"}</Pill>;
}

export function SourceChip({ line }: { line: Line }) {
  if (!line.source) return <Pill tone="red">No source</Pill>;
  const tone: Tone = line.source.kind === "manual" ? "blue" : "slate";
  return (
    <Tooltip.Provider delayDuration={150}>
      <Tooltip.Root>
        <Tooltip.Trigger asChild>
          <button type="button" className="max-w-[180px] truncate text-left">
            <Pill tone={tone}>{line.source.kind === "manual" ? "manual" : line.source.ref}</Pill>
          </button>
        </Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content
            sideOffset={6}
            className="z-50 max-w-sm rounded-input border border-border bg-surface p-3 text-caption text-fg shadow-soft"
          >
            <p className="font-medium">{line.source.label}</p>
            <p className="num mt-1 text-muted">{line.calculation}</p>
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    </Tooltip.Provider>
  );
}

export function ConfidenceDot({ value, reason }: { value: string; reason: string }) {
  const n = Number(value);
  const color = n >= 0.8 ? "bg-success" : n > 0 ? "bg-warning" : "bg-slate";
  return (
    <span className="inline-flex items-center gap-1 text-caption text-muted" title={reason}>
      <span className={cn("inline-block h-2 w-2 rounded-full", color)} aria-hidden />
      {n > 0 ? `${Math.round(n * 100)} %` : "no match"}
      <span className="sr-only">{reason}</span>
    </span>
  );
}

export function GuardBadge({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-canvas px-2 py-0.5 text-caption text-muted">
      <Shield size={13} aria-hidden /> {children}
    </span>
  );
}

export function PriceRangeMeter({
  low,
  mid,
  high,
  precise,
}: {
  low: string;
  mid: string;
  high: string;
  precise?: string | null;
}) {
  const lo = Number(low);
  const hi = Number(high);
  const span = hi - lo || 1;
  const pos = (v: number) => `${Math.min(100, Math.max(0, ((v - lo) / span) * 100))}%`;
  const reduce = useReducedMotion();
  const exact = precise !== null && precise !== undefined;
  return (
    <div className="space-y-2">
      <div className="relative h-3 rounded-full bg-canvas">
        <motion.div
          className="absolute top-0 h-3 rounded-full bg-amber/50"
          initial={false}
          animate={
            exact ? { left: pos(Number(precise)), width: "4px" } : { left: "0%", width: "100%" }
          }
          transition={{ duration: reduce ? 0 : 0.35 }}
        />
        {!exact && (
          <div
            className="absolute top-[-3px] h-[18px] w-[2px] bg-ink"
            style={{ left: pos(Number(mid)) }}
          />
        )}
      </div>
      <div className="num flex justify-between text-caption text-muted">
        <span>P20 {eur(low)}</span>
        <span className="text-fg">{exact ? `Precise ${eur(precise)}` : `Median ${eur(mid)}`}</span>
        <span>P80 {eur(high)}</span>
      </div>
    </div>
  );
}

export function HiddenCostCard({
  title,
  detail,
  amount,
  onAdd,
  onDismiss,
}: {
  title: string;
  detail: string;
  amount: string;
  onAdd: () => void;
  onDismiss: () => void;
}) {
  return (
    <div className="rounded-card border-2 border-amber/60 bg-surface p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-semibold">{title}</p>
          <p className="mt-1 text-caption text-muted">{detail}</p>
        </div>
        <span className="num whitespace-nowrap">{eur(amount)}</span>
      </div>
      <div className="mt-3 flex gap-2">
        <Button size="sm" variant="primary" onClick={onAdd}>
          Add
        </Button>
        <Button size="sm" variant="ghost" onClick={onDismiss}>
          Dismiss
        </Button>
      </div>
    </div>
  );
}

const STEPS = ["Enquiry", "Rough", "Quote", "Accepted", "Changes", "Invoice"] as const;

export function Timeline({ reached }: { reached: number }) {
  return (
    <ol className="flex flex-wrap items-center gap-2" aria-label="Progress">
      {STEPS.map((s, i) => (
        <li key={s} className="flex items-center gap-2 text-caption">
          <span
            className={cn(
              "inline-flex h-6 w-6 items-center justify-center rounded-full border",
              i <= reached ? "border-ink bg-ink text-white" : "border-border text-muted",
            )}
          >
            {i < reached ? <Check size={13} aria-hidden /> : i + 1}
          </span>
          <span className={i <= reached ? "text-fg" : "text-muted"}>{s}</span>
          {i < STEPS.length - 1 && <span className="h-px w-4 bg-border" aria-hidden />}
        </li>
      ))}
    </ol>
  );
}

const laneTone: Record<Change["lane"], Tone> = {
  GREEN: "green",
  YELLOW: "yellow",
  INCLUDED: "slate",
  CREDIT: "blue",
  UNCLEAR: "red",
  APPROVED: "ink",
};

export function ChangeCard({ change, actions }: { change: Change; actions?: ReactNode }) {
  return (
    <div className="rounded-card border border-border bg-surface p-4 shadow-soft">
      <div className="flex items-start justify-between gap-2">
        <Pill tone={laneTone[change.lane]}>{change.lane.toLowerCase()}</Pill>
        <span className="num text-body">{eur(change.delta)}</span>
      </div>
      <p className="mt-2 text-body">&ldquo;{change.request}&rdquo;</p>
      <p className="mt-1 text-caption text-muted">
        {change.scope === "INCLUDED" && change.cites
          ? `Already in your quote, position ${change.cites}. No charge.`
          : (change.question ??
            (change.cites
              ? `Relates to position ${change.cites}`
              : change.reasons.join(", ") || " "))}
      </p>
      <p className="mt-1 text-caption text-muted">
        {change.work_allowed
          ? "Work allowed"
          : `Work blocked until the client approves (${change.gate.toLowerCase().replace("_", " ")})`}
      </p>
      {actions && <div className="mt-3 flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function CountUp({ value, format }: { value: number; format: (n: number) => string }) {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    if (reduce) {
      setShown(value);
      return;
    }
    const start = performance.now();
    const a = from.current;
    let frame = 0;
    const tick = (t: number) => {
      const k = Math.min(1, (t - start) / 350);
      setShown(a + (value - a) * k);
      if (k < 1) frame = requestAnimationFrame(tick);
      else from.current = value;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value, reduce]);
  return <span className="num">{format(shown)}</span>;
}
