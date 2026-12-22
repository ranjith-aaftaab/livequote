"use client";
import { Info } from "lucide-react";
import Link from "next/link";
import { PageHeader } from "@/components/shell";
import { CountUp } from "@/components/signature";
import { ErrorState } from "@/components/states";
import { Card, CardTitle } from "@/components/ui/card";
import { Pill, type Tone } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { duration, eur, eur0, num } from "@/lib/format";

type Home = {
  kpis: {
    seconds_to_rough: number | null;
    seconds_to_precise: number | null;
    hours_saved_per_week: string | null;
    change_revenue_secured: string;
  };
  roi: { baseline_profit: string; s1_profit: string; uplift: string; assumptions: string[] };
  attention: { kind: string; text: string; href: string }[];
  pipeline: Record<string, number>;
};

const KIND: Record<string, Tone> = {
  yellow: "yellow",
  approval: "blue",
  followup: "slate",
  stale: "red",
  review: "red",
  screening: "slate",
};
const STAGES: [string, string][] = [
  ["new", "Enquiry"],
  ["rough_sent", "Rough sent"],
  ["quote_sent", "Quote sent"],
  ["accepted", "Accepted"],
  ["in_progress", "In progress"],
  ["invoiced", "Invoiced"],
];

export default function HomePage() {
  const { data, error, reload } = useData<Home>("/home");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;
  const k = data.kpis;
  return (
    <>
      <PageHeader
        title="Home"
        sub="ShopfitCo loses 15 to 20 margin points to unbilled setup and unpriced revisions. LiveQuote prices every line from data and bills every approved change."
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Time to rough quote" value={duration(k.seconds_to_rough)} tag="P" />
        <Kpi label="Time to precise quote" value={duration(k.seconds_to_precise)} tag="P" />
        <Kpi
          label="Founder hours saved per week"
          value={
            k.hours_saved_per_week ? `${num(k.hours_saved_per_week)} h` : "log a benchmark first"
          }
          tag="P"
        />
        <Card>
          <p className="text-caption text-muted">Change revenue secured [P]</p>
          <p className="mt-2 text-h1">
            <CountUp value={Number(k.change_revenue_secured)} format={(n) => eur(n)} />
          </p>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardTitle>Needs your attention</CardTitle>
          {data.attention.length === 0 ? (
            <p className="text-body text-muted">Nothing open.</p>
          ) : (
            <ul className="divide-y divide-border" aria-live="polite">
              {data.attention.map((a, i) => (
                <li key={i} className="flex items-center justify-between gap-3 py-2">
                  <Link href={a.href} className="text-body hover:underline">
                    {a.text}
                  </Link>
                  <Pill tone={KIND[a.kind] ?? "slate"}>{a.kind}</Pill>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <CardTitle
            aside={
              <span title={data.roi.assumptions.join("\n")} className="text-muted">
                <Info size={16} aria-label="Assumptions" />
              </span>
            }
          >
            Scenario 1 effect
          </CardTitle>
          <p className="num text-h1">{eur0(data.roi.uplift)}</p>
          <p className="mt-1 text-caption text-muted">
            Net profit per year from {eur0(data.roi.baseline_profit)} to {eur0(data.roi.s1_profit)}.
            Modelled with working assumptions [A]; see Impact.
          </p>
        </Card>
      </div>
      <Card className="mt-4">
        <CardTitle>Pipeline</CardTitle>
        <ol className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {STAGES.map(([key, label]) => (
            <li key={key} className="rounded-input border border-border p-3">
              <p className="text-caption text-muted">{label}</p>
              <p className="num text-h2">{data.pipeline[key] ?? 0}</p>
            </li>
          ))}
        </ol>
      </Card>
    </>
  );
}

function Kpi({ label, value, tag }: { label: string; value: string; tag: string }) {
  const measured = /\d/.test(value);
  return (
    <Card>
      <p className="text-caption text-muted">
        {label} [{tag}]
      </p>
      <p className={measured ? "num mt-2 text-h1" : "mt-3 text-body text-muted"}>{value}</p>
    </Card>
  );
}
