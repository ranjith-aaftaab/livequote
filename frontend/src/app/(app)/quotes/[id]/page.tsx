"use client";
import { Trash2 } from "lucide-react";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import {
  ClassPill,
  GuardBadge,
  HiddenCostCard,
  SourceChip,
  Timeline,
} from "@/components/signature";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Drawer } from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/field";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { API, get, send } from "@/lib/api";
import { day, duration, eur, num, pct, stamp } from "@/lib/format";
import type { Item, Line, Material, Quote } from "@/lib/types";

type Edit = Record<string, string | undefined>;

export default function QuoteEditor() {
  const { id } = useParams<{ id: string }>();
  const { data: q, error, reload, setData } = useData<Quote>(`/quotes/${id}`);
  const [selected, setSelected] = useState<Line | null>(null);
  const [preview, setPreview] = useState(false);
  const [busy, setBusy] = useState(false);

  const groups = useMemo(() => {
    if (!q) return [];
    const byRef = new Map<string, Line[]>();
    for (const ln of q.lines) byRef.set(ln.item_ref, [...(byRef.get(ln.item_ref) ?? []), ln]);
    for (const it of q.items) if (!byRef.has(it.item_ref)) byRef.set(it.item_ref, []);
    const open = new Set(q.open_items);
    return [...byRef.entries()]
      .map(([ref, lines]) => ({
        ref,
        lines,
        item: q.items.find((i) => i.item_ref === ref),
        open: open.has(ref),
      }))
      .sort((a, b) => Number(b.open) - Number(a.open));
  }, [q]);

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!q) return <PageSkeleton />;
  const draft = q.status === "draft";

  async function edit(body: Edit): Promise<boolean> {
    try {
      setData(await send<Quote>("PATCH", `/quotes/${id}`, body));
      return true;
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "The edit was refused.");
      return false;
    }
  }

  async function act(path: string, done: string) {
    setBusy(true);
    try {
      setData(await send<Quote>("POST", path));
      toast(done);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Refused.");
    } finally {
      setBusy(false);
    }
  }

  const reached = q.status === "accepted" ? 3 : 2;
  return (
    <>
      <PageHeader
        title={`${q.id} · ${q.title}`}
        sub={
          q.seconds_to_precise !== null
            ? `Precise quote ready in ${duration(q.seconds_to_precise)}.`
            : `${q.lines.length} lines priced from ${new Set(q.lines.map((l) => l.source?.ref)).size} price sources. ${q.open_items.length} items open.`
        }
        aside={<Timeline reached={reached} />}
      />
      <div className="grid gap-4 xl:grid-cols-4">
        <div className="space-y-4 xl:col-span-3">
          {q.open_items.length > 0 && (
            <div
              role="status"
              className="rounded-card border border-amber/60 bg-amber/10 p-3 text-body"
            >
              {q.open_items.length} {q.open_items.length === 1 ? "item" : "items"} open. Sending
              stays disabled until a person resolves them.
            </div>
          )}
          <Card className="overflow-x-auto p-0">
            <table className="w-full min-w-[900px] text-body">
              <thead className="border-b border-border text-left text-caption text-muted">
                <tr>
                  <th className="px-3 py-2">Pos.</th>
                  <th className="px-3 py-2">Description</th>
                  <th className="px-3 py-2 text-right">Qty</th>
                  <th className="px-3 py-2">Unit</th>
                  <th className="px-3 py-2 text-right">Unit price</th>
                  <th className="px-3 py-2 text-right">Total</th>
                  <th className="px-3 py-2">Source</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              {groups.map((g) => (
                <tbody key={g.ref} className={g.open ? "bg-amber/5" : ""}>
                  <tr className="border-b border-border bg-canvas/60">
                    <td colSpan={8} className="px-3 py-2">
                      <ItemHeader
                        item={g.item}
                        refId={g.ref}
                        open={g.open}
                        resolved={q.resolved[g.ref]?.reason}
                      />
                    </td>
                  </tr>
                  {g.lines.map((ln) => (
                    <LineRow
                      key={ln.line_id}
                      line={ln}
                      draft={draft}
                      threshold={Number(q.override_reason_threshold)}
                      onEdit={edit}
                      onSelect={() => setSelected(ln)}
                    />
                  ))}
                  {draft && g.open && <ResolvePanel itemRef={g.ref} onEdit={edit} />}
                </tbody>
              ))}
            </table>
          </Card>
          {draft && <AddLine onEdit={edit} />}
        </div>

        <div className="space-y-4">
          <Card aria-live="polite">
            <CardTitle>Totals</CardTitle>
            <dl className="num space-y-1 text-body">
              <Row k="Net" v={eur(q.totals.net)} />
              <Row k={`VAT ${pct(q.totals.vat_rate)}`} v={eur(q.totals.vat)} />
              <Row k="Gross" v={eur(q.totals.gross)} strong />
              <Row k="Margin" v={pct(q.totals.margin_pct)} />
            </dl>
            {q.totals.below_margin_warning && (
              <p className="mt-2 text-caption text-danger">Margin below the warning level.</p>
            )}
            <p className="mt-2 text-caption text-muted">Computed by the backend on every edit.</p>
          </Card>
          {draft &&
            q.suggestions.map((s) => (
              <HiddenCostCard
                key={s.key}
                title={s.title}
                detail={s.detail}
                amount={s.lines.reduce((a, l) => a + Number(l.total), 0).toFixed(2)}
                onAdd={() => void edit({ op: "add_suggestion", key: s.key })}
                onDismiss={() => void edit({ op: "dismiss_suggestion", key: s.key })}
              />
            ))}
          <Card>
            <CardTitle>Approval</CardTitle>
            {q.blockers.length > 0 && (
              <ul className="mb-3 space-y-1">
                {q.blockers.slice(0, 5).map((b) => (
                  <li key={b}>
                    <GuardBadge>{b}</GuardBadge>
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-col gap-2">
              <Button onClick={() => setPreview(true)}>PDF preview</Button>
              {draft && (
                <Button
                  variant="primary"
                  disabled={!q.sendable || busy}
                  onClick={() => void act(`/quotes/${id}/approve`, "Version frozen.")}
                >
                  Approve and freeze
                </Button>
              )}
              {q.status === "approved" && (
                <Button
                  variant="primary"
                  disabled={busy}
                  onClick={() =>
                    void act(`/quotes/${id}/send`, "Sent. Follow-ups drafted for approval.")
                  }
                >
                  Send to customer
                </Button>
              )}
              {q.public_token && (
                <a
                  className="text-caption text-info underline"
                  href={`/quote/${q.public_token}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  Customer link
                </a>
              )}
            </div>
          </Card>
          <Followups q={q} onDone={reload} />
          <Card>
            <CardTitle>Versions</CardTitle>
            {q.versions.length === 0 ? (
              <p className="text-caption text-muted">Draft, not frozen.</p>
            ) : (
              <ul className="space-y-1 text-caption">
                {q.versions.map((v) => (
                  <li key={v.version} className="flex justify-between gap-2">
                    <span>
                      v{v.version} {v.note}
                    </span>
                    <span className="num">{eur(v.net)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card>
            <CardTitle>Audit log</CardTitle>
            {q.overrides.length === 0 ? (
              <p className="text-caption text-muted">No edits yet.</p>
            ) : (
              <ul className="max-h-64 space-y-2 overflow-y-auto text-caption">
                {[...q.overrides].reverse().map((o, i) => (
                  <li key={i}>
                    <span className="num">{o.line_id}</span> {o.field}:{" "}
                    <span className="num">{o.original || "–"}</span> →{" "}
                    <span className="num">{o.new}</span> by {o.user}
                    {o.reason ? `, "${o.reason}"` : ""}{" "}
                    <span className="text-muted">{stamp(o.at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      <Drawer
        open={selected !== null}
        onOpenChange={(v) => !v && setSelected(null)}
        title={`Calculation ${selected?.line_id ?? ""}`}
      >
        {selected && (
          <div className="space-y-3 text-body">
            <p className="font-medium">{selected.description}</p>
            <p className="num whitespace-pre-wrap rounded-input bg-canvas p-3 text-caption">
              {selected.calculation}
            </p>
            <p>Source: {selected.source?.label ?? "none (sending blocked)"}</p>
            {selected.source?.template_ref && <p>Template: {selected.source.template_ref}</p>}
            <p className="num">
              {num(selected.qty)} {selected.unit} × {eur(selected.unit_price)} ={" "}
              {eur(selected.total)}
            </p>
          </div>
        )}
      </Drawer>
      <Drawer open={preview} onOpenChange={setPreview} title="Quotation PDF">
        <iframe
          title="Quotation PDF"
          src={`${API}/quotes/${id}/pdf`}
          className="h-[75vh] w-full rounded-input border border-border"
        />
      </Drawer>
    </>
  );
}

function Row({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between ${strong ? "font-semibold" : ""}`}>
      <dt className="font-sans">{k}</dt>
      <dd>{v}</dd>
    </div>
  );
}

function ItemHeader({
  item,
  refId,
  open,
  resolved,
}: {
  item?: Item;
  refId: string;
  open: boolean;
  resolved?: string;
}) {
  const special: Record<string, string> = { S: "Workshop setup", R: "Risk allowance" };
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="num font-semibold">{refId}</span>
      <span className="font-medium">{item?.title ?? special[refId] ?? "Additional position"}</span>
      {item && (
        <ClassPill value={item.item_class} resolved={!open && item.item_class === "YELLOW"} />
      )}
      {open && item?.reasons.map((r) => <GuardBadge key={r}>{r}</GuardBadge>)}
      {resolved && <span className="text-caption text-muted">resolved: {resolved}</span>}
      {open &&
        item?.questions.map((qq) => (
          <span key={qq} className="text-caption text-muted">
            {qq}
          </span>
        ))}
    </div>
  );
}

function LineRow({
  line,
  draft,
  threshold,
  onEdit,
  onSelect,
}: {
  line: Line;
  draft: boolean;
  threshold: number;
  onEdit: (b: Edit) => Promise<boolean>;
  onSelect: () => void;
}) {
  const [qty, setQty] = useState(line.qty);
  const [price, setPrice] = useState(line.unit_price);
  const [reason, setReason] = useState("");
  const priceChange =
    Math.abs(Number(price) - Number(line.unit_price)) / (Number(line.unit_price) || 1);
  const needsReason = priceChange > threshold;
  const dirty = qty !== line.qty || price !== line.unit_price;

  async function save() {
    if (
      price !== line.unit_price &&
      !(await onEdit({ op: "set_price", line_id: line.line_id, value: price, reason }))
    )
      return;
    if (qty !== line.qty)
      await onEdit({ op: "set_qty", line_id: line.line_id, value: qty, reason });
    setReason("");
  }

  return (
    <>
      <tr className={`border-b border-border ${!line.sourced ? "bg-danger/5" : ""}`}>
        <td className="num px-3 py-2 text-caption">
          <button type="button" onClick={onSelect} className="underline-offset-2 hover:underline">
            {line.line_id}
          </button>
        </td>
        <td className="px-3 py-2">
          {line.description}
          {line.source?.kind === "manual" && (
            <span className="ml-2 text-caption text-info">manual</span>
          )}
        </td>
        <td className="px-3 py-2 text-right">
          {draft ? (
            <input
              aria-label={`Quantity ${line.line_id}`}
              value={qty}
              onChange={(e) => setQty(e.target.value)}
              className="num w-20 rounded-input border border-border bg-surface px-2 py-1 text-right"
            />
          ) : (
            <span className="num">{num(line.qty)}</span>
          )}
        </td>
        <td className="px-3 py-2 text-caption">{line.unit}</td>
        <td className="px-3 py-2 text-right">
          {draft ? (
            <input
              aria-label={`Unit price ${line.line_id}`}
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              className="num w-24 rounded-input border border-border bg-surface px-2 py-1 text-right"
            />
          ) : (
            <span className="num">{eur(line.unit_price)}</span>
          )}
        </td>
        <td className="num px-3 py-2 text-right">{eur(line.total)}</td>
        <td className="px-3 py-2">
          <SourceChip line={line} />
        </td>
        <td className="px-3 py-2">
          {draft && (
            <button
              type="button"
              aria-label={`Remove ${line.line_id}`}
              className="rounded-input p-1 text-muted hover:text-danger"
              onClick={() => {
                const r = window.prompt("Reason for removing this line");
                if (r) void onEdit({ op: "remove_line", line_id: line.line_id, reason: r });
              }}
            >
              <Trash2 size={15} />
            </button>
          )}
        </td>
      </tr>
      {draft && dirty && (
        <tr className="border-b border-border bg-canvas">
          <td />
          <td colSpan={6} className="px-3 py-2">
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder={
                  needsReason ? "Reason (required for this price change)" : "Reason (optional)"
                }
                className="max-w-md"
                aria-label="Reason"
              />
              <Button
                size="sm"
                variant="primary"
                disabled={needsReason && !reason.trim()}
                onClick={() => void save()}
              >
                Save
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setQty(line.qty);
                  setPrice(line.unit_price);
                }}
              >
                Cancel
              </Button>
            </div>
          </td>
          <td />
        </tr>
      )}
    </>
  );
}

function ResolvePanel({
  itemRef,
  onEdit,
}: {
  itemRef: string;
  onEdit: (b: Edit) => Promise<boolean>;
}) {
  const [m, setM] = useState({ description: "", qty: "1", unit: "pc", unit_price: "", reason: "" });
  const [note, setNote] = useState("");
  return (
    <tr className="border-b border-border">
      <td />
      <td colSpan={7} className="px-3 py-3">
        <div role="group" aria-label={`Complete item ${itemRef}`} className="space-y-3">
          <p className="text-caption font-medium">
            Complete this item: add a manual line or a catalogue material, then resolve it with a
            note.
          </p>
          <div className="grid gap-2 sm:grid-cols-6">
            <Input
              aria-label="Description"
              placeholder="Description"
              value={m.description}
              onChange={(e) => setM({ ...m, description: e.target.value })}
              className="sm:col-span-2"
            />
            <Input
              aria-label="Quantity"
              placeholder="Qty"
              value={m.qty}
              onChange={(e) => setM({ ...m, qty: e.target.value })}
            />
            <Input
              aria-label="Unit"
              placeholder="Unit"
              value={m.unit}
              onChange={(e) => setM({ ...m, unit: e.target.value })}
            />
            <Input
              aria-label="Unit price net"
              placeholder="Unit price"
              value={m.unit_price}
              onChange={(e) => setM({ ...m, unit_price: e.target.value })}
            />
            <Input
              aria-label="Reason"
              placeholder="Reason"
              value={m.reason}
              onChange={(e) => setM({ ...m, reason: e.target.value })}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              disabled={!m.description || !m.unit_price || !m.reason}
              onClick={async () => {
                if (await onEdit({ op: "add_manual", item_ref: itemRef, ...m }))
                  setM({ description: "", qty: "1", unit: "pc", unit_price: "", reason: "" });
              }}
            >
              Add manual line
            </Button>
            <CataloguePicker
              onPick={(material_id, qty) =>
                void onEdit({
                  op: "add_catalogue",
                  item_ref: itemRef,
                  material_id,
                  qty,
                  reason: "picked from catalogue",
                })
              }
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Input
              aria-label="Resolution note"
              placeholder="Resolution note, for example: glass size confirmed with glazier"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="max-w-md"
            />
            <Button
              size="sm"
              variant="primary"
              disabled={!note.trim()}
              onClick={() => void onEdit({ op: "resolve_item", item_ref: itemRef, reason: note })}
            >
              Resolve item
            </Button>
          </div>
        </div>
      </td>
    </tr>
  );
}

function CataloguePicker({ onPick }: { onPick: (id: string, qty: string) => void }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Material[]>([]);
  const [qty, setQty] = useState("1");
  return (
    <div className="relative flex gap-2">
      <Input
        aria-label="Search catalogue"
        placeholder="Search catalogue"
        value={q}
        onChange={async (e) => {
          setQ(e.target.value);
          setHits(
            e.target.value.length > 1
              ? (await get<Material[]>(`/materials?q=${encodeURIComponent(e.target.value)}`)).slice(
                  0,
                  8,
                )
              : [],
          );
        }}
        className="w-56"
      />
      <Input
        aria-label="Catalogue quantity"
        value={qty}
        onChange={(e) => setQty(e.target.value)}
        className="w-20"
      />
      {hits.length > 0 && (
        <ul className="absolute left-0 top-11 z-10 w-96 rounded-input border border-border bg-surface shadow-soft">
          {hits.map((h) => (
            <li key={h.material_id}>
              <button
                type="button"
                className="flex w-full justify-between gap-2 px-3 py-2 text-left text-caption hover:bg-canvas"
                onClick={() => {
                  onPick(h.material_id, qty);
                  setHits([]);
                  setQ("");
                }}
              >
                <span>{h.name_en}</span>
                <span className="num">
                  {eur(h.unit_cost)} / {h.unit}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function AddLine({ onEdit }: { onEdit: (b: Edit) => Promise<boolean> }) {
  const [m, setM] = useState({ description: "", qty: "1", unit: "pc", unit_price: "", reason: "" });
  return (
    <Card>
      <CardTitle>Add a position</CardTitle>
      <div className="grid gap-2 sm:grid-cols-6">
        <div className="sm:col-span-2">
          <Label>Description</Label>
          <Input
            value={m.description}
            onChange={(e) => setM({ ...m, description: e.target.value })}
          />
        </div>
        <div>
          <Label htmlFor="add-qty">Qty</Label>
          <Input id="add-qty" value={m.qty} onChange={(e) => setM({ ...m, qty: e.target.value })} />
        </div>
        <div>
          <Label htmlFor="add-unit">Unit</Label>
          <Input
            id="add-unit"
            value={m.unit}
            onChange={(e) => setM({ ...m, unit: e.target.value })}
          />
        </div>
        <div>
          <Label>Unit price net</Label>
          <Input
            value={m.unit_price}
            onChange={(e) => setM({ ...m, unit_price: e.target.value })}
          />
        </div>
        <div>
          <Label htmlFor="add-reason">Reason</Label>
          <Input
            id="add-reason"
            value={m.reason}
            onChange={(e) => setM({ ...m, reason: e.target.value })}
          />
        </div>
      </div>
      <Button
        className="mt-3"
        disabled={!m.description || !m.unit_price || !m.reason}
        onClick={async () => {
          if (await onEdit({ op: "add_manual", ...m }))
            setM({ description: "", qty: "1", unit: "pc", unit_price: "", reason: "" });
        }}
      >
        Add manual position
      </Button>
    </Card>
  );
}

function Followups({ q, onDone }: { q: Quote; onDone: () => void }) {
  if (q.followups.length === 0) return null;
  return (
    <Card>
      <CardTitle>Follow-ups</CardTitle>
      <ul className="space-y-3 text-caption">
        {q.followups.map((f) => (
          <li key={f.id}>
            <p className="font-medium">
              {f.label} · due {day(f.due)}
            </p>
            <p className="text-muted">{f.text}</p>
            {f.approved ? (
              <Pill tone="green">approved</Pill>
            ) : (
              <Button
                size="sm"
                className="mt-1"
                onClick={async () => {
                  await send("POST", `/followups/${f.id}/approve`);
                  onDone();
                }}
              >
                Approve
              </Button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
