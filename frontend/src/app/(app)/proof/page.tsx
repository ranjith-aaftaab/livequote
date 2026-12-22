"use client";
import { PageHeader } from "@/components/shell";
import { GuardBadge } from "@/components/signature";
import { ErrorState } from "@/components/states";
import { Card, CardTitle } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { pct, stamp } from "@/lib/format";

type Proof = {
  tests: {
    summary: { passed?: number; failed?: number; total?: number };
    created: number | null;
    commit: string | null;
    items: { name: string; outcome: string; duration: number }[];
  };
  eval: null | {
    extractor: string;
    golden_items: number;
    llm: string;
    enquiries: {
      items: number;
      template_accuracy: number;
      routing_accuracy: number;
      param_precision: number;
      param_recall: number;
      false_green: number;
      false_green_rate: number;
      confusion: Record<string, number>;
    };
    changes: { notes: number; lane_accuracy: number };
    evidence: { passages: number; check_accuracy: number; fabricated_accepted: number };
  };
  backtest: null | {
    data: string;
    jobs: number;
    mape_price: string;
    mape_hours: string;
    green_share: string;
    hours_bias_by_category: Record<string, string>;
  };
  guard_counts: Record<string, number>;
  guard_labels: Record<string, string>;
  guard_log: { kind: string; label: string; entity_id: string; at: string }[];
  traceability: { problem: string; feature: string; tests: string; metric: string }[];
  not_yet: string[];
};

export default function ProofPage() {
  const { data: p, error, reload } = useData<Proof>("/proof");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!p) return <PageSkeleton />;
  const s = p.tests.summary;
  return (
    <>
      <PageHeader
        title="Proof"
        sub="Tests, evaluation, backtest and guardrail events. Reports are written by make check."
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card>
          <CardTitle
            aside={
              p.tests.commit ? (
                <span className="num text-caption text-muted">commit {p.tests.commit}</span>
              ) : undefined
            }
          >
            Tests
          </CardTitle>
          {p.tests.items.length === 0 ? (
            <p className="text-body text-muted">No test report yet. Run make test.</p>
          ) : (
            <>
              <p className="num text-h1">
                {s.passed ?? 0}/{s.total ?? p.tests.items.length}
              </p>
              <p className="text-caption text-muted">
                passed{s.failed ? `, ${s.failed} failed` : ""}
                {p.tests.created
                  ? `, run ${stamp(new Date(p.tests.created * 1000).toISOString())}`
                  : ""}
              </p>
              <ul className="mt-3 max-h-72 space-y-1 overflow-y-auto text-caption">
                {p.tests.items.map((t) => (
                  <li key={t.name} className="flex justify-between gap-2">
                    <span className="truncate">{t.name.replace("tests/", "")}</span>
                    <Pill tone={t.outcome === "passed" ? "green" : "red"}>{t.outcome}</Pill>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Card>
        <Card>
          <CardTitle>Evaluation</CardTitle>
          {!p.eval ? (
            <p className="text-body text-muted">No eval report yet. Run make eval.</p>
          ) : (
            <dl className="space-y-1 text-body">
              <Pair k="Golden items" v={String(p.eval.golden_items)} />
              <Pair k="False greens" v={String(p.eval.enquiries.false_green)} strong />
              <Pair k="Routing accuracy" v={pct(p.eval.enquiries.routing_accuracy)} />
              <Pair k="Template accuracy" v={pct(p.eval.enquiries.template_accuracy)} />
              <Pair
                k="Parameter precision / recall"
                v={`${pct(p.eval.enquiries.param_precision)} / ${pct(p.eval.enquiries.param_recall)}`}
              />
              <Pair k="Change lanes" v={pct(p.eval.changes.lane_accuracy)} />
              <Pair k="Evidence check" v={pct(p.eval.evidence.check_accuracy)} />
              <p className="pt-2 text-caption text-muted">
                Extractor: {p.eval.extractor}. LLM: {p.eval.llm}. Same team wrote the golden set and
                the rules; see docs/EVAL.md.
              </p>
            </dl>
          )}
        </Card>
        <Card>
          <CardTitle>Backtest</CardTitle>
          {!p.backtest ? (
            <p className="text-body text-muted">No backtest yet. Run make backtest.</p>
          ) : (
            <dl className="space-y-1 text-body">
              <Pair k="Data" v={p.backtest.data} />
              <Pair k="Jobs" v={String(p.backtest.jobs)} />
              <Pair k="MAPE price" v={pct(p.backtest.mape_price)} />
              <Pair k="MAPE hours" v={pct(p.backtest.mape_hours)} />
              <Pair k="Would be green" v={pct(p.backtest.green_share)} />
              {Object.entries(p.backtest.hours_bias_by_category).map(([k, v]) => (
                <Pair key={k} k={`Hours bias, ${k}`} v={pct(v)} />
              ))}
              <p className="pt-2 text-caption text-muted">
                Seed history was generated with this engine, so price MAPE on seed data is circular.
                Only ShopfitCo data makes it meaningful.
              </p>
            </dl>
          )}
        </Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card>
          <CardTitle>Guardrail counters</CardTitle>
          <ul className="space-y-1 text-body">
            {Object.entries(p.guard_labels).map(([k, label]) => (
              <li key={k} className="flex justify-between gap-3">
                <span>{label}</span>
                <span className="num">{p.guard_counts[k] ?? 0}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="xl:col-span-2">
          <CardTitle>Guardrail log</CardTitle>
          {p.guard_log.length === 0 ? (
            <p className="text-body text-muted">No guardrail has fired yet.</p>
          ) : (
            <ul className="max-h-72 space-y-1 overflow-y-auto text-caption">
              {p.guard_log.map((g, i) => (
                <li key={i} className="flex flex-wrap items-center gap-2">
                  <GuardBadge>{g.label}</GuardBadge>
                  <span className="num">{g.entity_id}</span>
                  <span className="text-muted">{stamp(g.at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <Card className="mt-4 overflow-x-auto">
        <CardTitle>Traceability</CardTitle>
        <table className="w-full min-w-[860px] text-caption">
          <thead className="text-left text-muted">
            <tr>
              <th className="py-1 pr-3">ShopfitCo problem</th>
              <th className="py-1 pr-3">Feature</th>
              <th className="py-1 pr-3">Tests</th>
              <th className="py-1">Metric</th>
            </tr>
          </thead>
          <tbody>
            {p.traceability.map((r) => (
              <tr key={r.problem} className="border-t border-border align-top">
                <td className="py-2 pr-3 font-medium">{r.problem}</td>
                <td className="num py-2 pr-3">{r.feature.replaceAll("`", "")}</td>
                <td className="num py-2 pr-3">{r.tests}</td>
                <td className="py-2">{r.metric}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="mt-4">
        <CardTitle>What LiveQuote does not do yet</CardTitle>
        <ul className="list-disc space-y-1 pl-5 text-body">
          {p.not_yet.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      </Card>
    </>
  );
}

function Pair({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-3 ${strong ? "font-semibold" : ""}`}>
      <dt>{k}</dt>
      <dd className="num text-right">{v}</dd>
    </div>
  );
}
