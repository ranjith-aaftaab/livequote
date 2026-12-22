"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Drawer } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/field";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { API, get, send } from "@/lib/api";
import { day, eur, stamp } from "@/lib/format";
import type { Material } from "@/lib/types";

type History = { old: string; new: string; source: string; user: string; at: string }[];
type Preview = { material_id: string; name: string; old: string; new: string }[];

function MaterialsInner() {
  const params = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [category, setCategory] = useState("");
  const [stale, setStale] = useState(params.get("stale") === "1");
  const path = `/materials?q=${encodeURIComponent(q)}&category=${category}&stale=${stale}`;
  const { data, error, reload } = useData<Material[]>(path);
  const { data: all } = useData<Material[]>("/materials");
  const [editing, setEditing] = useState<Material | null>(null);
  const [history, setHistory] = useState<History>([]);
  const [price, setPrice] = useState("");
  const [source, setSource] = useState("");
  const [bulk, setBulk] = useState({ category: "solid_timber", percent: "4" });
  const [preview, setPreview] = useState<Preview | null>(null);
  const [csv, setCsv] = useState("");
  const categories = [...new Set((all ?? []).map((m) => m.category))].sort();
  if (error) return <ErrorState message={error} onRetry={reload} />;

  async function open(m: Material) {
    setEditing(m);
    setPrice(m.price_net);
    setSource("");
    setHistory(await get<History>(`/materials/${m.material_id}/history`));
  }

  return (
    <>
      <PageHeader
        title="Materials"
        sub={`${all?.length ?? "–"} materials. Prices are indicative until verified (make verify-prices lists the ones to check).`}
        aside={
          <a href={`${API}/materials-export.csv`}>
            <Button>Export CSV</Button>
          </a>
        }
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div>
          <Label htmlFor="q">Search</Label>
          <Input id="q" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
        </div>
        <div>
          <Label htmlFor="cat">Category</Label>
          <Select id="cat" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All</option>
            {categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
        </div>
        <label className="flex min-h-[40px] items-center gap-2 text-body">
          <input type="checkbox" checked={stale} onChange={(e) => setStale(e.target.checked)} />{" "}
          Older than 180 days
        </label>
      </div>
      {!data ? (
        <PageSkeleton />
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full min-w-[900px] text-body">
            <thead className="border-b border-border text-left text-caption text-muted">
              <tr>
                <th className="px-3 py-2">ID</th>
                <th className="px-3 py-2">Material</th>
                <th className="px-3 py-2">Supplier</th>
                <th className="px-3 py-2 text-right">Price net</th>
                <th className="px-3 py-2 text-right">Per unit</th>
                <th className="px-3 py-2">Price date</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {data.map((m) => (
                <tr key={m.material_id} className="border-b border-border last:border-0">
                  <td className="num px-3 py-2 text-caption">{m.material_id}</td>
                  <td className="px-3 py-2">
                    {m.name_en}
                    {!m.verified && <Pill className="ml-2">indicative</Pill>}
                  </td>
                  <td className="px-3 py-2 text-caption text-muted">{m.supplier}</td>
                  <td className="num px-3 py-2 text-right">{eur(m.price_net)}</td>
                  <td className="num px-3 py-2 text-right">
                    {eur(m.unit_cost)} / {m.unit}
                  </td>
                  <td className="px-3 py-2">
                    {day(m.price_date)} {m.stale && <Pill tone="red">older than 180 days</Pill>}
                  </td>
                  <td className="px-3 py-2">
                    <Button size="sm" onClick={() => void open(m)}>
                      Edit
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Bulk change</CardTitle>
          <div className="flex flex-wrap items-end gap-2">
            <Select
              aria-label="Category"
              value={bulk.category}
              onChange={(e) => setBulk({ ...bulk, category: e.target.value })}
              className="w-48"
            >
              {categories.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </Select>
            <Input
              aria-label="Percent"
              value={bulk.percent}
              onChange={(e) => setBulk({ ...bulk, percent: e.target.value })}
              className="w-24"
            />
            <span className="text-body">%</span>
            <Button
              onClick={async () =>
                setPreview(
                  await send<Preview>("POST", "/materials/bulk", { ...bulk, apply: false }).catch(
                    (e: Error) => {
                      toast.error(e.message);
                      return null;
                    },
                  ),
                )
              }
            >
              Preview
            </Button>
          </div>
          {preview && (
            <>
              <ul className="num mt-3 max-h-48 overflow-y-auto text-caption">
                {preview.map((p) => (
                  <li key={p.material_id} className="flex justify-between gap-3">
                    <span className="font-sans">{p.name}</span>
                    <span>
                      {eur(p.old)} → {eur(p.new)}
                    </span>
                  </li>
                ))}
              </ul>
              <Button
                className="mt-3"
                variant="primary"
                onClick={async () => {
                  await send("POST", "/materials/bulk", { ...bulk, apply: true });
                  setPreview(null);
                  toast(`${preview.length} prices updated with history.`);
                  await reload();
                }}
              >
                Confirm {preview.length} changes
              </Button>
            </>
          )}
        </Card>
        <Card>
          <CardTitle>CSV import</CardTitle>
          <input
            type="file"
            accept=".csv"
            aria-label="CSV file"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) setCsv(await f.text());
            }}
            className="text-body"
          />
          <Textarea
            aria-label="CSV content"
            value={csv}
            onChange={(e) => setCsv(e.target.value)}
            className="mt-2 min-h-[80px]"
            placeholder="or paste CSV with the export's columns"
          />
          <Button
            className="mt-2"
            disabled={!csv}
            onClick={async () => {
              try {
                const r = await send<{ created: number; updated: number }>(
                  "POST",
                  "/materials/import",
                  { csv },
                );
                toast(`${r.created} created, ${r.updated} updated.`);
                await reload();
              } catch (e) {
                toast.error(e instanceof Error ? e.message : "Import failed.");
              }
            }}
          >
            Import
          </Button>
        </Card>
      </div>
      <Drawer
        open={editing !== null}
        onOpenChange={(v) => !v && setEditing(null)}
        title={editing?.name_en ?? ""}
      >
        {editing && (
          <div className="space-y-3">
            <p className="text-caption text-muted">
              {editing.price_source} · per {editing.pack_size} {editing.unit}
            </p>
            <div>
              <Label htmlFor="price">New net price (EUR)</Label>
              <Input id="price" value={price} onChange={(e) => setPrice(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="src">Source of the new price</Label>
              <Input
                id="src"
                value={source}
                onChange={(e) => setSource(e.target.value)}
                placeholder="supplier list, shop page, invoice"
              />
            </div>
            <Button
              variant="primary"
              disabled={!source.trim()}
              onClick={async () => {
                try {
                  await send("PATCH", `/materials/${editing.material_id}`, {
                    price_net: price,
                    source,
                  });
                  toast("Price saved. Open drafts keep their prices until repriced.");
                  setEditing(null);
                  await reload();
                } catch (e) {
                  toast.error(e instanceof Error ? e.message : "Refused.");
                }
              }}
            >
              Save price
            </Button>
            <h3 className="pt-3 font-semibold">History</h3>
            {history.length === 0 ? (
              <p className="text-caption text-muted">No changes since seeding.</p>
            ) : (
              <ul className="space-y-1 text-caption">
                {history.map((h, i) => (
                  <li key={i}>
                    <span className="num">
                      {eur(h.old)} → {eur(h.new)}
                    </span>{" "}
                    by {h.user}, {h.source}, {stamp(h.at)}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </Drawer>
    </>
  );
}

export default function MaterialsPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <MaterialsInner />
    </Suspense>
  );
}
