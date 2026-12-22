"use client";

import { Ellipsis, ListOrdered, MessageCircle, ScrollText } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { SoundToggle } from "@/components/Game/SoundToggle";
import { MatchRecord } from "@/components/HUD/MatchRecord";
import { Sheet } from "@/components/HUD/Sheet";
import { SideSheet } from "@/components/HUD/SidePanel";
import { typing } from "@/components/HUD/TableAccess";
import { TaiTable } from "@/components/HUD/TaiTable";
import { TAI_RULES, taiRulesSummary } from "@/lib/taiRules";
import { LocaleToggle } from "@/components/I18n/LocaleToggle";
import { PHRASES } from "@/content/phrases";
import { metNow } from "@/content/taiTable";
import { useT } from "@/lib/i18n";
import { useAssist } from "@/store/assistStore";
import { useGame } from "@/store/gameStore";

const ROUND = "flex size-9 items-center justify-center rounded-full bg-black/25 text-ivory hover:bg-black/40";
/** the server takes one phrase every 2 s */
const PHRASE_PAUSE_MS = 2100;

/** A header button with a small panel under it; a click elsewhere or Esc closes it. */
function Popover({ label, icon, width, className = "", children }: {
  label: string; icon: ReactNode; width: string; className?: string; children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const close = () => {
    if (root.current?.contains(document.activeElement)) button.current?.focus();
    setOpen(false);
  };
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();  // at the table Esc also means pass
      if (root.current?.contains(document.activeElement)) button.current?.focus();
      setOpen(false);
    };
    window.addEventListener("pointerdown", onDown);
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("pointerdown", onDown);
      window.removeEventListener("keydown", onKey, true);
    };
  }, [open]);
  return (
    <div ref={root} className={`relative ${className}`}>
      <button ref={button} type="button" onClick={() => setOpen(!open)} aria-expanded={open} aria-label={label} title={label} className={ROUND}>
        {icon}
      </button>
      {open && (
        <div role="group" aria-label={label} className={`panel absolute top-full right-0 mt-2 animate-pop-in p-3 whitespace-normal ${width}`}>
          {children(close)}
        </div>
      )}
    </div>
  );
}

function Phrases() {
  const send = useGame((s) => s.sender);
  const muted = useAssist((s) => s.bubblesMuted);
  const setMuted = useAssist((s) => s.setBubblesMuted);
  const t = useT();
  const [resting, setResting] = useState(false);
  useEffect(() => {
    if (!resting) return;
    const id = setTimeout(() => setResting(false), PHRASE_PAUSE_MS);
    return () => clearTimeout(id);
  }, [resting]);
  return (
    <Popover label={t("快捷用語")} width="w-64" icon={<MessageCircle size={18} strokeWidth={2.4} aria-hidden="true" />}>
      {(close) => (
        <>
          <div className="grid grid-cols-2 gap-2">
            {PHRASES.map((p) => (
              <button key={p.id} type="button" disabled={resting || !send}
                onClick={() => {
                  send?.({ type: "PHRASE", payload: { id: p.id } });
                  setResting(true);
                  close();
                }}
                className="rounded-xl bg-black/25 px-2 py-2 font-bold hover:bg-black/45 disabled:opacity-50">
                {t(p.text)}
              </button>
            ))}
          </div>
          <label className="mt-3 flex cursor-pointer items-center gap-2 text-sm text-mist">
            <input type="checkbox" checked={muted} onChange={(e) => setMuted(e.target.checked)} className="size-4 accent-gold" />
            {t("隱藏其他人的對話泡泡")}
          </label>
        </>
      )}
    </Popover>
  );
}

/** Right end of the table's header. Below `lg` only the things needed mid-hand keep their own
 * button; the rest folds into one menu. */
export function TableTools({ names }: { names: string[] }) {
  const seated = useGame((s) => s.seat !== null);
  const view = useGame((s) => s.view);
  const room = useGame((s) => s.room);
  const taiRules = room?.config.tai_rules ?? "gamesofa";
  const t = useT();
  // each opening is its own object: a dialog reports its closing a moment later, and that must
  // not close one opened again (B, B, B) in between
  const [sheet, setSheet] = useState<{ id: "tai" | "record"; key: number } | null>(null);
  const openings = useRef(0);
  const open = useCallback((id: "tai" | "record") => setSheet({ id, key: ++openings.current }), []);
  const close = () => setSheet((now) => (now === sheet ? null : now));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.key.toLowerCase() !== "b" || typing(e.target)) return;
      const shown = document.querySelector<HTMLDialogElement>("dialog[open]");
      if (!shown) open("tai");
      else if (shown.querySelector("[data-tai-table]")) shown.close();
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const items = [
    { id: "tai" as const, label: t("台數表"), icon: ScrollText, keys: "B" },
    { id: "record" as const, label: t("本場戰績"), icon: ListOrdered, keys: undefined },
  ];
  return (
    <div className="ml-auto flex items-center gap-2 sm:gap-3">
      {seated && <Phrases />}
      <SideSheet names={names} />
      <div className="hidden items-center gap-3 lg:flex">
        {items.map(({ id, label, icon: Icon, keys }) => (
          <button key={id} type="button" onClick={() => open(id)} aria-haspopup="dialog" aria-label={label}
            title={keys ? `${label} (${keys})` : label} aria-keyshortcuts={keys} className={ROUND}>
            <Icon size={18} strokeWidth={2.4} aria-hidden="true" />
          </button>
        ))}
        <SoundToggle /><LocaleToggle />
      </div>
      <Popover label={t("選單")} width="w-56" className="lg:hidden" icon={<Ellipsis size={18} strokeWidth={2.6} aria-hidden="true" />}>
        {(close) => (
          <div className="flex flex-col gap-2">
            {items.map(({ id, label, icon: Icon }) => (
              <button key={id} type="button" aria-haspopup="dialog"
                onClick={() => {
                  close();  // the menu button has the focus again before the sheet takes it
                  open(id);
                }}
                className="flex items-center gap-3 rounded-xl bg-black/25 px-3 py-2 text-left font-bold hover:bg-black/45">
                <Icon size={18} strokeWidth={2.4} aria-hidden="true" />{label}
              </button>
            ))}
            <div className="flex items-center justify-between gap-2"><SoundToggle /><LocaleToggle /></div>
          </div>
        )}
      </Popover>
      {sheet?.id === "tai" && (
        <Sheet key={sheet.key} wide label={t("台數表")} title={t("台數表")} onClose={close}>
          {taiRules !== "gamesofa" && (
            <p className="mb-3 text-sm font-bold text-gold">
              {t("台數規則：{name}（{list}）", { name: t(TAI_RULES[taiRules].label), list: taiRulesSummary(taiRules) ?? "" })}
            </p>
          )}
          <TaiTable met={metNow(view)} values={TAI_RULES[taiRules].values} />
        </Sheet>
      )}
      {sheet?.id === "record" && (
        <Sheet key={sheet.key} wide label={t("本場戰績")} title={t("本場戰績")} onClose={close}>
          <MatchRecord history={room?.match?.history ?? []} names={names} mySeat={view?.you ?? null} />
        </Sheet>
      )}
    </div>
  );
}
