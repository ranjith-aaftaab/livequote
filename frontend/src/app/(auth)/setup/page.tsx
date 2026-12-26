"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/field";
import { ApiError, send } from "@/lib/api";

const FIELDS = [
  { id: "token", label: "One-time setup token (from the server log)", type: "text", auto: "off" },
  { id: "name", label: "Your name", type: "text", auto: "name" },
  { id: "email", label: "E-mail", type: "email", auto: "username" },
  {
    id: "password",
    label: "Password (at least 12 characters)",
    type: "password",
    auto: "new-password",
  },
] as const;

type Form = Record<(typeof FIELDS)[number]["id"], string>;

export default function SetupPage() {
  const [form, setForm] = useState<Form>({ token: "", name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Card>
      <h1 className="text-h2 font-semibold">Create the owner account</h1>
      <p className="mt-1 text-caption text-muted">
        This works once. The owner can then add managers, supervisors and viewers in Settings.
      </p>
      <form
        className="mt-4 space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await send("POST", "/auth/setup", form);
            window.location.href = "/settings";
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Setup failed. Try again.");
            setBusy(false);
          }
        }}
      >
        {FIELDS.map((f) => (
          <div key={f.id}>
            <Label htmlFor={f.id}>{f.label}</Label>
            <Input
              id={f.id}
              type={f.type}
              autoComplete={f.auto}
              required
              value={form[f.id]}
              onChange={(e) => setForm({ ...form, [f.id]: e.target.value })}
            />
          </div>
        ))}
        {error && (
          <p role="alert" className="text-caption text-danger">
            {error}
          </p>
        )}
        <Button type="submit" variant="primary" className="w-full" disabled={busy}>
          Create owner account
        </Button>
      </form>
    </Card>
  );
}
