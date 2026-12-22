"use client";
import Link from "next/link";
import { PageHeader } from "@/components/shell";
import { Empty, ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { eur, pct } from "@/lib/format";

type Row = {
  id: string;
  name: string;
  baseline_net: string;
  current_net: string;
  change_pct: string;
  in_revision_review: boolean;
};

export default function SitePage() {
  const { data, error, reload } = useData<Row[]>("/projects");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;
  return (
    <>
      <PageHeader
        title="Site changes"
        sub="Every change is priced and approved by the client before work starts."
        aside={
          <Link href="/capture" className="text-body text-info underline">
            Mobile capture
          </Link>
        }
      />
      {data.length === 0 ? (
        <Empty text="No projects yet. A project starts when a customer accepts a quote." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((p) => (
            <Link key={p.id} href={`/site/${p.id}`}>
              <Card className="hover:border-ink">
                <div className="flex items-start justify-between gap-2">
                  <p className="font-medium">{p.name}</p>
                  {p.in_revision_review && <Pill tone="red">revision review</Pill>}
                </div>
                <p className="num mt-2 text-caption text-muted">
                  Original {eur(p.baseline_net)}, current {eur(p.current_net)}, changes{" "}
                  {pct(p.change_pct)}
                </p>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
