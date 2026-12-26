"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/field";
import { ApiError, get, send } from "@/lib/api";

function safeNext(): string {
  const next = new URLSearchParams(window.location.search).get("next") ?? "/";
  // only same-site paths; never follow an absolute or protocol-relative URL
  return next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [setupNeeded, setSetupNeeded] = useState(false);

  useEffect(() => {
    get<{ needed: boolean }>("/auth/setup-status")
      .then((s) => setSetupNeeded(s.needed))
      .catch(() => undefined);
  }, []);

  return (
    <Card>
      <h1 className="text-h2 font-semibold">Sign in to LiveQuote</h1>
      <form
        className="mt-4 space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await send("POST", "/auth/login", { email, password });
            window.location.href = safeNext();
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Sign-in failed. Try again.");
            setBusy(false);
          }
        }}
      >
        <div>
          <Label htmlFor="email">E-mail</Label>
          <Input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {error && (
          <p role="alert" className="text-caption text-danger">
            {error}
          </p>
        )}
        <Button type="submit" variant="primary" className="w-full" disabled={busy}>
          {busy ? "Signing in..." : "Sign in"}
        </Button>
      </form>
      {setupNeeded && (
        <p className="mt-4 text-caption text-muted">
          No account exists yet. <Link href="/setup">Create the owner account</Link> with the
          one-time token from the server log.
        </p>
      )}
    </Card>
  );
}
