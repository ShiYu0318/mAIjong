"use client";

import { GameButton } from "@/components/Game/GameButton";
import { TileImage } from "@/components/Hand/TileImage";
import { HintButton } from "@/components/HUD/HintPanel";
import { useT } from "@/lib/i18n";
import type { Action } from "@/lib/protocol";
import { tileName } from "@/lib/tiles";
import { useGame } from "@/store/gameStore";

const CHI_OFFSETS: Record<string, [number, number, number]> = {
  CHI_LOW: [-2, -1, 0],
  CHI_MID: [-1, 0, 1],
  CHI_HIGH: [0, 1, 2],
};

/** Tiles the hand would wait on after discarding the selected tile, with copies left. */
function WaitsPreview({ tile }: { tile: number }) {
  const t = useT();
  const waits = useGame((s) => s.waits[String(tile)]);
  if (!waits?.length) return null;
  const total = waits.reduce((n, [, left]) => n + left, 0);
  return (
    <div className="panel flex animate-pop-in items-center gap-2 px-3 py-2 short:py-1" aria-live="polite">
      <span className="text-sm font-black text-jade">{t("聽")}</span>
      {waits.map(([w, left]) => (
        <span key={w} className="flex flex-col items-center">
          <TileImage id={w} width={26} />
          <span className={`tabular text-xs font-black ${left === 0 ? "text-zhong" : "text-ivory"}`}>×{left}</span>
        </span>
      ))}
      <span className="text-xs text-mist">{t("共 {n} 張", { n: total })}</span>
    </div>
  );
}

/** Copies of a tile already visible on the table: every river and exposed meld. */
function SeenCount({ tile }: { tile: number }) {
  const t = useT();
  const view = useGame((s) => s.view);
  if (!view || tile >= 34) return null;
  let n = 0;
  for (const p of view.players) {
    n += p.discards.filter((x) => x === tile).length;
    for (const m of p.melds) n += m.tiles.filter((x) => x === tile).length;
  }
  return (
    <span className="panel flex animate-pop-in items-center gap-1.5 px-3 py-2 text-sm short:py-1 font-black">
      <TileImage id={tile} width={20} />
      {t("場上已見 {n} 張", { n })}
    </span>
  );
}

/** After declaring ready, the waits and copies left stay on screen (DESIGN.md §10). */
export function ReadyWaits() {
  const t = useT();
  const me = useGame((s) => (s.view && s.view.you !== null ? s.view.players[s.view.you] : null));
  const ended = useGame((s) => s.view?.phase === "ENDED");
  if (!me?.declared_ting || !me.waits?.length || ended) return null;
  const total = me.waits.reduce((n, [, left]) => n + left, 0);
  return (
    <div className="panel flex animate-pop-in items-center gap-2 px-3 py-2" role="status" aria-label={t("聽牌中")}>
      <span className="rounded-md bg-pink px-1.5 text-sm font-black">{t("聽牌中")}</span>
      {me.waits.map(([w, left]) => (
        <span key={w} className="flex flex-col items-center">
          <TileImage id={w} width={24} />
          <span className={`tabular text-xs font-black ${left === 0 ? "text-zhong" : "text-ivory"}`}>×{left}</span>
        </span>
      ))}
      <span className="text-xs text-mist">{t("共 {n} 張", { n: total })}</span>
    </div>
  );
}

/** What to do now, or facts about the selected tile; the left counterpart of the action bar. */
export function TileInfo() {
  const legal = useGame((s) => s.legal);
  const selected = useGame((s) => s.selected);
  const discarding = useGame((s) => s.view?.phase === "DISCARD");
  const t = useT();
  if (!legal.length) return null;
  if (selected !== null) {
    return (
      <div data-tile-info className="flex flex-wrap items-end gap-2 short:gap-1.5">
        {discarding && <WaitsPreview tile={selected} />}
        <SeenCount tile={selected} />
      </div>
    );
  }
  if (!discarding || legal.some((a) => a.action_type === "HU" || a.action_type === "KONG")) return null;
  return (
    <p data-play-help className="rounded-2xl bg-black/40 px-3 py-1.5 text-xs text-ivory-dim sm:text-sm">
      {t("點一張牌選取，再點一次打出。")}
      <span className="pointer-coarse:hidden">{t("鍵盤：← → 選牌、Enter 打出。")}</span>
    </p>
  );
}

export function ActionBar() {
  const legal = useGame((s) => s.legal);
  const selected = useGame((s) => s.selected);
  const view = useGame((s) => s.view);
  const act = useGame((s) => s.act);
  const deadline = useGame((s) => s.deadline);
  const send = useGame((s) => s.sender);
  const t = useT();
  if (!view || legal.length === 0) return null;

  const discardPhase = view.phase === "DISCARD";
  const find = (type: Action["action_type"], tile: number | null = null) =>
    legal.find((a) => a.action_type === type && (tile === null || a.tile === tile));
  const hu = find("HU");
  const pass = find("PASS");
  const pon = find("PON");
  const kongs = legal.filter((a) => a.action_type === "KONG");
  const chis = legal.filter((a) => a.action_type.startsWith("CHI"));
  const discard = selected !== null ? find("DISCARD", selected) : undefined;
  const ting = selected !== null ? find("TING", selected) : undefined;
  const lastTile = view.last_discard?.[1] ?? null;

  return (
    <div className="flex flex-wrap items-end justify-end gap-2 sm:gap-3 short:gap-2" role="group" aria-label={t("可執行的動作")}>
      <HintButton />
      {deadline !== null && (
        <GameButton variant="ghost" size="sm" onClick={() => send?.({ type: "EXTEND_TIME" })}>
          {t("延長 15 秒")}
        </GameButton>
      )}
      {chis.map((a) => (
        <GameButton key={a.action_type} variant="blue" size="lg" aria-keyshortcuts="C" className="animate-pop-in"
          onClick={() => act(a)}>
          {t("吃")}
          {lastTile !== null && (
            <span className="flex gap-[1px]">
              {CHI_OFFSETS[a.action_type].map((o) => <TileImage key={o} id={lastTile + o} width={22} />)}
            </span>
          )}
        </GameButton>
      ))}
      {pon && (
        <GameButton variant="green" size="lg" aria-keyshortcuts="P" className="animate-pop-in" onClick={() => act(pon)}>
          {t("碰")} {lastTile !== null ? tileName(lastTile) : ""}
        </GameButton>
      )}
      {kongs.map((a) => (
        <GameButton key={a.tile} variant="primary" size="lg" aria-keyshortcuts="K" className="animate-pop-in"
          onClick={() => act(a)}>
          {t("槓")} {tileName(a.tile as number)}
        </GameButton>
      ))}
      {ting && (
        <GameButton variant="pink" size="lg" aria-keyshortcuts="T" className="animate-pop-in" onClick={() => act(ting)}>
          {t("打出 {tile} 並宣告聽牌", { tile: tileName(selected as number) })}
        </GameButton>
      )}
      {discard && (
        <GameButton variant="blue" size="lg" aria-keyshortcuts="Enter" className="animate-pop-in" onClick={() => act(discard)}>
          {t("打出 {tile}", { tile: tileName(selected as number) })}
        </GameButton>
      )}
      {pass && (
        <GameButton variant="ghost" size="lg" aria-keyshortcuts="X" onClick={() => act(pass)}>
          {t("過")}
        </GameButton>
      )}
      {hu && (
        <GameButton variant="danger" size="xl" aria-keyshortcuts="H" className="animate-pulse-glow px-10 font-display"
          onClick={() => act(hu)}>
          {discardPhase ? t("自摸") : t("胡")}
        </GameButton>
      )}
    </div>
  );
}
