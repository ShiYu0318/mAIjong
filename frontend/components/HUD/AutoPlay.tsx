"use client";

import { useEffect, useState } from "react";
import { type AutoFlags, autoDecision } from "@/lib/autoPlay";
import { useT } from "@/lib/i18n";
import type { TableLayout } from "@/lib/tableLayout";
import { useAssist } from "@/store/assistStore";
import { useGame } from "@/store/gameStore";

/** Long enough to see what happened and switch the option off again. */
const DELAY_MS = 400;

const OPTIONS: { key: keyof AutoFlags; label: string; hint: string }[] = [
  { key: "win", label: "自動胡", hint: "能胡就胡" },
  { key: "pass", label: "不吃碰", hint: "吃、碰、槓都自動按過；能胡時會停下來。每手重設" },
  { key: "discard", label: "自動摸切", hint: "摸什麼打什麼；能胡或能槓時會關掉。每手重設" },
];

/** Switches in the free corner of the table, and the moves they make. Practice questions and
 * guided games are about choosing for yourself, so they have none. */
export function AutoPlay({ g }: { g: TableLayout }) {
  const allowed = useGame((s) => s.seat !== null && !!s.room && !s.room.scenario && !s.room.config.tutor);
  const load = useAssist((s) => s.load);
  useEffect(() => load(), [load]);
  return allowed ? <AutoSwitches g={g} /> : null;
}

function AutoSwitches({ g }: { g: TableLayout }) {
  const auto = useAssist((s) => s.auto);
  const setAuto = useAssist((s) => s.setAuto);
  const newHand = useAssist((s) => s.newHand);
  const legal = useGame((s) => s.legal);
  const online = useGame((s) => s.sender !== null);
  const gameId = useGame((s) => s.view?.game_id);
  const phase = useGame((s) => s.view?.phase);
  const turn = useGame((s) => s.view?.turn);
  const lastDraw = useGame((s) => s.view?.last_draw);
  const t = useT();
  const [pending, setPending] = useState(false);
  const over = phase === "ENDED";
  useEffect(() => newHand(), [gameId, over, newHand]);

  useEffect(() => {
    if (!online) return;
    const { action, stopDiscard } = autoDecision(auto, legal, useGame.getState().view);
    if (stopDiscard) setAuto("discard", false);
    if (!action) return;
    setPending(true);
    const id = setTimeout(() => {
      const st = useGame.getState();
      if (st.legal === legal) st.act(action);  // still the same request
    }, DELAY_MS);
    return () => {
      clearTimeout(id);
      setPending(false);
    };
  }, [auto, legal, online, phase, turn, lastDraw, setAuto]);

  return (
    <div role="group" aria-label={t("自動操作")} data-auto className="absolute top-2 right-2 z-10 flex flex-wrap justify-end gap-1.5 short:top-1.5 short:gap-1"
      style={{ maxWidth: (g.W - g.L) / 2 - g.rim - 12 }}>
      {OPTIONS.map(({ key, label, hint }) => (
        <button key={key} type="button" aria-pressed={auto[key]} title={t(hint)} onClick={() => setAuto(key, !auto[key])}
          className={`flex h-8 items-center gap-1.5 rounded-full px-3 text-xs font-black whitespace-nowrap transition-colors short:h-7 short:px-2.5 ${
            auto[key] ? `bg-gold text-ink ${pending ? "animate-pulse-glow" : ""}` : "bg-black/45 text-ivory-dim hover:bg-black/65 hover:text-ivory"}`}>
          <span aria-hidden="true" className={`size-2 rounded-full ${auto[key] ? "bg-ink" : "ring-1 ring-mist"}`} />
          {t(label)}
        </button>
      ))}
    </div>
  );
}
