"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { SearchX } from "lucide-react";
import { GameIcon } from "@/components/Game/GameIcon";

/** Full-page notice for something that doesn't exist (or can't be opened), with one way out; `action` is
 * something better to do than leave. */
export function MissingState({ title, message, href = "/", linkLabel, action }: {
  title: string; message?: string; href?: string; linkLabel: string; action?: ReactNode;
}) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center px-5 py-8 text-center">
      <span className="animate-float"><GameIcon icon={SearchX} tone="slate" size={96} /></span>
      <h1 className="mt-4 font-display text-4xl font-black sm:text-5xl">{title}</h1>
      {message && <p className="mt-4 leading-relaxed text-ivory-dim">{message}</p>}
      <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
        {action}
        <Link href={href} className={action ? "px-4 py-3 font-bold text-ivory-dim underline-offset-4 hover:text-ivory hover:underline"
          : "btn-game btn-primary px-8 py-3 text-lg"}>{linkLabel}</Link>
      </div>
    </main>
  );
}
