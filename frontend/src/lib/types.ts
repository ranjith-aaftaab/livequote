// View types mirroring the backend read models (backend/app/domain/*). Money is a decimal string.
export type Money = string;

export type Source = {
  kind: "catalogue" | "labour" | "policy" | "manual" | "change";
  ref: string;
  price_date: string | null;
  template_ref: string | null;
  user: string | null;
  reason: string | null;
  label: string;
};

export type Line = {
  line_id: string;
  item_ref: string;
  description: string;
  qty: string;
  unit: string;
  unit_cost: string;
  unit_price: Money;
  total: Money;
  source: Source | null;
  calculation: string;
  optional: boolean;
  sourced: boolean;
};

export type Item = {
  item_ref: string;
  description: string;
  template_id: string | null;
  params: Record<string, string>;
  quantity: number;
  confidence: string;
  custom: boolean;
  item_class: "GREEN" | "YELLOW";
  title?: string;
  reasons: string[];
  questions: string[];
  detail: string[];
};

export type Requirement = {
  key: string;
  text: string;
  kind: "wish" | "commitment";
  speaker: string;
  timestamp: string;
  quote: string;
  authoritative: boolean;
  customer_changed_mind: boolean;
};

export type Screening = {
  outcome: "ACCEPT" | "ACCEPT_WITH_CONDITIONS" | "SUGGEST_DECLINE";
  rules: { rule_id: string; message: string }[];
  conditions: string[];
  draft_message: string | null;
  estimate: string;
  capacity: { earliest_start?: string | null; bottleneck?: string };
  decided: "proceed" | "decline" | null;
};

export type Rough = {
  available: boolean;
  reason?: string;
  p20?: Money;
  median?: Money;
  p80?: Money;
  size_m2?: string;
  neighbours?: string[];
  items_without_size?: number;
  source?: string;
};

export type Enquiry = {
  id: string;
  title: string;
  channel: string;
  text: string;
  customer_name: string;
  postcode: string;
  project_type: string;
  requested_start: string | null;
  status: string;
  extraction: {
    source?: string;
    note?: string;
    items?: Item[];
    questions?: string[];
    requirements?: Requirement[];
    rendered?: string;
    discarded?: Requirement[];
    budget_mentions?: string[];
    deadline_mentions?: string[];
  };
  screening: Partial<Screening>;
  rough: Rough;
  created_at: string;
  seconds_to_rough: number | null;
  seconds_to_precise: number | null;
  quote_id?: string | null;
};

export type EnquiryRow = {
  id: string;
  title: string;
  customer_name: string;
  status: string;
  channel: string;
  screening: string | null;
  quote_id: string | null;
  created_at: string;
};

export type Suggestion = { key: string; title: string; detail: string; lines: Line[] };
export type Override = {
  line_id: string;
  field: string;
  original: string;
  new: string;
  user: string;
  reason: string | null;
  at: string;
};

export type Quote = {
  id: string;
  enquiry_id: string;
  status: "draft" | "approved" | "sent" | "accepted";
  title: string;
  customer_name: string;
  public_token: string | null;
  items: Item[];
  lines: Line[];
  resolved: Record<string, { user: string; reason: string; at: string }>;
  suggestions: Suggestion[];
  open_items: string[];
  blockers: string[];
  sendable: boolean;
  totals: {
    net: Money;
    vat: Money;
    gross: Money;
    margin_pct: string;
    below_margin_warning: boolean;
    vat_rate: string;
  };
  versions: { version: number; net: Money; frozen_by: string; note: string; at: string }[];
  overrides: Override[];
  events: { kind: string; user: string; payload: Record<string, unknown>; at: string }[];
  followups: { id: number; label: string; due: string; text: string; approved: boolean }[];
  seconds_to_precise: number | null;
  override_reason_threshold: string;
  deposit_percent: string;
  validity_days: number;
};

export type Change = {
  id: string;
  lane: "GREEN" | "YELLOW" | "INCLUDED" | "CREDIT" | "UNCLEAR" | "APPROVED";
  scope: string;
  item_class: string | null;
  reasons: string[];
  gate: "BLOCKED" | "INTERNAL_APPROVED" | "CLIENT_APPROVED";
  work_allowed: boolean;
  request: string;
  action: string;
  cites: string | null;
  question: string | null;
  delta: Money;
  lines: Line[];
  resolved_by: string | null;
  public_token: string | null;
  at: string;
};

export type Project = {
  id: string;
  name: string;
  quote_id: string;
  baseline: { position: string; description: string; total: Money }[];
  baseline_net: Money;
  current_net: Money;
  change_pct: string;
  revision_ratio: string;
  revision_threshold: string;
  in_revision_review: boolean;
  journal: { id: number; text: string; author: string; audio_ref: string | null; at: string }[];
  changes: Change[];
  invoices: string[];
};

export type Invoice = {
  id: string;
  number: string;
  project_id: string;
  lines: Line[];
  no_charge: { change_id: string; request: string; cites: string }[];
  approved_changes: {
    change_id: string;
    request: string;
    delta: Money;
    approved_by: string;
    approved_at: string;
  }[];
  service_period: string;
  totals: { net: Money; vat: Money; gross: Money; deposit: Money; due: Money };
  reconciliation: {
    baseline_net: Money;
    approved_deltas: Money;
    expected_net: Money;
    invoice_net: Money;
    difference: Money;
    reason: string | null;
    passes: boolean;
  };
  overrides: Override[];
};

export type Material = {
  material_id: string;
  name_en: string;
  category: string;
  unit: string;
  pack_size: string;
  price_net: Money;
  supplier: string;
  price_date: string;
  price_source: string;
  verified: boolean;
  waste_class: string;
  notes: string;
  unit_cost: string;
  age_days: number;
  stale: boolean;
};

export type ParamSpec = {
  unit: string | null;
  min: string | null;
  max: string | null;
  choices: string[] | null;
  default: string | null;
};

export type Template = {
  template_id: string;
  name: string;
  formula_version: string;
  synonyms: string[];
  manual_confirmation: string | null;
  required: Record<string, ParamSpec>;
  optional: Record<string, ParamSpec>;
};
