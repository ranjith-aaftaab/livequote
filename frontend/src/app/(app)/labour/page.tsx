"use client";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/field";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";
import { eur } from "@/lib/format";

type Rate = { rate_id: string; role: string; rate_per_hour_net: string };
type Settings = Record<string, unknown> & { waste_by_class: Record<string, string> };
type Impact = {
  quote_id: string;
  title: string;
  current: string;
  repriced: string;
  difference: string;
}[];

const POLICY_FIELDS: [string, string][] = [
  ["overhead_surcharge", "Overhead surcharge"],
  ["risk_profit_surcharge", "Risk and profit surcharge"],
  ["min_margin_warning", "Minimum margin warning"],
  ["min_project_value", "Minimum project value (EUR)"],
  ["deposit_percent", "Deposit"],
  ["revision_allowance", "Revision allowance"],
  ["revision_pause_threshold", "Revision pause threshold"],
  ["override_reason_threshold", "Reason required above price change of"],
  ["confidence_threshold", "Confidence needed for green"],
  ["vat_rate", "VAT rate"],
];

export default function LabourPage() {
  const { data: rates, error, reload } = useData<Rate[]>("/labour-rates");
  const { data: settings, reload: reloadSettings } = useData<Settings>("/settings");
  const [r, setR] = useState<Record<string, string>>({});
  const [s, setS] = useState<Record<string, string>>({});
  const [w, setW] = useState<Record<string, string>>({});
  const [impact, setImpact] = useState<Impact | null>(null);

  useEffect(() => {
    if (rates) setR(Object.fromEntries(rates.map((x) => [x.rate_id, x.rate_per_hour_net])));
  }, [rates]);
  useEffect(() => {
    if (settings) {
      setS(Object.fromEntries(POLICY_FIELDS.map(([k]) => [k, String(settings[k])])));
      setW(settings.waste_by_class);
    }
  }, [settings]);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!rates || !settings) return <PageSkeleton />;

  const body = () => ({ settings: { ...s, waste_by_class: w }, labour: r });
  return (
    <>
      <PageHeader
        title="Labour and policies"
        sub="Preview shows how open drafts would change. Frozen versions never change."
      />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardTitle>Hourly rates (internal cost, net)</CardTitle>
          {rates.map((x) => (
            <div key={x.rate_id} className="mb-2 flex items-center justify-between gap-3">
              <Label htmlFor={x.rate_id}>{x.role.replaceAll("_", " ")}</Label>
              <Input
                id={x.rate_id}
                value={r[x.rate_id] ?? ""}
                onChange={(e) => setR({ ...r, [x.rate_id]: e.target.value })}
                className="num w-24 text-right"
              />
            </div>
          ))}
        </Card>
        <Card>
          <CardTitle>Policies</CardTitle>
          {POLICY_FIELDS.map(([k, label]) => (
            <div key={k} className="mb-2 flex items-center justify-between gap-3">
              <Label htmlFor={k}>{label}</Label>
              <Input
                id={k}
                value={s[k] ?? ""}
                onChange={(e) => setS({ ...s, [k]: e.target.value })}
                className="num w-24 text-right"
              />
            </div>
          ))}
          <p className="mb-2 mt-4 text-caption font-medium">Waste by class</p>
          {Object.keys(w).map((k) => (
            <div key={k} className="mb-2 flex items-center justify-between gap-3">
              <Label htmlFor={`w-${k}`}>{k.replace("_", " ")}</Label>
              <Input
                id={`w-${k}`}
                value={w[k] ?? ""}
                onChange={(e) => setW({ ...w, [k]: e.target.value })}
                className="num w-24 text-right"
              />
            </div>
          ))}
        </Card>
        <Card>
          <CardTitle>Impact before saving</CardTitle>
          <div className="flex gap-2">
            <Button
              onClick={async () => {
                try {
                  setImpact(await send<Impact>("POST", "/settings/preview", body()));
                } catch (e) {
                  toast.error(e instanceof Error ? e.message : "Invalid values.");
                }
              }}
            >
              Preview impact
            </Button>
            <Button
              variant="primary"
              onClick={async () => {
                try {
                  await send("PATCH", "/settings", body());
                  toast("Saved with history.");
                  await reload();
                  await reloadSettings();
                } catch (e) {
                  toast.error(e instanceof Error ? e.message : "Invalid values.");
                }
              }}
            >
              Save
            </Button>
          </div>
          {impact && (
            <ul className="mt-3 space-y-2 text-caption" aria-live="polite">
              {impact.length === 0 && <li className="text-muted">No open drafts.</li>}
              {impact.map((i) => (
                <li key={i.quote_id}>
                  {i.quote_id} {i.title}: this quote would change by{" "}
                  <span className="num">
                    {Number(i.difference) >= 0 ? "+" : ""}
                    {eur(i.difference)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
