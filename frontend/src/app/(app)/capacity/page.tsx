"use client";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Label, Select } from "@/components/ui/field";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";
import { day, num, pct } from "@/lib/format";
import type { EnquiryRow } from "@/lib/types";

type Cap = {
  week0: string;
  weeks: number;
  resources: { resource: string; capacity: string; load: string[]; utilisation: string }[];
  projects: {
    id: string;
    name: string;
    start_week: number;
    end_week: number;
    buffer_weeks: number;
    buffer_hours: string;
    buffer_used_hours: string;
    chain_complete: string;
    status: string;
  }[];
  bottleneck: string;
  bottleneck_load: string;
  assumptions: string[];
};
type Take = {
  earliest_start: string | null;
  finish: string | null;
  bottleneck: string;
  load_before: string;
  load_after: string;
  existing_projects_shifted: number;
  buffer_hours: string;
  phases: { phase: string; resource: string; safe_hours: string }[];
};

const STATUS_TONE = { "On track": "slate", Watch: "blue", Act: "red" } as const;

export default function CapacityPage() {
  const { data, error, reload } = useData<Cap>("/capacity");
  const { data: enquiries } = useData<EnquiryRow[]>("/enquiries");
  const [eid, setEid] = useState("");
  const [take, setTake] = useState<Take | null>(null);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;
  const candidates = (enquiries ?? []).filter((e) => e.screening && e.status !== "declined");

  return (
    <>
      <PageHeader
        title="Capacity"
        sub={`Bottleneck: ${data.bottleneck}, ${pct(data.bottleneck_load)} loaded over the next ${data.weeks} weeks. A model, not a promise.`}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardTitle>Load per resource (hours per week)</CardTitle>
          <div className="grid gap-4 md:grid-cols-3">
            {data.resources.map((r) => (
              <div key={r.resource}>
                <p className="text-caption text-muted">
                  {r.resource} · capacity {num(r.capacity)} h · {pct(r.utilisation)}
                </p>
                <div className="h-40">
                  <ResponsiveContainer>
                    <BarChart data={r.load.map((v, i) => ({ week: i, hours: Number(v) }))}>
                      <CartesianGrid vertical={false} stroke="rgb(var(--border))" />
                      <XAxis dataKey="week" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} width={30} />
                      <Tooltip />
                      <ReferenceLine
                        y={Number(r.capacity)}
                        stroke="rgb(var(--danger))"
                        strokeDasharray="4 4"
                      />
                      <Bar dataKey="hours" fill="rgb(var(--ink))" isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardTitle>Can we take this job?</CardTitle>
          <Label htmlFor="enq">Enquiry</Label>
          <Select id="enq" value={eid} onChange={(e) => setEid(e.target.value)}>
            <option value="">Choose an analysed enquiry</option>
            {candidates.map((e) => (
              <option key={e.id} value={e.id}>
                {e.id} {e.title}
              </option>
            ))}
          </Select>
          <Button
            className="mt-3"
            variant="primary"
            disabled={!eid}
            onClick={async () => {
              try {
                setTake(await send<Take>("POST", "/capacity/can-take", { enquiry_id: eid }));
              } catch (e) {
                toast.error(e instanceof Error ? e.message : "Refused.");
              }
            }}
          >
            Check
          </Button>
          {take && (
            <div className="mt-3 space-y-1 text-body" aria-live="polite">
              <p>
                Earliest feasible start:{" "}
                <strong>
                  {take.earliest_start ? day(take.earliest_start) : "not within the horizon"}
                </strong>
              </p>
              <p>Finish (before buffer): {day(take.finish)}</p>
              <p className="num text-caption text-muted">
                {take.bottleneck} load {pct(take.load_before)} → {pct(take.load_after)}; project
                buffer {num(take.buffer_hours)} h; current projects moved:{" "}
                {take.existing_projects_shifted}
              </p>
            </div>
          )}
        </Card>
      </div>
      <Card className="mt-4 overflow-x-auto">
        <CardTitle>Projects and buffers</CardTitle>
        <div className="min-w-[760px]">
          <div className="grid grid-cols-[220px_1fr_110px] gap-2 text-caption text-muted">
            <span>Project</span>
            <span>Weeks from {day(data.week0)}</span>
            <span>Buffer</span>
          </div>
          {data.projects.map((p) => {
            const used = Number(p.buffer_used_hours) / (Number(p.buffer_hours) || 1);
            return (
              <div key={p.id} className="mt-2 grid grid-cols-[220px_1fr_110px] items-center gap-2">
                <span className="truncate text-body">{p.name}</span>
                <div className="relative h-5 rounded bg-canvas">
                  <div
                    className="absolute h-5 rounded bg-ink/80"
                    style={{
                      left: `${(p.start_week / data.weeks) * 100}%`,
                      width: `${((p.end_week - p.start_week) / data.weeks) * 100}%`,
                    }}
                  />
                  <div
                    className="absolute h-5 rounded bg-amber/60"
                    style={{
                      left: `${(p.end_week / data.weeks) * 100}%`,
                      width: `${(p.buffer_weeks / data.weeks) * 100}%`,
                    }}
                    title="project buffer"
                  />
                </div>
                <span className="flex items-center gap-2">
                  <Pill tone={STATUS_TONE[p.status as keyof typeof STATUS_TONE] ?? "slate"}>
                    {p.status}
                  </Pill>
                  <span className="num text-caption">{pct(used)}</span>
                </span>
              </div>
            );
          })}
        </div>
      </Card>
      <Card className="mt-4">
        <CardTitle>Assumptions</CardTitle>
        <ul className="list-disc space-y-1 pl-5 text-caption text-muted">
          {data.assumptions.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
      </Card>
    </>
  );
}
