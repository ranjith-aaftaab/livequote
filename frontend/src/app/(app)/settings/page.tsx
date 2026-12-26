"use client";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { atLeast, useSession, type Role } from "@/components/session";
import { PageHeader } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/field";
import { useData } from "@/components/use-data";
import { ApiError, send } from "@/lib/api";

type Health = { app_env: string; demo_mode: boolean; llm: string; database: string };
type Settings = { company: Record<string, string> };
type UserRow = {
  id: string;
  email: string;
  name: string;
  role: Role;
  active: boolean;
  last_login_at: string | null;
};
const ROLES: Role[] = ["viewer", "supervisor", "manager", "owner"];

function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "Something went wrong.";
}

function WorkspaceCard() {
  const { data: health } = useData<Health>("/admin/health");
  const [busy, setBusy] = useState(false);
  const llm = health
    ? health.llm === "rules"
      ? "deterministic rules (no AI key configured)"
      : health.llm
    : "–";
  return (
    <Card>
      <CardTitle>Workspace</CardTitle>
      <p className="text-body">
        Environment: {health?.app_env ?? "–"}. Database: {health?.database ?? "–"}. Language
        understanding: {llm}.
      </p>
      {health?.app_env === "demo" && (
        <>
          <p className="mt-1 text-caption text-muted">
            Reset restores the seed data and deletes all demo history. Accounts are kept.
          </p>
          <Button
            className="mt-3"
            variant="danger"
            disabled={busy}
            onClick={async () => {
              if (!window.confirm("Reset the demo? All edits and history are removed.")) return;
              setBusy(true);
              try {
                await send("POST", "/demo/reset");
                toast("Demo reset to the seed state.");
              } catch (e) {
                toast(errorText(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            Reset demo
          </Button>
        </>
      )}
    </Card>
  );
}

function UsersCard() {
  const { data: users, reload } = useData<UserRow[]>("/users");
  const [form, setForm] = useState({ name: "", email: "", role: "viewer", password: "" });
  return (
    <Card className="lg:col-span-2">
      <CardTitle>People with access</CardTitle>
      <div className="overflow-x-auto">
        <table className="w-full text-body">
          <thead className="text-left text-caption text-muted">
            <tr>
              <th className="py-1 pr-3">Name</th>
              <th className="py-1 pr-3">E-mail</th>
              <th className="py-1 pr-3">Role</th>
              <th className="py-1 pr-3">Last sign-in</th>
              <th className="py-1">Access</th>
            </tr>
          </thead>
          <tbody>
            {(users ?? []).map((u) => (
              <tr key={u.id} className="border-t border-border">
                <td className="py-2 pr-3">{u.name}</td>
                <td className="py-2 pr-3">{u.email}</td>
                <td className="py-2 pr-3">
                  <label className="sr-only" htmlFor={`role-${u.id}`}>
                    Role of {u.name}
                  </label>
                  <Select
                    id={`role-${u.id}`}
                    value={u.role}
                    onChange={async (e) => {
                      try {
                        await send("PATCH", `/users/${u.id}`, { role: e.target.value });
                        toast(`${u.name} is now ${e.target.value}. Their sessions were ended.`);
                      } catch (err) {
                        toast(errorText(err));
                      }
                      void reload();
                    }}
                  >
                    {ROLES.map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </Select>
                </td>
                <td className="py-2 pr-3 text-caption text-muted">
                  {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "never"}
                </td>
                <td className="py-2">
                  <Button
                    size="sm"
                    variant={u.active ? "danger" : "secondary"}
                    onClick={async () => {
                      try {
                        await send("PATCH", `/users/${u.id}`, { active: !u.active });
                      } catch (err) {
                        toast(errorText(err));
                      }
                      void reload();
                    }}
                  >
                    {u.active ? "Deactivate" : "Activate"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form
        className="mt-4 grid gap-3 md:grid-cols-5"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await send("POST", "/users", form);
            toast(`Added ${form.name}. Share the password with them in person.`);
            setForm({ name: "", email: "", role: "viewer", password: "" });
            void reload();
          } catch (err) {
            toast(errorText(err));
          }
        }}
      >
        <div>
          <Label htmlFor="nu-name">Name</Label>
          <Input
            id="nu-name"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </div>
        <div>
          <Label htmlFor="nu-email">E-mail</Label>
          <Input
            id="nu-email"
            type="email"
            required
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
        </div>
        <div>
          <Label htmlFor="nu-role">Role</Label>
          <Select
            id="nu-role"
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value })}
          >
            {ROLES.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="nu-pw">Initial password (12+)</Label>
          <Input
            id="nu-pw"
            type="password"
            autoComplete="new-password"
            required
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
          />
        </div>
        <div className="flex items-end">
          <Button type="submit" variant="primary" className="w-full">
            Add person
          </Button>
        </div>
      </form>
    </Card>
  );
}

function PrivacyCard() {
  const [name, setName] = useState("");
  const [result, setResult] = useState<string | null>(null);
  return (
    <Card>
      <CardTitle>Customer data (DSGVO)</CardTitle>
      <p className="text-caption text-muted">
        Export everything stored about one customer, or anonymise it. Invoices and the audit trail
        are kept where the law requires; the report lists what was kept and why.
      </p>
      <div className="mt-3">
        <Label htmlFor="dsgvo-name">Customer name, exactly as stored</Label>
        <Input id="dsgvo-name" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="mt-3 flex gap-2">
        <Button
          disabled={!name.trim()}
          onClick={async () => {
            try {
              const data = await send<unknown>("POST", "/privacy/export", { customer_name: name });
              const url = URL.createObjectURL(
                new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
              );
              const a = document.createElement("a");
              a.href = url;
              a.download = "customer-export.json";
              a.click();
              URL.revokeObjectURL(url);
            } catch (e) {
              toast(errorText(e));
            }
          }}
        >
          Export
        </Button>
        <Button
          variant="danger"
          disabled={!name.trim()}
          onClick={async () => {
            if (!window.confirm(`Anonymise ${name}? This cannot be undone.`)) return;
            try {
              const r = await send<{ note: string }>("POST", "/privacy/anonymise", {
                customer_name: name,
              });
              setResult(r.note);
            } catch (e) {
              toast(errorText(e));
            }
          }}
        >
          Anonymise
        </Button>
      </div>
      {result && <p className="mt-3 text-caption">{result}</p>}
    </Card>
  );
}

export default function SettingsPage() {
  const me = useSession();
  const owner = atLeast(me, "owner");
  const { data: settings } = useData<Settings>("/settings");
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-4 lg:grid-cols-2">
        {owner && <WorkspaceCard />}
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
        {owner && <UsersCard />}
        {owner && <PrivacyCard />}
      </div>
    </>
  );
}
