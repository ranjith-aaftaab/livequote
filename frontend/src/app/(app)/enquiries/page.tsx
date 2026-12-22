"use client";
import Link from "next/link";
import { PageHeader } from "@/components/shell";
import { Empty, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { day } from "@/lib/format";
import type { EnquiryRow } from "@/lib/types";

const OUTCOME_TONE = {
  ACCEPT: "green",
  ACCEPT_WITH_CONDITIONS: "blue",
  SUGGEST_DECLINE: "red",
} as const;

export default function EnquiriesPage() {
  const { data, error, reload } = useData<EnquiryRow[]>("/enquiries");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <PageSkeleton />;
  return (
    <>
      <PageHeader
        title="Enquiries"
        sub={`${data.length} enquiries. Screening runs before any quoting effort.`}
        aside={
          <Link href="/enquiries/new">
            <Button variant="primary">New enquiry</Button>
          </Link>
        }
      />
      {data.length === 0 ? (
        <Empty text="No enquiries yet." />
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-body">
            <thead className="border-b border-border text-left text-caption text-muted">
              <tr>
                <th className="px-4 py-2">ID</th>
                <th className="px-4 py-2">Enquiry</th>
                <th className="px-4 py-2">Customer</th>
                <th className="px-4 py-2">Channel</th>
                <th className="px-4 py-2">Screening</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">Received</th>
              </tr>
            </thead>
            <tbody>
              {data.map((e) => (
                <tr key={e.id} className="border-b border-border last:border-0 hover:bg-canvas">
                  <td className="num px-4 py-3">{e.id}</td>
                  <td className="px-4 py-3">
                    <Link href={`/enquiries/${e.id}`} className="font-medium hover:underline">
                      {e.title}
                    </Link>
                  </td>
                  <td className="px-4 py-3">{e.customer_name}</td>
                  <td className="px-4 py-3">{e.channel}</td>
                  <td className="px-4 py-3">
                    {e.screening ? (
                      <Pill
                        tone={OUTCOME_TONE[e.screening as keyof typeof OUTCOME_TONE] ?? "slate"}
                      >
                        {e.screening.replaceAll("_", " ").toLowerCase()}
                      </Pill>
                    ) : (
                      "–"
                    )}
                  </td>
                  <td className="px-4 py-3">{e.status.replace("_", " ")}</td>
                  <td className="num px-4 py-3">{day(e.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}
