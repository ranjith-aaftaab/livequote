"use client";
import { Check } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/field";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";
import { day, eur, num } from "@/lib/format";

type PublicQuote = {
  quote_id: string;
  status: string;
  title: string;
  company: string;
  version: number;
  positions: {
    ref: string;
    title: string;
    total: string;
    lines: {
      line_id: string;
      description: string;
      qty: string;
      unit: string;
      unit_price: string;
      total: string;
    }[];
  }[];
  net: string;
  vat: string;
  gross: string;
  valid_until: string;
  deposit: string;
  terms: string;
};

export default function PublicQuotePage() {
  const { token } = useParams<{ token: string }>();
  const { data: q, error, reload } = useData<PublicQuote>(`/public/quote/${token}`);
  const [name, setName] = useState("");
  const [agree, setAgree] = useState(false);
  const [done, setDone] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!q) return <PageSkeleton />;
  const days = Math.max(0, Math.ceil((new Date(q.valid_until).getTime() - Date.now()) / 86400000));
  const accepted = done || q.status === "accepted";

  return (
    <div className="space-y-4">
      <header>
        <p className="text-caption text-muted">{q.company}</p>
        <h1 className="text-h1 font-semibold">Quotation {q.quote_id}</h1>
        <p className="text-body">{q.title}</p>
      </header>
      <Card className="space-y-2 p-4">
        {q.positions.map((p) => (
          <details key={p.ref} className="border-b border-border pb-2 last:border-0">
            <summary className="flex min-h-[44px] cursor-pointer items-center justify-between gap-3">
              <span>{p.title}</span>
              <span className="num">{eur(p.total)}</span>
            </summary>
            <ul className="mt-2 space-y-1 text-caption text-muted">
              {p.lines.map((l) => (
                <li key={l.line_id} className="flex justify-between gap-3">
                  <span>
                    {l.description} ({num(l.qty)} {l.unit})
                  </span>
                  <span className="num">{eur(l.total)}</span>
                </li>
              ))}
            </ul>
          </details>
        ))}
      </Card>
      <Card className="num space-y-1 p-4 text-body">
        <div className="flex justify-between">
          <span className="font-sans">Net</span>
          <span>{eur(q.net)}</span>
        </div>
        <div className="flex justify-between">
          <span className="font-sans">VAT 19 %</span>
          <span>{eur(q.vat)}</span>
        </div>
        <div className="flex justify-between font-semibold">
          <span className="font-sans">Total</span>
          <span>{eur(q.gross)}</span>
        </div>
        <p className="font-sans text-caption text-muted">
          Valid until {day(q.valid_until)} ({days} days left). Deposit on acceptance{" "}
          {eur(q.deposit)}. {q.terms}
        </p>
      </Card>
      {accepted ? (
        <Card className="flex items-center gap-3 p-4" role="status">
          <Check className="text-success" aria-hidden />
          <p>Accepted. Thank you. We will confirm the start date.</p>
        </Card>
      ) : (
        <Card className="space-y-3 p-4">
          <div>
            <Label htmlFor="name">Your name</Label>
            <Input id="name" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <label className="flex min-h-[44px] items-center gap-3 text-body">
            <input
              type="checkbox"
              checked={agree}
              onChange={(e) => setAgree(e.target.checked)}
              className="h-5 w-5"
            />
            I accept this quotation and its terms.
          </label>
          {message && <p className="text-caption text-danger">{message}</p>}
          <Button
            variant="primary"
            size="lg"
            className="w-full"
            disabled={!name.trim() || !agree}
            onClick={async () => {
              try {
                await send("POST", `/public/quote/${token}/accept`, { name, agree });
                setDone(true);
              } catch (e) {
                setMessage(e instanceof Error ? e.message : "Could not accept.");
              }
            }}
          >
            Accept quote
          </Button>
        </Card>
      )}
    </div>
  );
}
