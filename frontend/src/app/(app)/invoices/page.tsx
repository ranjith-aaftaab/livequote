"use client";
import Link from "next/link";
import { PageHeader } from "@/components/shell";
import { Empty, ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { day } from "@/lib/format";

type Row = { id: string; number: string; project_id: string; created_at: string };

export default function InvoicesPage() {
  const { data, error, reload } = useData<Row[]>("/invoices");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;
  return (
    <>
      <PageHeader
        title="Invoices"
        sub="Each invoice reconciles to the frozen baseline plus signed changes."
      />
      {data.length === 0 ? (
        <Empty text="No invoices yet. Generate one from a project on Site changes." />
      ) : (
        <Card className="p-0">
          <ul className="divide-y divide-border">
            {data.map((i) => (
              <li key={i.id} className="flex justify-between gap-3 px-4 py-3">
                <Link href={`/invoices/${i.id}`} className="num hover:underline">
                  {i.number}
                </Link>
                <span className="text-caption text-muted">
                  {i.project_id} · {day(i.created_at)}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
