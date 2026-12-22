/** What the automatic options would do with the current request. Pure, so it can be tested
 * without a table; components/HUD/AutoPlay.tsx carries it out. */
import type { Action, GameView } from "./protocol";

export interface AutoFlags {
  /** 自動胡: take every win */
  win: boolean;
  /** 不吃碰: pass on chi, pon and kong calls */
  pass: boolean;
  /** 自動摸切: discard the tile just drawn */
  discard: boolean;
}

export interface AutoDecision {
  action: Action | null;
  /** 自動摸切 must switch itself off: the player has something to decide */
  stopDiscard: boolean;
}

const WAIT: AutoDecision = { action: null, stopDiscard: false };

export function autoDecision(flags: AutoFlags, legal: Action[],
  view: Pick<GameView, "phase" | "turn" | "last_draw" | "you"> | null): AutoDecision {
  if (!view || view.you === null || !legal.length || view.phase === "ENDED") return WAIT;
  const find = (type: Action["action_type"]) => legal.find((a) => a.action_type === type);
  const hu = find("HU");
  // a possible win is never passed on or discarded away
  if (hu) return flags.win ? { action: hu, stopDiscard: false } : { action: null, stopDiscard: flags.discard };
  const pass = find("PASS");
  if (pass && flags.pass) return { action: pass, stopDiscard: false };
  if (!flags.discard) return WAIT;
  if (find("KONG")) return { action: null, stopDiscard: true };
  if (view.phase !== "DISCARD" || view.turn !== view.you || view.last_draw === null) return WAIT;
  const drawn = legal.find((a) => a.action_type === "DISCARD" && a.tile === view.last_draw);
  return drawn ? { action: drawn, stopDiscard: false } : WAIT;
}
