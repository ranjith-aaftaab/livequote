"use client";
import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";

export function Drawer({
  open,
  onOpenChange,
  title,
  children,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  title: string;
  children: ReactNode;
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 bg-ink/30" />
        <D.Content className="fixed right-0 top-0 h-full w-full max-w-lg overflow-y-auto border-l border-border bg-surface p-6 shadow-soft">
          <div className="mb-4 flex items-start justify-between gap-4">
            <D.Title className="text-h2 font-semibold">{title}</D.Title>
            <D.Close aria-label="Close" className="rounded-input p-2 hover:bg-canvas">
              <X size={18} />
            </D.Close>
          </div>
          <D.Description className="sr-only">{title}</D.Description>
          {children}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
