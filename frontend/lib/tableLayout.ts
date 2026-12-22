/** Table geometry shared by the Pixi canvas and the DOM overlays (seat panels, compass). */
import { TILE_H, TILE_W } from "./tilePainter";

export interface TableLayout {
  W: number;
  H: number;
  /** side of the square playing area */
  L: number;
  cx: number;
  cy: number;
  handW: number;
  handH: number;
  /** discard (river) tile size */
  sd: number;
  sdH: number;
  /** Narrow or short screen: compact player panels. */
  compact: boolean;
  /** 2 on portrait phones: one row of 17 tiles would leave each about 20 px, too small to tap */
  handRows: 1 | 2;
  /** height of the whole hand area at the bottom (rows, gaps and margin) */
  handBlock: number;
  /** width of the wooden rim around the playing area */
  rim: number;
  /** player panel size; the side panels fit between the rim and the screen edge */
  panelW: number;
  panelH: number;
  /** landscape phones: a panel is one line, so the short side goes to the table */
  panelLine: boolean;
}

/** Space between the rim and a player panel. */
const PANEL_GAP = 6;
const EDGE = 4;

export function tableLayout(W: number, H: number): TableLayout {
  const compact = W < 640 || H < 560;
  if (compact && H > W * 0.8) {
    // portrait phone: the hand in two rows of about nine (tiles near fingertip size); there is
    // no room beside the table, so the other three players line up above it
    // (smaller still when a panel below the table takes part of the height)
    const handW = Math.min(52, (W - 16) / 9.6, H * 0.085);
    const handH = (handW * TILE_H) / TILE_W;
    const handBlock = handH * 2 + 6 + 18;
    const rim = 8;
    const panelH = 38;
    const panelW = Math.min(168, (W - EDGE * 2 - 12) / 3);
    const top = EDGE + panelH + PANEL_GAP + rim;
    // below: our panel, and the lift of a selected tile
    const bottom = handBlock + rim + PANEL_GAP + panelH + handH * 0.28 + EDGE;
    const L = Math.max(110, Math.min(W - 24, H - top - bottom));
    const sd = L / 22;
    return { W, H, L, cx: W / 2, cy: top + L / 2, handW, handH, sd, sdH: (sd * TILE_H) / TILE_W,
      compact, handRows: 2, handBlock, rim, panelW, panelH, panelLine: false };
  }
  const handW = Math.min(62, Math.max(28, (W - 48) / 21), compact ? Math.max(28, H * 0.11) : 62);
  const handH = (handW * TILE_H) / TILE_W;
  const handBlock = handH + 18;
  const rim = compact ? 8 : 14;
  const panelH = compact ? 28 : 60;
  const top = EDGE + panelH + PANEL_GAP + rim;
  // a selected tile rises by 0.28 of its height; our panel stays clear of it
  const bottom = handBlock + handH * 0.28 + EDGE + panelH + PANEL_GAP + rim;
  const beside = PANEL_GAP + rim + EDGE;
  const panelW = compact ? Math.max(100, Math.min(176, (W - (H - top - bottom)) / 2 - beside)) : 168;
  const L = Math.max(120, Math.min(W - (panelW + beside) * 2, H - top - bottom));
  const cx = W / 2;
  const cy = top + L / 2;
  const sd = compact ? L / 22 : Math.max(8, L / 22);
  return { W, H, L, cx, cy, handW, handH, sd, sdH: (sd * TILE_H) / TILE_W, compact,
    handRows: 1, handBlock, rim, panelW, panelH, panelLine: compact };
}

/** Seat position relative to the viewer: 0 bottom (you), 1 right, 2 top, 3 left. */
export const relSeat = (seat: number, me: number) => (seat - me + 4) % 4;

/** Player panels stay outside the wooden rim, centered on each edge; on portrait phones the
 * left and right players sit at the ends of the row above the table. */
export function seatCorner(rel: number, g: TableLayout): { x: number; y: number } {
  const out = g.L / 2 + g.rim + PANEL_GAP;
  const top = g.cy - out - g.panelH / 2;
  if (g.handRows === 2 && rel % 2 === 1) {
    const x = EDGE + g.panelW / 2;
    return { x: rel === 1 ? g.W - x : x, y: top };
  }
  return [
    { x: g.cx, y: g.cy + out + g.panelH / 2 },
    { x: g.cx + out + g.panelW / 2, y: g.cy },
    { x: g.cx, y: top },
    { x: g.cx - out - g.panelW / 2, y: g.cy },
  ][rel];
}

/** Width of the free strip on either side of our own panel, above the hand: action buttons
 * on the right, tile info on the left. */
export const besideMyPanel = (g: TableLayout) => g.W / 2 - g.panelW / 2 - 12 - 8;

/** Where a seat's call stamp appears (in front of that player's river). */
export function seatStamp(rel: number, g: TableLayout): { x: number; y: number } {
  const d = g.L * 0.22;
  return [
    { x: g.cx, y: g.cy + d },
    { x: g.cx + d, y: g.cy },
    { x: g.cx, y: g.cy - d },
    { x: g.cx - d, y: g.cy },
  ][rel];
}
