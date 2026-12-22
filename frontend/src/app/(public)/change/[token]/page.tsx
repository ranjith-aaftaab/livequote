"use client";
import { Check } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Label, Textarea } from "@/components/ui/field";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";
import { eur, num } from "@/lib/format";
import type { Line } from "@/lib/types";

type PublicChange = {
  change_id: string;
  project: string;
  gate: string;
  request: string;
  before: string | null;
  before_total: string | null;
  lines: Line[];
  price: string;
  schedule_impact_days: number;
  reason: string;
  company: string;
};

export default function PublicChangePage() {
  const { token } = useParams<{ token: string }>();
  const { data: c, error, reload } = useData<PublicChange>(`/public/change/${token}`);
  const [name, setName] = useState("");
  const [question, setQuestion] = useState("");
  const [state, setState] = useState<"idle" | "approved" | "asked">("idle");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!c) return <PageSkeleton />;
  const approved = state === "approved" || c.gate === "CLIENT_APPROVED";
  return (
    <div className="space-y-4">
      <header>
        <p className="text-caption text-muted">
          {c.company} · {c.project}
        </p>
        <h1 className="text-h1 font-semibold">Change request {c.change_id}</h1>
      </header>
      <Card className="space-y-2 p-4">
        <p className="text-caption text-muted">Requested on site</p>
        <p className="text-body">&ldquo;{c.request}&rdquo;</p>
        {c.before && (
          <p className="text-caption text-muted">
            Before: {c.before} ({eur(c.before_total)})
          </p>
        )}
        <ul className="space-y-1 text-caption">
          {c.lines.map((l) => (
            <li key={l.line_id} className="flex justify-between gap-3">
              <span>
                {l.description} ({num(l.qty)} {l.unit})
              </span>
              <span className="num">{eur(l.total)}</span>
            </li>
          ))}
        </ul>
        <p className="num flex justify-between border-t border-border pt-2 font-semibold">
          <span className="font-sans">Price of this change (net)</span>
          <span>{eur(c.price)}</span>
        </p>
        <p className="text-caption text-muted">
          Schedule impact: about {c.schedule_impact_days} working days. Work starts only after your
          approval.
        </p>
      </Card>
      {approved ? (
        <Card className="flex items-center gap-3 p-4" role="status">
          <Check className="text-success" aria-hidden />
          <p>Approved. The change is added to your order as a signed change.</p>
        </Card>
      ) : state === "asked" ? (
        <Card className="p-4" role="status">
          Question sent. We will get back to you before any work starts.
        </Card>
      ) : (
        <Card className="space-y-3 p-4">
          <div>
            <Label htmlFor="name">Your name</Label>
            <Input id="name" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <Button
            variant="primary"
            size="lg"
            className="w-full"
            disabled={!name.trim()}
            onClick={async () => {
              await send("POST", `/public/change/${token}/approve`, { name });
              setState("approved");
            }}
          >
            Approve
          </Button>
          <Label htmlFor="q">Or ask a question</Label>
          <Textarea
            id="q"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="min-h-[80px]"
          />
          <Button
            size="lg"
            className="w-full"
            disabled={!question.trim()}
            onClick={async () => {
              await send("POST", `/public/change/${token}/question`, { question });
              setState("asked");
            }}
          >
            Ask a question
          </Button>
        </Card>
      )}
    </div>
  );
}
