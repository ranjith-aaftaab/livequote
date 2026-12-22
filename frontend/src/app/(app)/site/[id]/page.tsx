"use client";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { ChangeCard, Timeline } from "@/components/signature";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/field";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";
import { eur, pct, stamp } from "@/lib/format";
import type { Change, Invoice, Project } from "@/lib/types";

const LANES: Change["lane"][] = ["GREEN", "YELLOW", "INCLUDED", "CREDIT", "UNCLEAR", "APPROVED"];
const LANE_LABEL: Record<Change["lane"], string> = {
  GREEN: "Green (priced)",
  YELLOW: "Yellow (needs input)",
  INCLUDED: "Included",
  CREDIT: "Credit",
  UNCLEAR: "Unclear",
  APPROVED: "Approved",
};

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: p, error, reload, setData } = useData<Project>(`/projects/${id}`);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!p) return <PageSkeleton />;

  async function call(fn: () => Promise<Project>, ok: string) {
    setBusy(true);
    try {
      setData(await fn());
      toast(ok);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Refused.");
      await reload();
    } finally {
      setBusy(false);
    }
  }

  async function invoice() {
    try {
      const inv = await send<Invoice>("POST", `/projects/${id}/invoice`, { deduct_deposit: true });
      router.push(`/invoices/${inv.id}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not create the invoice.");
    }
  }

  return (
    <>
      <PageHeader
        title={p.name}
        sub={
          <span className="num">
            Original quote {eur(p.baseline_net)}, current {eur(p.current_net)}, changes{" "}
            {pct(p.change_pct)}
          </span>
        }
        aside={<Timeline reached={p.invoices.length ? 5 : 4} />}
      />
      {p.in_revision_review && (
        <div
          role="alert"
          className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-card border border-danger/40 bg-danger/5 p-4"
        >
          <p className="text-body">
            Revision review: revisions reached {pct(p.revision_ratio)} of the baseline, above the{" "}
            {pct(p.revision_threshold)} pause threshold. Acknowledge before approving more change
            work.
          </p>
          <Button
            variant="danger"
            disabled={busy}
            onClick={() =>
              void call(
                () => send("POST", `/projects/${id}/revision-review/acknowledge`),
                "Revision review acknowledged.",
              )
            }
          >
            Acknowledge review
          </Button>
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-4">
        <div className="space-y-4">
          <Card>
            <CardTitle>Site journal</CardTitle>
            <Textarea
              aria-label="Site note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="One more shelf like the others, counter in oak instead of laminate"
            />
            <Button
              className="mt-2"
              variant="primary"
              disabled={!note.trim() || busy}
              onClick={() =>
                void call(async () => {
                  const r = await send<Project>("POST", `/projects/${id}/journal`, { text: note });
                  setNote("");
                  return r;
                }, "Note split into change items.")
              }
            >
              Add note
            </Button>
            <ol className="mt-4 space-y-3 text-caption">
              {[...p.journal].reverse().map((j) => (
                <li key={j.id}>
                  <p className="text-muted">
                    {stamp(j.at)} · {j.author}
                  </p>
                  <p>{j.text}</p>
                </li>
              ))}
            </ol>
          </Card>
          <Card>
            <CardTitle>Invoice</CardTitle>
            <p className="mb-2 text-caption text-muted">
              Frozen baseline plus client-approved changes.
            </p>
            <Button variant="primary" onClick={() => void invoice()}>
              Generate invoice
            </Button>
          </Card>
        </div>
        <div className="grid gap-4 md:grid-cols-2 xl:col-span-3 xl:grid-cols-3">
          {LANES.map((lane) => {
            const items = p.changes.filter((c) => c.lane === lane);
            return (
              <section key={lane} aria-label={LANE_LABEL[lane]} className="space-y-3">
                <h2 className="text-caption font-semibold uppercase tracking-wide text-muted">
                  {LANE_LABEL[lane]} · {items.length}
                </h2>
                {items.map((c) => (
                  <ChangeCard
                    key={c.id}
                    change={c}
                    actions={<Actions c={c} busy={busy} call={call} />}
                  />
                ))}
              </section>
            );
          })}
        </div>
      </div>
    </>
  );
}

function Actions({
  c,
  busy,
  call,
}: {
  c: Change;
  busy: boolean;
  call: (fn: () => Promise<Project>, ok: string) => Promise<void>;
}) {
  const [m, setM] = useState({
    description: "",
    qty: "1",
    unit: "lump sum",
    unit_price: "",
    reason: "",
  });
  const needsPerson = (c.lane === "YELLOW" || c.lane === "UNCLEAR") && c.gate === "BLOCKED";
  return (
    <div className="w-full space-y-2">
      {needsPerson && (
        <div className="grid gap-2">
          <Input
            aria-label="Description"
            placeholder="Description"
            value={m.description}
            onChange={(e) => setM({ ...m, description: e.target.value })}
          />
          <div className="flex gap-2">
            <Input
              aria-label="Unit price net"
              placeholder="Price net"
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
          <Button
            size="sm"
            disabled={!m.description || !m.unit_price || !m.reason || busy}
            onClick={() => void call(() => send("PATCH", `/changes/${c.id}`, m), "Priced by hand.")}
          >
            Price manually
          </Button>
        </div>
      )}
      {c.gate === "BLOCKED" && c.lane !== "INCLUDED" && !needsPerson && (
        <Button
          size="sm"
          variant="primary"
          disabled={busy}
          onClick={() =>
            void call(
              () => send("POST", `/changes/${c.id}/approve-internal`),
              "Approved. Client link ready.",
            )
          }
        >
          Approve and send to client
        </Button>
      )}
      {c.gate === "BLOCKED" && needsPerson && c.resolved_by && (
        <Button
          size="sm"
          variant="primary"
          disabled={busy}
          onClick={() =>
            void call(
              () => send("POST", `/changes/${c.id}/approve-internal`),
              "Approved. Client link ready.",
            )
          }
        >
          Approve and send to client
        </Button>
      )}
      {c.public_token && c.gate === "INTERNAL_APPROVED" && (
        <a
          href={`/change/${c.public_token}`}
          target="_blank"
          rel="noreferrer"
          className="text-caption text-info underline"
        >
          Client approval link
        </a>
      )}
    </div>
  );
}
