"use client";

import { type CSSProperties, useEffect, useState } from "react";
import { chatText } from "@/content/phrases";
import { useT } from "@/lib/i18n";
import { type TableLayout, relSeat, seatCorner } from "@/lib/tableLayout";
import { useAssist } from "@/store/assistStore";
import { useGame } from "@/store/gameStore";

const SHOW_MS = 3000;
const GAP = 9;

/** Where a bubble hangs: over the panel of its seat, or under it when that is the screen's
 * top edge. That keeps it off the hand, the action buttons and the panel itself. */
function place(rel: number, g: TableLayout, overResult: boolean): { style: CSSProperties; below: boolean; tail: string } {
  const p = seatCorner(rel, g);
  const below = rel === 2 || (g.handRows === 2 && rel !== 0);
  // the result hides the panels: at the very edge the bubble clears its headline
  const vertical = rel === 2 && overResult ? { top: 4 } : below ? { top: p.y + g.panelH / 2 + GAP } : { bottom: g.H - (p.y - g.panelH / 2) + GAP };
  if (rel === 1) return { below, tail: "right-5", style: { ...vertical, right: g.W - (p.x + g.panelW / 2), maxWidth: g.panelW } };
  if (rel === 3) return { below, tail: "left-5", style: { ...vertical, left: p.x - g.panelW / 2, maxWidth: g.panelW } };
  return { below, tail: "left-1/2 -ml-1.5", style: { ...vertical, left: p.x, translate: "-50% 0",
    // the action buttons may rise on either side of our own panel, so no wider than that
    maxWidth: rel === 0 ? g.panelW : Math.max(180, g.L * 0.6) } };
}

/** What each player last said, for a few seconds beside their seat. */
export function SeatBubbles({ g, me, names }: { g: TableLayout; me: number; names: string[] }) {
  const chat = useGame((s) => s.chat);
  const mySeat = useGame((s) => s.seat);
  const showingResult = useGame((s) => s.win !== null || s.drawn || s.gameEnd !== null);
  const muted = useAssist((s) => s.bubblesMuted);
  const t = useT();
  const [now, setNow] = useState(() => Date.now());
  const last = chat.at(-1)?.at ?? 0;
  useEffect(() => {
    setNow(Date.now());
    const live = useGame.getState().chat.map((c) => c.at + SHOW_MS - Date.now()).filter((ms) => ms > 0);
    const timers = live.map((ms) => setTimeout(() => setNow(Date.now()), ms + 10));
    return () => timers.forEach(clearTimeout);
  }, [last, chat.length]);
  // a line newer than the last tick is fresh too: the effect has not run yet
  const fresh = chat.filter((c) => c.at + SHOW_MS > now && (!muted || c.seat === mySeat));
  const latest = [0, 1, 2, 3].flatMap((seat) => fresh.findLast((c) => c.seat === seat) ?? []);
  return (
    <div role="log" aria-label={t("對話泡泡")}>
      {latest.map((c) => {
        const rel = relSeat(c.seat, me);
        const { style, below, tail } = place(rel, g, showingResult);
        return (
          // the result lies over the table: show what the others say about it on top, but keep
          // our own words behind it, where its buttons are
          <div key={`${c.seat}-${c.at}`} data-bubble={rel} style={style}
            className={`absolute w-max ${showingResult && rel !== 0 ? "z-[25]" : ""}`}>
            <div className="relative animate-pop-in rounded-2xl bg-ivory px-3 py-1.5 text-sm font-bold text-ink shadow-lg short:px-2.5 short:py-1 short:text-xs">
              <span className="sr-only">{t("{user}：", { user: names[c.seat] ?? "" })}</span>
              <span className="line-clamp-2 break-words">{chatText(c, t)}</span>
              <span aria-hidden="true" className={`absolute size-3 rotate-45 bg-ivory ${tail} ${below ? "-top-1" : "-bottom-1"}`} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
