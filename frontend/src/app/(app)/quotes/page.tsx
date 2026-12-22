"use client";
import Link from "next/link";
import { PageHeader } from "@/components/shell";
import { Empty, ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { eur } from "@/lib/format";

type Row = { id: string; title: string; status: string; net: string; open_items: number };

export default function QuotesPage() {
  const { data, error, reload } = useData<Row[]>("/quotes");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;
  return (
    <>
      <PageHeader title="Quotes" sub="Drafts stay editable. Approved versions are frozen." />
      {data.length === 0 ? (
        <Empty text="No quotes yet. Price an enquiry to create one." />
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-body">
            <thead className="border-b border-border text-left text-caption text-muted">
              <tr>
                <th className="px-4 py-2">Quote</th>
                <th className="px-4 py-2">Project</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2 text-right">Open items</th>
                <th className="px-4 py-2 text-right">Net</th>
              </tr>
            </thead>
            <tbody>
              {data.map((q) => (
                <tr key={q.id} className="border-b border-border last:border-0 hover:bg-canvas">
                  <td className="num px-4 py-3">
                    <Link href={`/quotes/${q.id}`} className="hover:underline">
                      {q.id}
                    </Link>
                  </td>
                  <td className="px-4 py-3">{q.title}</td>
                  <td className="px-4 py-3">
                    <Pill
                      tone={
                        q.status === "draft"
                          ? "yellow"
                          : q.status === "accepted"
                            ? "green"
                            : "slate"
                      }
                    >
                      {q.status}
                    </Pill>
                  </td>
                  <td className="num px-4 py-3 text-right">{q.open_items}</td>
                  <td className="num px-4 py-3 text-right">{eur(q.net)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}
