"use client";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { SourceChip } from "@/components/signature";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/field";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { API, send } from "@/lib/api";
import { eur, num, stamp } from "@/lib/format";
import type { Invoice, Line } from "@/lib/types";

export default function InvoicePage() {
  const { id } = useParams<{ id: string }>();
  const { data: inv, error, reload, setData } = useData<Invoice>(`/invoices/${id}`);
  const [reason, setReason] = useState("");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!inv) return <PageSkeleton />;
  const r = inv.reconciliation;

  async function edit(body: Record<string, string>) {
    try {
      setData(await send<Invoice>("PATCH", `/invoices/${id}`, body));
      return true;
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Refused.");
      return false;
    }
  }

  return (
    <>
      <PageHeader
        title={`Invoice ${inv.number}`}
        sub={`Service period ${inv.service_period}. Not legal advice; billability depends on the contract (VOB/B or BGB).`}
      />
      <div className="grid gap-4 xl:grid-cols-4">
        <Card className="overflow-x-auto p-0 xl:col-span-3">
          <table className="w-full min-w-[760px] text-body">
            <thead className="border-b border-border text-left text-caption text-muted">
              <tr>
                <th className="px-3 py-2">Pos.</th>
                <th className="px-3 py-2">Description</th>
                <th className="px-3 py-2 text-right">Qty</th>
                <th className="px-3 py-2 text-right">Unit price</th>
                <th className="px-3 py-2 text-right">Total</th>
                <th className="px-3 py-2">Source</th>
              </tr>
            </thead>
            <tbody>
              {inv.lines.map((ln) => (
                <InvoiceRow key={ln.line_id} line={ln} onEdit={edit} />
              ))}
              {inv.no_charge.map((nc) => (
                <tr key={nc.change_id} className="border-b border-border text-muted">
                  <td className="num px-3 py-2">{nc.change_id}</td>
                  <td className="px-3 py-2">
                    No charge: {nc.request} (included in position {nc.cites})
                  </td>
                  <td className="num px-3 py-2 text-right">1</td>
                  <td className="num px-3 py-2 text-right">{eur("0")}</td>
                  <td className="num px-3 py-2 text-right">{eur("0")}</td>
                  <td />
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <div className="space-y-4">
          <Card aria-live="polite">
            <CardTitle>Reconciliation</CardTitle>
            <dl className="num space-y-1 text-body">
              <Pair k="Frozen baseline" v={eur(r.baseline_net)} />
              <Pair k="Signed changes" v={eur(r.approved_deltas)} />
              <Pair k="Expected net" v={eur(r.expected_net)} />
              <Pair k="Invoice net" v={eur(r.invoice_net)} />
              <Pair k="Difference" v={eur(r.difference)} strong />
            </dl>
            <p className={`mt-2 text-caption ${r.passes ? "text-success" : "text-danger"}`}>
              {r.difference === "0.00"
                ? "Reconciles to the cent."
                : r.passes
                  ? `Deviation explained: ${r.reason}`
                  : "Deviation needs a reason before export."}
            </p>
            {r.difference !== "0.00" && (
              <div className="mt-2 flex gap-2">
                <Input
                  aria-label="Deviation reason"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Reason for the difference"
                />
                <Button
                  size="sm"
                  disabled={!reason.trim()}
                  onClick={() => void edit({ op: "set_reason", reason })}
                >
                  Save
                </Button>
              </div>
            )}
          </Card>
          <Card>
            <CardTitle>Totals</CardTitle>
            <dl className="num space-y-1 text-body">
              <Pair k="Net" v={eur(inv.totals.net)} />
              <Pair k="VAT 19 %" v={eur(inv.totals.vat)} />
              <Pair k="Gross" v={eur(inv.totals.gross)} />
              <Pair k="Less deposit" v={eur(inv.totals.deposit)} />
              <Pair k="Amount due" v={eur(inv.totals.due)} strong />
            </dl>
            <div className="mt-3 flex flex-col gap-2">
              <a
                href={r.passes ? `${API}/invoices/${id}/pdf` : undefined}
                target="_blank"
                rel="noreferrer"
                aria-disabled={!r.passes}
              >
                <Button variant="primary" className="w-full" disabled={!r.passes}>
                  Download PDF
                </Button>
              </a>
              <a
                href={r.passes ? `${API}/invoices/${id}/csv` : undefined}
                aria-disabled={!r.passes}
              >
                <Button className="w-full" disabled={!r.passes}>
                  Download CSV
                </Button>
              </a>
            </div>
          </Card>
          <Card>
            <CardTitle>Signed changes</CardTitle>
            {inv.approved_changes.length === 0 ? (
              <p className="text-caption text-muted">None.</p>
            ) : (
              <ul className="space-y-2 text-caption">
                {inv.approved_changes.map((c) => (
                  <li key={c.change_id}>
                    <span className="num">{c.change_id}</span> {c.request} ·{" "}
                    <span className="num">{eur(c.delta)}</span>
                    <br />
                    <span className="text-muted">
                      {c.approved_by.replace("customer:", "")} · {stamp(c.approved_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card>
            <CardTitle>Edit log</CardTitle>
            {inv.overrides.length === 0 ? (
              <p className="text-caption text-muted">No edits.</p>
            ) : (
              <ul className="space-y-1 text-caption">
                {inv.overrides.map((o, i) => (
                  <li key={i}>
                    {o.line_id} {o.field}: {o.original} → {o.new}, &ldquo;{o.reason}&rdquo;
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

function Pair({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-3 ${strong ? "font-semibold" : ""}`}>
      <dt className="font-sans">{k}</dt>
      <dd>{v}</dd>
    </div>
  );
}

function InvoiceRow({
  line,
  onEdit,
}: {
  line: Line;
  onEdit: (b: Record<string, string>) => Promise<boolean>;
}) {
  const [qty, setQty] = useState(line.qty);
  const [reason, setReason] = useState("");
  const dirty = qty !== line.qty;
  return (
    <>
      <tr className="border-b border-border">
        <td className="num px-3 py-2 text-caption">{line.line_id}</td>
        <td className="px-3 py-2">{line.description}</td>
        <td className="px-3 py-2 text-right">
          <input
            aria-label={`Quantity ${line.line_id}`}
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            className="num w-20 rounded-input border border-border bg-surface px-2 py-1 text-right"
          />
        </td>
        <td className="num px-3 py-2 text-right">{eur(line.unit_price)}</td>
        <td className="num px-3 py-2 text-right">{eur(line.total)}</td>
        <td className="px-3 py-2">
          <SourceChip line={line} />
        </td>
      </tr>
      {dirty && (
        <tr className="border-b border-border bg-canvas">
          <td />
          <td colSpan={5} className="px-3 py-2">
            <div className="flex flex-wrap gap-2">
              <Input
                aria-label="Reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder={`Reason for ${num(line.qty)} → ${qty}`}
                className="max-w-md"
              />
              <Button
                size="sm"
                variant="primary"
                disabled={!reason.trim()}
                onClick={async () => {
                  if (await onEdit({ op: "set_qty", line_id: line.line_id, value: qty, reason }))
                    setReason("");
                }}
              >
                Save
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setQty(line.qty)}>
                Cancel
              </Button>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
