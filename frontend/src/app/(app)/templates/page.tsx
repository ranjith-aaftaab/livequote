"use client";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { ClassPill, GuardBadge, SourceChip } from "@/components/signature";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/field";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";
import { eur, num, pct } from "@/lib/format";
import type { Item, Line, Template } from "@/lib/types";

type Calc = {
  item: Item;
  bom: {
    label: string;
    material_id: string | null;
    qty_net: string;
    waste_pct: string;
    qty: string;
    unit: string;
    module: string | null;
  }[];
  lines: Line[];
  totals: { net: string; vat: string; gross: string; margin_pct: string };
};

const DEFAULTS: Record<string, string> = {
  length: "1600",
  width: "800",
  height: "750",
  top_material: "oak",
  top_thickness: "27",
  base_type: "steel",
  finish: "hard_wax_oil",
};

export default function TemplatesPage() {
  const { data, error, reload } = useData<Template[]>("/templates");
  const [tid, setTid] = useState("table");
  const [params, setParams] = useState<Record<string, string>>(DEFAULTS);
  const [qty, setQty] = useState("1");
  const [calc, setCalc] = useState<Calc | null>(null);
  const t = useMemo(() => data?.find((x) => x.template_id === tid), [data, tid]);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data || !t) return <PageSkeleton />;
  const specs = { ...t.required, ...t.optional };

  async function run() {
    try {
      setCalc(
        await send<Calc>("POST", `/templates/${tid}/calculate`, {
          params,
          quantity: Number(qty) || 1,
        }),
      );
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Calculation refused.");
    }
  }

  return (
    <>
      <PageHeader
        title="Templates"
        sub="Parametric templates turn dimensions into a bill of materials. Rules, not prices: prices come from the catalogue."
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card>
          <CardTitle>Test calculator</CardTitle>
          <Label htmlFor="tpl">Template</Label>
          <Select
            id="tpl"
            value={tid}
            onChange={(e) => {
              setTid(e.target.value);
              setParams(e.target.value === "table" ? DEFAULTS : {});
              setCalc(null);
            }}
          >
            {data.map((x) => (
              <option key={x.template_id} value={x.template_id}>
                {x.name} ({x.template_id}@{x.formula_version})
              </option>
            ))}
          </Select>
          <div className="mt-3 space-y-2">
            {Object.entries(specs).map(([k, spec]) => (
              <div key={k}>
                <Label htmlFor={`p-${k}`}>
                  {k.replaceAll("_", " ")} {spec.unit ? `(${spec.unit})` : ""}{" "}
                  {k in t.required ? "" : "optional"}
                </Label>
                {spec.choices ? (
                  <Select
                    id={`p-${k}`}
                    value={params[k] ?? ""}
                    onChange={(e) => setParams({ ...params, [k]: e.target.value })}
                  >
                    <option value="">–</option>
                    {spec.choices.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </Select>
                ) : (
                  <Input
                    id={`p-${k}`}
                    value={params[k] ?? ""}
                    placeholder={spec.min && spec.max ? `${spec.min} to ${spec.max}` : ""}
                    onChange={(e) => setParams({ ...params, [k]: e.target.value })}
                  />
                )}
              </div>
            ))}
            <div>
              <Label htmlFor="qty">Quantity</Label>
              <Input id="qty" value={qty} onChange={(e) => setQty(e.target.value)} />
            </div>
          </div>
          <Button className="mt-3 w-full" variant="primary" onClick={() => void run()}>
            Calculate
          </Button>
          {t.manual_confirmation && (
            <p className="mt-3 text-caption text-muted">{t.manual_confirmation}</p>
          )}
        </Card>
        <div className="space-y-4 xl:col-span-2">
          {!calc ? (
            <Card>
              <p className="text-body text-muted">Enter dimensions and press Calculate.</p>
            </Card>
          ) : (
            <>
              <Card>
                <CardTitle aside={<ClassPill value={calc.item.item_class} />}>
                  Bill of materials
                </CardTitle>
                {calc.item.reasons.length > 0 && (
                  <div className="mb-3 flex flex-wrap gap-2">
                    {calc.item.reasons.map((r) => (
                      <GuardBadge key={r}>{r}</GuardBadge>
                    ))}
                    {calc.item.questions.map((q) => (
                      <span key={q} className="text-caption text-muted">
                        {q}
                      </span>
                    ))}
                  </div>
                )}
                <table className="w-full text-body">
                  <thead className="text-left text-caption text-muted">
                    <tr>
                      <th className="py-1">Part</th>
                      <th className="py-1">Material</th>
                      <th className="py-1 text-right">Net qty</th>
                      <th className="py-1 text-right">Waste</th>
                      <th className="py-1 text-right">Qty</th>
                    </tr>
                  </thead>
                  <tbody>
                    {calc.bom.map((b) => (
                      <tr key={b.label} className="border-t border-border">
                        <td className="py-1">
                          {b.label}
                          {b.module && (
                            <span className="ml-2 text-caption text-muted">module {b.module}</span>
                          )}
                        </td>
                        <td className="num py-1 text-caption">{b.material_id ?? "none"}</td>
                        <td className="num py-1 text-right">{num(b.qty_net)}</td>
                        <td className="num py-1 text-right">{pct(b.waste_pct)}</td>
                        <td className="num py-1 text-right">
                          {num(b.qty)} {b.unit}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
              <Card>
                <CardTitle aside={<span className="num">{eur(calc.totals.net)} net</span>}>
                  Priced lines
                </CardTitle>
                <ul className="divide-y divide-border">
                  {calc.lines.map((l) => (
                    <li
                      key={l.line_id}
                      className="flex items-center justify-between gap-3 py-2 text-body"
                    >
                      <span>{l.description}</span>
                      <span className="flex items-center gap-3">
                        <SourceChip line={l} />
                        <span className="num">{eur(l.total)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="num mt-2 text-caption text-muted">
                  VAT {eur(calc.totals.vat)} · gross {eur(calc.totals.gross)} · margin{" "}
                  {pct(calc.totals.margin_pct)}
                </p>
              </Card>
            </>
          )}
        </div>
      </div>
    </>
  );
}
