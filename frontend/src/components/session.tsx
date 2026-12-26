"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { get, send } from "@/lib/api";

export type Role = "viewer" | "supervisor" | "manager" | "owner";
export type Me = { id: string; email: string; name: string; role: Role; demo: boolean };

const RANK: Record<Role, number> = { viewer: 0, supervisor: 1, manager: 2, owner: 3 };

const SessionContext = createContext<Me | null>(null);

export function atLeast(me: Me | null, role: Role): boolean {
  return me !== null && RANK[me.role] >= RANK[role];
}

export function useSession(): Me | null {
  return useContext(SessionContext);
}

// Loads the signed-in user once. A 401 redirects to /login inside the API client.
export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    get<Me>("/auth/me")
      .then(setMe)
      .catch(() => setMe(null));
  }, []);
  if (me === null) {
    return (
      <div className="flex min-h-screen items-center justify-center text-body text-muted">
        Checking your sign-in...
      </div>
    );
  }
  return <SessionContext.Provider value={me}>{children}</SessionContext.Provider>;
}

export async function signOut(): Promise<void> {
  try {
    await send("POST", "/auth/logout");
  } finally {
    window.location.href = "/login";
  }
}
