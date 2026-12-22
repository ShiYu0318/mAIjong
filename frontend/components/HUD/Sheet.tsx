"use client";

import { X } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";
import { useT } from "@/lib/i18n";

/** A side sheet over the table, mounted only while open. A native modal dialog keeps focus
 * inside, closes on Esc and gives focus back to the button. */
export function Sheet({ label, title, onClose, wide = false, belowLg = false, children }: {
  label: string; title?: ReactNode; onClose: () => void; wide?: boolean;
  /** its content sits beside the table from `lg` up, so close when the window gets that wide */
  belowLg?: boolean; children: ReactNode;
}) {
  const t = useT();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
    if (!belowLg) return;
    const lg = window.matchMedia("(min-width: 64rem)");
    const close = () => ref.current?.close();
    lg.addEventListener("change", close);
    return () => lg.removeEventListener("change", close);
  }, [belowLg]);
  return (
    <dialog ref={ref} aria-label={label} onClose={onClose}
      onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}
      className={`fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none bg-transparent text-base text-ivory backdrop:bg-black/40 ${
        wide ? "w-[44rem] max-w-[95vw]" : "w-80 max-w-[85vw]"}`}>
      <div className="flex h-full flex-col gap-2 bg-felt p-3 whitespace-normal shadow-2xl">
        <div className="flex shrink-0 items-center justify-between gap-3">
          {title ? <h2 className="px-1 font-display text-xl font-black">{title}</h2> : <span />}
          <button type="button" onClick={() => ref.current?.close()} aria-label={t("關閉")}
            className="flex size-9 shrink-0 items-center justify-center rounded-full bg-black/25 hover:bg-black/40">
            <X size={18} strokeWidth={2.6} aria-hidden="true" />
          </button>
        </div>
        <div className="min-h-0 flex-1">{children}</div>
      </div>
    </dialog>
  );
}
