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
import { Input, Label } from "@/components/ui/field";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";
import { duration, eur, eur0, num, pct, stamp } from "@/lib/format";

type Scenario = {
  key: string;
  label: string;
  revenue: string;
  gross_profit: string;
  leak_cost: string;
  overhead: string;
  subscription: string;
  project_lead: string;
  net_profit: string;
  gross_margin: string;
  margin_after_leak: string;
  net_margin: string;
  steps: string[];
};
type Impact = {
  inputs: Record<string, { value: string; tag: string; source: string }>;
  scenarios: Scenario[];
  deck_targets: Record<string, { revenue: string; net_margin: string; profit: string }>;
  tornado: { name: string; low: string; high: string; swing: string }[];
  monte_carlo: { runs: number; seed: number; profit: string[]; margin: string[]; scenario: string };
  break_even: {
    subscription_hours_per_year: string;
    lead_extra_revenue: string;
    lead_gate_margin: string;
    lead_gate_open: boolean;
  };
  measured: {
    median_seconds_to_rough: number | null;
    rough_samples: number;
    median_seconds_to_precise: number | null;
    precise_samples: number;
    green_rate: string | null;
    items_classified: number;
    override_rate: string | null;
    overrides_by_template: Record<string, number>;
    change_value_billed: string;
    included_items: number;
    enquiries_screened_out: number;
    hours_not_spent: string;
    founder_hours_saved_per_week: string | null;
    benchmark_entries: number;
    acceptance_by_variant: Record<string, { views: number; accepted: number }>;
  };
};
type Bench = {
  id: number;
  label: string;
  manual_minutes: string;
  livequote_minutes: string;
  deviation_pct: string;
  corrections: number;
  at: string;
};

export default function ImpactPage() {
  const { data: base, error, reload } = useData<Impact>("/impact");
  const { data: bench, reload: reloadBench } = useData<Bench[]>("/benchmark");
  const [sim, setSim] = useState<Impact | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [b, setB] = useState({
    label: "",
    manual_minutes: "",
    livequote_minutes: "",
    deviation_pct: "0",
    corrections: "0",
  });
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!base) return <PageSkeleton />;
  const d = sim ?? base;
  const s1 = d.scenarios.find((s) => s.key === "s1");
  const m = base.measured;
  const tornado = d.tornado.map((t) => ({
    name: t.name.replaceAll("_", " "),
    low: Number(t.low) - Number(s1?.net_profit),
    high: Number(t.high) - Number(s1?.net_profit),
  }));

  return (
    <>
      <PageHeader
        title="Impact"
        sub="Deterministic model. [A] working assumption, [P] proof from literature or measured in this app."
      />
      <div className="grid gap-4 xl:grid-cols-3">
        {d.scenarios.map((s) => {
          const target = d.deck_targets[s.key];
          return (
            <Card key={s.key}>
              <CardTitle>{s.label}</CardTitle>
              <dl className="num space-y-1 text-body">
                <Pair k="Revenue" v={eur0(s.revenue)} />
                <Pair k={`Gross profit (${pct(s.gross_margin)})`} v={eur0(s.gross_profit)} />
                <Pair k="Leak" v={`-${eur0(s.leak_cost)}`} />
                <Pair k="Fixed overhead" v={`-${eur0(s.overhead)}`} />
                {Number(s.subscription) > 0 && (
                  <Pair k="Subscription" v={`-${eur0(s.subscription)}`} />
                )}
                {Number(s.project_lead) > 0 && (
                  <Pair k="Project lead" v={`-${eur0(s.project_lead)}`} />
                )}
                <Pair k={`Net profit (${pct(s.net_margin)})`} v={eur0(s.net_profit)} strong />
              </dl>
              {target && (
                <p className="mt-2 text-caption text-muted">
                  Interim deck: about {eur0(target.revenue)}, {pct(target.net_margin)},{" "}
                  {eur0(target.profit)}.
                </p>
              )}
              <details className="mt-2 text-caption">
                <summary className="cursor-pointer text-muted">Arithmetic</summary>
                <ul className="num mt-1 space-y-1">
                  {s.steps.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </details>
            </Card>
          );
        })}
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardTitle>
            Sensitivity: five most influential inputs (Scenario 1 net profit, ±20 %)
          </CardTitle>
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={tornado} layout="vertical" stackOffset="sign" margin={{ left: 40 }}>
                <CartesianGrid horizontal={false} stroke="rgb(var(--border))" />
                <XAxis
                  type="number"
                  tickFormatter={(v: number) => eur0(v)}
                  tick={{ fontSize: 11 }}
                />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 12 }} width={150} />
                <Tooltip formatter={(v: number) => eur0(v)} />
                <ReferenceLine x={0} stroke="rgb(var(--ink))" />
                <Bar dataKey="low" fill="rgb(var(--slate))" isAnimationActive={false} />
                <Bar dataKey="high" fill="rgb(var(--amber))" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardTitle>Monte Carlo (Scenario 1)</CardTitle>
          <p className="text-caption text-muted">
            {num(d.monte_carlo.runs)} runs, triangular distributions, seed {d.monte_carlo.seed}.
          </p>
          <table className="num mt-2 w-full text-body">
            <thead className="text-left text-caption text-muted">
              <tr>
                <th />
                <th className="text-right">P10</th>
                <th className="text-right">P50</th>
                <th className="text-right">P90</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="pr-2 font-sans">Net profit</td>
                {d.monte_carlo.profit.map((v, i) => (
                  <td key={i} className="text-right">
                    {eur0(v)}
                  </td>
                ))}
              </tr>
              <tr>
                <td className="font-sans">Net margin</td>
                {d.monte_carlo.margin.map((v, i) => (
                  <td key={i} className="text-right">
                    {pct(v)}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
          <p className="mt-3 text-caption text-muted">
            The median sits below the point estimate because the leak range has a longer downside
            than upside.
          </p>
          <h3 className="mt-4 font-semibold">Break-even</h3>
          <p className="text-caption">
            Subscription pays off after {num(d.break_even.subscription_hours_per_year)} founder
            hours a year.
          </p>
          <p className="text-caption">
            Project lead: needs {eur0(d.break_even.lead_extra_revenue)} extra revenue; hire only
            when net margin exceeds {pct(d.break_even.lead_gate_margin)}.{" "}
            <Pill tone={d.break_even.lead_gate_open ? "green" : "slate"}>
              {d.break_even.lead_gate_open ? "gate open in Scenario 1" : "gate closed"}
            </Pill>
          </p>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card>
          <CardTitle>Inputs</CardTitle>
          <div className="max-h-96 space-y-2 overflow-y-auto">
            {Object.entries(base.inputs).map(([k, v]) => (
              <div key={k}>
                <Label htmlFor={`in-${k}`}>
                  {k.replaceAll("_", " ")} [{v.tag}]
                </Label>
                <Input
                  id={`in-${k}`}
                  value={edits[k] ?? v.value}
                  onChange={(e) => setEdits({ ...edits, [k]: e.target.value })}
                  title={v.source}
                />
              </div>
            ))}
          </div>
          <div className="mt-3 flex gap-2">
            <Button
              variant="primary"
              onClick={async () => {
                try {
                  setSim(await send<Impact>("POST", "/impact/simulate", { overrides: edits }));
                } catch (e) {
                  toast.error(e instanceof Error ? e.message : "Invalid input.");
                }
              }}
            >
              Recalculate
            </Button>
            <Button
              onClick={() => {
                setEdits({});
                setSim(null);
              }}
            >
              Reset
            </Button>
          </div>
        </Card>
        <Card>
          <CardTitle>Measured in this app [P]</CardTitle>
          <dl className="space-y-1 text-body">
            <Pair
              k={`Time to rough (${m.rough_samples})`}
              v={duration(m.median_seconds_to_rough)}
            />
            <Pair
              k={`Time to precise (${m.precise_samples})`}
              v={duration(m.median_seconds_to_precise)}
            />
            <Pair k={`Green rate (${m.items_classified} items)`} v={pct(m.green_rate)} />
            <Pair k="Manual override rate" v={pct(m.override_rate)} />
            <Pair k="Change value billed" v={eur(m.change_value_billed)} />
            <Pair k="Included items (disputes avoided)" v={String(m.included_items)} />
            <Pair
              k="Enquiries screened out"
              v={`${m.enquiries_screened_out} (${num(m.hours_not_spent)} h)`}
            />
            <Pair
              k="Founder hours saved per week"
              v={
                m.founder_hours_saved_per_week
                  ? `${num(m.founder_hours_saved_per_week)} h`
                  : "log a benchmark"
              }
            />
          </dl>
          {Object.keys(m.acceptance_by_variant).length > 0 && (
            <p className="mt-2 text-caption text-muted">
              Acceptance by variant:{" "}
              {Object.entries(m.acceptance_by_variant)
                .map(([k, v]) => `${k} ${v.accepted}/${v.views} views`)
                .join(", ")}
              . Needs real data before any conclusion.
            </p>
          )}
        </Card>
        <Card>
          <CardTitle>Benchmark</CardTitle>
          <p className="mb-2 text-caption text-muted">
            Log stopwatch times from the timing study (docs/VALIDATION.md).
          </p>
          <div className="grid grid-cols-2 gap-2">
            <Input
              aria-label="Enquiry label"
              placeholder="Enquiry"
              value={b.label}
              onChange={(e) => setB({ ...b, label: e.target.value })}
              className="col-span-2"
            />
            <Input
              aria-label="Manual minutes"
              placeholder="Manual min"
              value={b.manual_minutes}
              onChange={(e) => setB({ ...b, manual_minutes: e.target.value })}
            />
            <Input
              aria-label="LiveQuote minutes"
              placeholder="LiveQuote min"
              value={b.livequote_minutes}
              onChange={(e) => setB({ ...b, livequote_minutes: e.target.value })}
            />
            <Input
              aria-label="Deviation from reference percent"
              placeholder="Deviation %"
              value={b.deviation_pct}
              onChange={(e) => setB({ ...b, deviation_pct: e.target.value })}
            />
            <Input
              aria-label="Human corrections"
              placeholder="Corrections"
              value={b.corrections}
              onChange={(e) => setB({ ...b, corrections: e.target.value })}
            />
          </div>
          <Button
            className="mt-2"
            disabled={!b.label || !b.manual_minutes || !b.livequote_minutes}
            onClick={async () => {
              try {
                await send("POST", "/benchmark", { ...b, corrections: Number(b.corrections) || 0 });
                setB({
                  label: "",
                  manual_minutes: "",
                  livequote_minutes: "",
                  deviation_pct: "0",
                  corrections: "0",
                });
                await reloadBench();
                await reload();
              } catch (e) {
                toast.error(e instanceof Error ? e.message : "Invalid entry.");
              }
            }}
          >
            Log entry
          </Button>
          <ul className="mt-3 space-y-1 text-caption">
            {(bench ?? []).map((x) => (
              <li key={x.id}>
                {x.label}:{" "}
                <span className="num">
                  {num(x.manual_minutes)} → {num(x.livequote_minutes)} min
                </span>
                , {x.corrections} corrections, {stamp(x.at)}
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <Card className="mt-4">
        <CardTitle>Broader perspective</CardTitle>
        <ul className="list-disc space-y-1 pl-5 text-body">
          <li>
            Assumption: many small German trade firms quote by hand; the same quoting and
            change-control bottleneck likely applies beyond shop-fitting.
          </li>
          <li>
            Assumption: the skilled-labour shortage makes founder hours the scarce resource, so
            hours saved matter more than software cost.
          </li>
          <li>
            Quote speed as a conversion driver follows Oldroyd et al. (2011) on response time; the
            effect size for ShopfitCo is not measured yet.
          </li>
          <li>
            Template packs (joinery, drywall, painting) would reuse the same engine; only data files
            change.
          </li>
          <li>
            Limits: seed history is fictional; the model ignores seasonality and cash timing;
            scenario figures stay [A] until ShopfitCo data is in.
          </li>
        </ul>
      </Card>
    </>
  );
}

function Pair({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-3 ${strong ? "font-semibold" : ""}`}>
      <dt className="font-sans">{k}</dt>
      <dd className="num text-right">{v}</dd>
    </div>
  );
}
