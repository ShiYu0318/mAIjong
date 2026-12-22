"use client";

import { ArrowLeftRight, Eye } from "lucide-react";
import { GameButton } from "@/components/Game/GameButton";
import { useT } from "@/lib/i18n";
import { useGame } from "@/store/gameStore";

/** Says that we only watch, in the place where a player gets help. */
export function SpectatorBanner({ names }: { names: string[] }) {
  const from = useGame((s) => s.watchSeat);
  const t = useT();
  return (
    <p role="status" className="flex max-w-full items-center gap-2 rounded-2xl bg-black/60 px-4 py-2 text-sm short:px-3 short:py-1">
      <Eye size={18} strokeWidth={2.6} className="shrink-0 text-cyan" aria-hidden="true" />
      <span className="shrink-0 font-black">{t("觀戰中")}</span>
      <span className="truncate text-mist">{t("從 {who} 的座位看", { who: names[from] ?? "" })}</span>
    </p>
  );
}

/** Moves the next player round the table to the bottom edge. */
export function SeatSwitch() {
  const from = useGame((s) => s.watchSeat);
  const watchFrom = useGame((s) => s.watchFrom);
  const t = useT();
  return (
    <GameButton variant="ghost" size="sm" onClick={() => watchFrom((from + 1) % 4)}>
      <ArrowLeftRight size={16} strokeWidth={2.6} aria-hidden="true" />{t("換個座位看")}
    </GameButton>
  );
}

/** How many people are watching, shown to everyone at the table; nothing when nobody is. */
export function SpectatorCount() {
  const n = useGame((s) => s.room?.spectators ?? 0);
  const t = useT();
  if (!n) return null;
  const label = t("{n} 人觀戰", { n });
  return (
    <span data-spectators role="img" aria-label={label} title={label} className="tabular flex items-center gap-1 text-cyan">
      <Eye size={16} strokeWidth={2.6} aria-hidden="true" />{n}
    </span>
  );
}
