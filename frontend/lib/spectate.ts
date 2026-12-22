import type { GameView } from "./protocol";

/** A spectator's view turned so that `bottom` sits at the bottom edge. The server hides every
 * hand until the end of the hand; the bottom one is drawn as a row of face-down tiles, since
 * the canvas draws that seat from its tiles rather than from a count. */
export function seatView(view: GameView, bottom: number): GameView {
  if (view.phase === "ENDED") return { ...view, you: bottom };
  return {
    ...view,
    you: bottom,
    players: view.players.map((p) => ({
      ...p,
      hand: p.seat === bottom ? (Array(p.hand_count).fill(null) as unknown as number[]) : null,
    })),
  };
}
