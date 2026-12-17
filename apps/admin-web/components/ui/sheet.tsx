"use client";

import { cn } from "@/lib/utils";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type * as React from "react";

export const Sheet = Dialog.Root;

/** `overlay={false}` makes a side panel: the page behind it stays bright and usable. */
export function SheetContent({
  className,
  title,
  children,
  overlay = true,
  ...props
}: React.ComponentProps<typeof Dialog.Content> & { title: string; overlay?: boolean }) {
  return (
    <Dialog.Portal>
      {overlay ? <Dialog.Overlay className="fixed inset-0 z-40 bg-black/50 backdrop-blur-sm" /> : null}
      <Dialog.Content
        aria-describedby={undefined}
        className={cn(
          "glass fixed inset-y-0 right-0 z-50 w-full max-w-md overflow-y-auto border-l p-6 shadow-2xl",
          "bg-[var(--card)] transition-transform duration-200",
          className,
        )}
        {...props}
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <Dialog.Title className="text-lg font-semibold">{title}</Dialog.Title>
          <Dialog.Close aria-label="Close" className="rounded-xl p-1.5 text-muted hover:bg-ink/5 hover:text-ink">
            <X size={16} />
          </Dialog.Close>
        </div>
        {children}
      </Dialog.Content>
    </Dialog.Portal>
  );
}
