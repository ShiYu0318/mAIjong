"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { RotateCcw } from "lucide-react";
import { GameButton } from "@/components/Game/GameButton";
import { ApiError, competition, type JoinResult, loadTicket, rooms, saveTicket } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { sfx } from "@/lib/sfx";
import { useGame } from "@/store/gameStore";

const COMPACT = "short:py-1.5 short:text-base";

/** What to do once the match is over: play again with the same people (private tables), look
 * for another match (quick match, arena), or go back to the lobby. */
export function MatchEndActions({ names }: { names: string[] }) {
  const room = useGame((s) => s.room);
  const seat = useGame((s) => s.seat);
  const vote = useGame((s) => s.rematch);
  const router = useRouter();
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!room) return null;

  const again: Record<string, { label: string; join: () => Promise<JoinResult> }> = {
    PRIVATE: {
      label: t("再來一場"),
      join: () => rooms.rematch(room.room_id, loadTicket(room.room_id)?.token ?? ""),
    },
    QUICK: { label: t("再配對一次"), join: () => rooms.quick() },
    ARENA: { label: t("再挑戰一次"), join: () => competition.joinHumanArena() },
  };
  const next = seat === null ? undefined : again[room.type];
  const accepted = seat !== null && !!vote?.accepted.includes(seat);
  const missed = !!vote?.started && !accepted;
  const others = (vote?.accepted ?? []).filter((x) => x !== seat);

  const play = async () => {
    if (!next) return;
    setBusy(true);
    setError(null);
    try {
      const j = await next.join();
      saveTicket(j.room.room_id, j);
      router.push(`/room/${j.room.room_id}`);
    } catch (e) {
      sfx.error();
      setError(!(e instanceof ApiError) ? t("連不上伺服器，請稍後再試。")
        : room.type === "PRIVATE" && e.status === 404 ? t("這一桌已經收掉了，請回大廳重新開桌。") : e.message);
      setBusy(false);
    }
  };

  return (
    <div className="border-t border-white/10 p-4 text-center short:p-2">
      {others.length > 0 && !error && (
        <p role="status" className="mb-3 animate-rise text-sm font-bold text-gold short:mb-1.5">
          {missed ? t("新的一桌已經開打了。")
            : t("{who} 想再來一場", { who: others.map((x) => names[x]).join(t("、")) })}
          {!missed && vote!.waiting.length > 1 && (
            <span className="ml-2 text-mist">{t("還有 {n} 人沒決定", { n: vote!.waiting.length })}</span>
          )}
        </p>
      )}
      {error && <p role="alert" className="mb-3 text-sm font-bold text-zhong short:mb-1.5">{error}</p>}
      <div className="flex flex-wrap items-center justify-center gap-3">
        {missed && (
          <Link href={`/room/${vote!.room_id}`} className={`btn-game btn-primary px-6 py-3 text-lg ${COMPACT}`}>{t("去看新的一桌")}</Link>
        )}
        {next && !missed && (          <GameButton size="lg" className={COMPACT} onClick={play} disabled={busy}>
            <RotateCcw size={20} strokeWidth={2.6} aria-hidden="true" />{busy ? t("準備中…") : next.label}
          </GameButton>
        )}
        <Link href="/" className={next
          ? "rounded-xl px-4 py-2.5 font-bold text-ivory-dim underline-offset-4 hover:text-ivory hover:underline short:py-1.5"
          : `btn-game btn-primary px-8 py-3 text-lg ${COMPACT}`}>{t("回大廳")}</Link>
        {seat !== null && <Link href="/profile#history" className="text-cyan underline">{t("檢討這場")}</Link>}
      </div>
    </div>
  );
}
