"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/shell";
import {
  ClassPill,
  ConfidenceDot,
  GuardBadge,
  PriceRangeMeter,
  Timeline,
} from "@/components/signature";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Label, Select, Textarea } from "@/components/ui/field";
import { Pill } from "@/components/ui/pill";
import { PageSkeleton } from "@/components/ui/skeleton";
import { useData } from "@/components/use-data";
import { VoiceOrb } from "@/components/voice-orb";
import { API, send, sendForm, stream, type StepEvent } from "@/lib/api";
import { duration } from "@/lib/format";
import type { Enquiry, Item, Requirement } from "@/lib/types";

type Health = { demo_mode: boolean; recorded_notes: string[] };
type Tab = "text" | "voice" | "transcript";
const STEP_LABEL: Record<string, string> = {
  understanding: "Understanding",
  classifying: "Classifying",
  rough: "Rough range",
  pricing: "Pricing",
};

export default function EnquiryPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: e, error, reload } = useData<Enquiry>(`/enquiries/${id}`);
  const { data: health } = useData<Health>("/health");
  const [tab, setTab] = useState<Tab>("text");
  const [steps, setSteps] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [raw, setRaw] = useState("");
  const [speakers, setSpeakers] = useState<string[]>([]);
  const [roles, setRoles] = useState<Record<string, string>>({});
  const [highlight, setHighlight] = useState<string | null>(null);
  const [pricedLines, setPricedLines] = useState(0);

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!e) return <PageSkeleton />;
  const items = e.extraction.items ?? [];
  const reqs = e.extraction.requirements ?? [];

  async function run(method: "GET" | "POST", path: string, onDone?: (ev: StepEvent) => void) {
    await stream(method, path, (ev) => {
      if (ev.step === "error") toast.error(String(ev.detail));
      else if (ev.step !== "end") {
        setSteps((s) => ({ ...s, [ev.step]: ev.status === "done" ? "done" : "running" }));
        if (ev.status === "line") setPricedLines((n) => n + 1);
        if (ev.status === "done") onDone?.(ev);
      }
    });
  }

  async function analyse() {
    setBusy(true);
    setSteps({});
    try {
      await run("GET", `/enquiries/${id}/extract`);
      await run("GET", `/enquiries/${id}/rough`);
      await send("POST", `/enquiries/${id}/screen`);
      await reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "The analysis stopped. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function price() {
    setBusy(true);
    setPricedLines(0);
    try {
      let quoteId: string | null = null;
      await run("POST", `/enquiries/${id}/price`, (ev) => {
        if (typeof ev.quote_id === "string") {
          quoteId = ev.quote_id;
          toast(String(ev.summary));
        }
      });
      if (quoteId) router.push(`/quotes/${quoteId}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Pricing stopped. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function voice(audio: Blob | null, fixture?: string) {
    const form = new FormData();
    if (audio) form.append("audio", audio, "note.webm");
    if (fixture) form.append("fixture", fixture);
    try {
      const r = await sendForm<{ text: string; source: string }>(
        `/enquiries/${id}/transcribe`,
        form,
      );
      toast(`Transcribed (${r.source}).`);
      await reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Transcription failed. Type the note.");
    }
  }

  async function loadSpeakers(text: string) {
    setRaw(text);
    const r = await send<{ speakers: string[] }>("POST", `/enquiries/${id}/speakers`, {
      raw: text,
    });
    setSpeakers(r.speakers);
    setRoles(
      Object.fromEntries(
        r.speakers.map((s, i) => [s, i === r.speakers.length - 1 ? "Customer" : "Firm"]),
      ),
    );
  }

  async function importTranscript() {
    setBusy(true);
    try {
      await send("POST", `/enquiries/${id}/transcript`, { raw, roles });
      await reload();
      toast("Transcript imported. Names replaced by roles before extraction.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  }

  async function decide(decision: "proceed" | "decline") {
    await send("POST", `/enquiries/${id}/screening-decision`, { decision });
    await reload();
  }

  const reached = e.quote_id ? 2 : e.rough.available ? 1 : 0;
  return (
    <>
      <PageHeader
        title={e.title}
        sub={`${e.customer_name || "Customer"} · ${e.postcode || "no postcode"} · ${e.project_type}`}
        aside={<Timeline reached={reached} />}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card>
            <div role="tablist" className="mb-4 flex gap-2">
              {(["text", "voice", "transcript"] as Tab[]).map((x) => (
                <Button
                  key={x}
                  role="tab"
                  aria-selected={tab === x}
                  size="sm"
                  variant={tab === x ? "primary" : "secondary"}
                  onClick={() => setTab(x)}
                >
                  {x === "transcript" ? "Meeting transcript" : x === "voice" ? "Voice" : "Text"}
                </Button>
              ))}
            </div>
            {tab === "text" && (
              <div>
                <Label>Enquiry text</Label>
                <p className="whitespace-pre-wrap rounded-input border border-border bg-canvas p-3 text-body">
                  {e.text || "No text yet. Use voice or a transcript."}
                </p>
              </div>
            )}
            {tab === "voice" && (
              <div className="space-y-3">
                <VoiceOrb onRecorded={(blob) => void voice(blob)} />
                {health?.demo_mode && (
                  <div className="flex flex-wrap items-center gap-2 text-caption text-muted">
                    Demo mode replays recorded notes:
                    {health.recorded_notes.map((n) => (
                      <Button key={n} size="sm" onClick={() => void voice(null, n)}>
                        {n.replaceAll("_", " ")}
                      </Button>
                    ))}
                  </div>
                )}
              </div>
            )}
            {tab === "transcript" && (
              <div className="space-y-3">
                <Label htmlFor="file">Upload .vtt, .srt or .txt (Teams, Zoom, Google Meet)</Label>
                <input
                  id="file"
                  type="file"
                  accept=".vtt,.srt,.txt"
                  className="text-body"
                  onChange={async (ev) => {
                    const f = ev.target.files?.[0];
                    if (f) await loadSpeakers(await f.text());
                  }}
                />
                <Textarea
                  value={raw}
                  onChange={(ev) => setRaw(ev.target.value)}
                  placeholder="or paste the transcript"
                />
                <Button size="sm" onClick={() => void loadSpeakers(raw)} disabled={!raw}>
                  Find speakers
                </Button>
                {speakers.length > 0 && (
                  <div className="space-y-2">
                    {speakers.map((s) => (
                      <div key={s} className="flex items-center gap-3">
                        <span className="w-40 text-body">{s}</span>
                        <Select
                          value={roles[s]}
                          onChange={(ev) => setRoles({ ...roles, [s]: ev.target.value })}
                          className="max-w-[160px]"
                        >
                          <option>Customer</option>
                          <option>Firm</option>
                        </Select>
                      </div>
                    ))}
                    <Button variant="primary" onClick={importTranscript} disabled={busy}>
                      Import transcript
                    </Button>
                  </div>
                )}
              </div>
            )}
          </Card>

          {reqs.length > 0 && (
            <Card>
              <CardTitle
                aside={
                  <a
                    href={`${API}/enquiries/${id}/requirements.pdf`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Button size="sm">Requirements PDF</Button>
                  </a>
                }
              >
                Requirements
              </CardTitle>
              <p className="mb-3 text-caption text-muted">
                Detected from transcript ({e.extraction.source}). Each quote was checked against the
                transcript word for word.
                {(e.extraction.discarded?.length ?? 0) > 0 &&
                  ` ${e.extraction.discarded?.length} requirement(s) discarded: quote not found.`}
              </p>
              <ul className="space-y-2">
                {reqs.map((r, i) => (
                  <RequirementRow key={i} r={r} onClick={() => setHighlight(r.quote)} />
                ))}
              </ul>
              {e.extraction.rendered && (
                <pre className="mt-4 max-h-64 overflow-y-auto whitespace-pre-wrap rounded-input bg-canvas p-3 text-caption">
                  {highlightText(e.extraction.rendered, highlight)}
                </pre>
              )}
            </Card>
          )}

          <Card>
            <CardTitle
              aside={
                <Button variant="primary" onClick={analyse} disabled={busy || !e.text}>
                  {items.length ? "Analyse again" : "Analyse"}
                </Button>
              }
            >
              Items
            </CardTitle>
            {items.length === 0 ? (
              <p className="text-body text-muted">
                Run the analysis to split the enquiry into items.
              </p>
            ) : (
              <>
                <p className="mb-3 text-caption text-muted">
                  Understanding: {e.extraction.source}
                  {e.extraction.note ? ` (${e.extraction.note})` : ""}. Green and yellow are decided
                  by code, not by the language model.
                </p>
                <ul className="grid gap-3 md:grid-cols-2">
                  {items.map((it) => (
                    <ItemCard key={it.item_ref} item={it} />
                  ))}
                </ul>
              </>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card aria-live="polite">
            <CardTitle>Progress</CardTitle>
            <ol className="space-y-2">
              {Object.entries(STEP_LABEL).map(([key, label]) => (
                <li key={key} className="flex items-center justify-between text-body">
                  <span>{label}</span>
                  <span className="text-caption text-muted">
                    {steps[key] === "done" ? "done" : steps[key] === "running" ? "running" : "–"}
                    {key === "pricing" && pricedLines > 0 ? ` · ${pricedLines} lines` : ""}
                  </span>
                </li>
              ))}
            </ol>
            <p className="mt-3 text-caption text-muted">
              Rough in {duration(e.seconds_to_rough)}; precise in {duration(e.seconds_to_precise)}.
            </p>
          </Card>

          {e.screening.outcome && (
            <Card>
              <CardTitle>Screening</CardTitle>
              <Pill
                tone={
                  e.screening.outcome === "SUGGEST_DECLINE"
                    ? "red"
                    : e.screening.outcome === "ACCEPT"
                      ? "green"
                      : "blue"
                }
              >
                {e.screening.outcome.replaceAll("_", " ").toLowerCase()}
              </Pill>
              <ul className="mt-3 space-y-1">
                {e.screening.rules?.map((r) => (
                  <li key={r.rule_id} className="text-caption">
                    <span className="num text-muted">{r.rule_id}</span> {r.message}
                  </li>
                ))}
              </ul>
              {e.screening.capacity?.earliest_start && (
                <p className="mt-2 text-caption">
                  Earliest feasible start: {e.screening.capacity.earliest_start}
                </p>
              )}
              {e.screening.draft_message && (
                <p className="mt-3 rounded-input bg-canvas p-3 text-caption">
                  {e.screening.draft_message}
                </p>
              )}
              {e.screening.decided ? (
                <p className="mt-3 text-caption text-muted">
                  Owner decided: {e.screening.decided}.
                </p>
              ) : (
                <div className="mt-3 flex gap-2">
                  <Button size="sm" variant="primary" onClick={() => void decide("proceed")}>
                    Proceed
                  </Button>
                  <Button size="sm" variant="danger" onClick={() => void decide("decline")}>
                    Send decline
                  </Button>
                </div>
              )}
            </Card>
          )}

          {e.rough.available && e.rough.p20 && e.rough.median && e.rough.p80 && (
            <Card>
              <CardTitle>Rough range</CardTitle>
              <PriceRangeMeter low={e.rough.p20} mid={e.rough.median} high={e.rough.p80} />
              <p className="mt-2 text-caption text-muted">
                {e.rough.size_m2} m² scaled from similar jobs {e.rough.neighbours?.join(", ")} (
                {e.rough.source}). Shown until a precise price exists.
              </p>
            </Card>
          )}

          {items.length > 0 && (
            <Card>
              <CardTitle>Precise quote</CardTitle>
              {e.quote_id ? (
                <Link href={`/quotes/${e.quote_id}`}>
                  <Button variant="primary">Open quote {e.quote_id}</Button>
                </Link>
              ) : (
                <Button
                  variant="primary"
                  onClick={price}
                  disabled={busy || e.screening.decided === "decline"}
                >
                  Price all items
                </Button>
              )}
              {(e.extraction.questions?.length ?? 0) > 0 && (
                <div className="mt-3">
                  <p className="text-caption font-medium">Drafted questions for the customer</p>
                  <ul className="mt-1 list-disc pl-5 text-caption text-muted">
                    {e.extraction.questions?.map((q) => <li key={q}>{q}</li>)}
                  </ul>
                </div>
              )}
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

function ItemCard({ item }: { item: Item }) {
  return (
    <li
      className={`rounded-card border p-4 ${item.item_class === "YELLOW" ? "border-amber/60 bg-amber/5" : "border-border"}`}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium">
          {item.quantity > 1 ? `${item.quantity} × ` : ""}
          {item.template_id ?? "No template"}
        </p>
        <ClassPill value={item.item_class} />
      </div>
      <p className="mt-1 text-caption text-muted">{item.description}</p>
      <dl className="num mt-2 grid grid-cols-2 gap-x-3 text-caption">
        {Object.entries(item.params).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k.replaceAll("_", " ")}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <ConfidenceDot value={item.confidence} reason="Template match confidence from extraction" />
        {item.reasons.map((r) => (
          <GuardBadge key={r}>{r}</GuardBadge>
        ))}
      </div>
    </li>
  );
}

function RequirementRow({ r, onClick }: { r: Requirement; onClick: () => void }) {
  return (
    <li>
      <button
        type="button"
        onClick={onClick}
        className={`w-full rounded-input border p-3 text-left hover:bg-canvas ${r.authoritative ? "border-border" : "border-dashed border-border opacity-70"}`}
      >
        <div className="flex flex-wrap items-center gap-2 text-caption">
          <span className="num text-muted">{r.timestamp}</span>
          <span>{r.speaker}</span>
          <Pill tone={r.kind === "wish" ? "blue" : "slate"}>{r.kind}</Pill>
          {r.customer_changed_mind && <Pill tone="yellow">customer changed mind</Pill>}
          {!r.authoritative && <Pill tone="slate">superseded</Pill>}
        </div>
        <p className="mt-1 text-body">&ldquo;{r.quote}&rdquo;</p>
      </button>
    </li>
  );
}

function highlightText(text: string, quote: string | null) {
  if (!quote) return text;
  const i = text.indexOf(quote);
  if (i < 0) return text;
  return (
    <>
      {text.slice(0, i)}
      <mark className="bg-amber/40">{text.slice(i, i + quote.length)}</mark>
      {text.slice(i + quote.length)}
    </>
  );
}
