"use client";
import {
  BarChart3,
  Boxes,
  CalendarRange,
  ClipboardCheck,
  FileText,
  Hammer,
  Home,
  Inbox,
  LayoutTemplate,
  Plus,
  Receipt,
  Search,
  Settings,
  Users,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { t } from "@/i18n";
import { cn } from "@/lib/cn";
import { Button } from "./ui/button";

const NAV = [
  { href: "/", label: "Home", icon: Home },
  { href: "/enquiries", label: "Enquiries", icon: Inbox },
  { href: "/quotes", label: "Quotes", icon: FileText },
  { href: "/site", label: "Site changes", icon: Hammer },
  { href: "/invoices", label: "Invoices", icon: Receipt },
  { href: "/materials", label: "Materials", icon: Boxes },
  { href: "/labour", label: "Labour and policies", icon: Users },
  { href: "/templates", label: "Templates", icon: LayoutTemplate },
  { href: "/capacity", label: "Capacity", icon: CalendarRange },
  { href: "/impact", label: "Impact", icon: BarChart3 },
  { href: "/proof", label: "Proof", icon: ClipboardCheck },
  { href: "/settings", label: "Settings", icon: Settings },
] as const;

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [query, setQuery] = useState("");
  return (
    <div className="flex min-h-screen">
      <nav aria-label="Main" className="hidden w-60 shrink-0 bg-ink px-3 py-5 text-white md:block">
        <Link href="/" className="mb-6 block px-3 text-h2 font-semibold">
          LiveQuote
        </Link>
        <ul className="space-y-0.5">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex items-center gap-3 rounded-input px-3 py-2 text-body",
                    active ? "bg-amber text-ink" : "text-white/80 hover:bg-white/10",
                  )}
                >
                  <Icon size={17} aria-hidden /> {t(label)}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-border bg-surface px-4 py-3 md:px-8">
          <form
            role="search"
            className="relative flex-1"
            onSubmit={(e) => {
              e.preventDefault();
              router.push(`/materials?q=${encodeURIComponent(query)}`);
            }}
          >
            <Search size={16} className="absolute left-3 top-3 text-muted" aria-hidden />
            <label htmlFor="global-search" className="sr-only">
              Search materials
            </label>
            <input
              id="global-search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search materials"
              className="w-full max-w-md rounded-input border border-border bg-canvas py-2 pl-9 pr-3 text-body"
            />
          </form>
          <Link href="/enquiries/new">
            <Button variant="primary">
              <Plus size={16} aria-hidden /> {t("New enquiry")}
            </Button>
          </Link>
          <span
            aria-label="ShopfitCo"
            className="flex h-10 w-10 items-center justify-center rounded-full bg-ink text-caption font-semibold text-white"
          >
            SC
          </span>
        </header>
        <main className="flex-1 px-4 py-6 md:px-8">{children}</main>
        <footer className="border-t border-border px-4 py-3 text-caption text-muted md:px-8">
          Prices are indicative reference values; customers and projects are fictional examples.
          Seminar artifact, FAU Erlangen-Nürnberg, Group 3.
        </footer>
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  sub,
  aside,
}: {
  title: string;
  sub?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-h1 font-semibold">{title}</h1>
        {sub && <p className="mt-1 text-body text-muted">{sub}</p>}
      </div>
      {aside}
    </div>
  );
}
