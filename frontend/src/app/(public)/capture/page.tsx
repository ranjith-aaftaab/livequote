"use client";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label, Select, Textarea } from "@/components/ui/field";
import { useData } from "@/components/use-data";
import { send } from "@/lib/api";

type Row = { id: string; name: string };
type Health = { demo_mode: boolean };

// Mobile site capture for supervisors: pick the project, type or dictate, send.
export default function CapturePage() {
  const { data } = useData<Row[]>("/projects");
  const { data: health } = useData<Health>("/health");
  const [project, setProject] = useState("");
  const [text, setText] = useState("");
  const [sent, setSent] = useState<number | null>(null);
  const chosen = project || data?.[0]?.id || "";
  return (
    <div className="space-y-4">
      <h1 className="text-h1 font-semibold">Site note</h1>
      <Card className="space-y-3 p-4">
        <div>
          <Label htmlFor="project">Project</Label>
          <Select id="project" value={chosen} onChange={(e) => setProject(e.target.value)}>
            {data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="note">What changed?</Label>
          <Textarea
            id="note"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Use your phone keyboard's dictation, or type."
          />
          {health?.demo_mode && (
            <p className="mt-1 text-caption text-muted">
              Voice recording with transcription is on the enquiry screen.
            </p>
          )}
        </div>
        <Button
          variant="primary"
          size="lg"
          className="w-full"
          disabled={!text.trim() || !chosen}
          onClick={async () => {
            try {
              const r = await send<{ changes: unknown[] }>("POST", `/projects/${chosen}/journal`, {
                text,
              });
              setSent(r.changes.length);
              setText("");
            } catch (e) {
              toast.error(e instanceof Error ? e.message : "Not sent.");
            }
          }}
        >
          Send to office
        </Button>
        {sent !== null && (
          <p role="status" className="text-body">
            Sent. The project now has {sent} change items; the office prices and approves them.
          </p>
        )}
      </Card>
    </div>
  );
}
