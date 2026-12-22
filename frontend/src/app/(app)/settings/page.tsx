"use client";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";

type Health = { demo_mode: boolean; llm: string; recorded_notes: string[] };
type Settings = { company: Record<string, string> };

export default function SettingsPage() {
  const { data: health } = useData<Health>("/health");
  const { data: settings } = useData<Settings>("/settings");
  const [busy, setBusy] = useState(false);
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Demo</CardTitle>
          <p className="text-body">
            Demo mode: {health ? (health.demo_mode ? "on" : "off") : "–"}. Language understanding:{" "}
            {health?.llm === "live" ? "live LLM" : "deterministic rules (no API key configured)"}.
          </p>
          <p className="mt-1 text-caption text-muted">
            Pricing, screening and capacity always run live. Reset restores the seed data and
            deletes all demo history.
          </p>
          <Button
            className="mt-3"
            variant="danger"
            disabled={busy}
            onClick={async () => {
              if (!window.confirm("Reset the demo? All edits and history are removed.")) return;
              setBusy(true);
              await send("POST", "/demo/reset");
              setBusy(false);
              toast("Demo reset to the seed state.");
            }}
          >
            Reset demo
          </Button>
        </Card>
        <Card>
          <CardTitle>Company</CardTitle>
          {settings && (
            <dl className="space-y-1 text-body">
              {Object.entries(settings.company).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3">
                  <dt className="text-muted">{k.replace("_", " ")}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          )}
          <p className="mt-3 text-caption text-muted">
            Rates, waste and thresholds are on{" "}
            <Link href="/labour" className="underline">
              Labour and policies
            </Link>
            .
          </p>
        </Card>
      </div>
    </>
  );
}
