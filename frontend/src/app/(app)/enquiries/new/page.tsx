"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Label, Select, Textarea } from "@/components/ui/field";
import { send } from "@/lib/api";
import type { Enquiry } from "@/lib/types";

export default function NewEnquiryPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    title: "",
    customer_name: "",
    postcode: "",
    project_type: "retail",
    channel: "text",
    requested_start: "",
    text: "",
  });
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const created = await send<Enquiry>("POST", "/enquiries", {
        ...form,
        requested_start: form.requested_start || null,
      });
      router.push(`/enquiries/${created.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not create the enquiry.");
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="New enquiry"
        sub="Start with text, then add a voice note or a meeting transcript on the next screen."
      />
      <Card className="max-w-2xl">
        <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Label htmlFor="title">Title</Label>
            <Input
              id="title"
              required
              value={form.title}
              onChange={set("title")}
              placeholder="Café fit-out, Nuremberg"
            />
          </div>
          <div>
            <Label htmlFor="customer">Customer</Label>
            <Input id="customer" value={form.customer_name} onChange={set("customer_name")} />
          </div>
          <div>
            <Label htmlFor="postcode">Postcode</Label>
            <Input
              id="postcode"
              inputMode="numeric"
              value={form.postcode}
              onChange={set("postcode")}
            />
          </div>
          <div>
            <Label htmlFor="ptype">Project type</Label>
            <Select id="ptype" value={form.project_type} onChange={set("project_type")}>
              {["cafe", "retail", "office", "bakery", "showroom", "other"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="channel">Channel</Label>
            <Select id="channel" value={form.channel} onChange={set("channel")}>
              <option value="text">Text</option>
              <option value="voice">Voice note</option>
              <option value="transcript">Meeting transcript</option>
            </Select>
          </div>
          <div>
            <Label htmlFor="start">Requested start</Label>
            <Input
              id="start"
              type="date"
              value={form.requested_start}
              onChange={set("requested_start")}
            />
          </div>
          <div className="sm:col-span-2">
            <Label htmlFor="text">Enquiry text</Label>
            <Textarea
              id="text"
              value={form.text}
              onChange={set("text")}
              placeholder="Table 160 x 80 x 75 cm, oak glued panel 27 mm, steel base, hard-wax oil."
            />
          </div>
          <div className="sm:col-span-2">
            <Button type="submit" variant="primary" disabled={busy}>
              {busy ? "Creating" : "Create enquiry"}
            </Button>
          </div>
        </form>
      </Card>
    </>
  );
}
