/**
 * Procedural tile artwork drawn with Canvas 2D so the page's calligraphic web font
 * applies to the printed characters. The same canvases back PixiJS textures and
 * DOM <img> previews.
 */
import { DRAGONS, FLOWERS, NUMERALS, WINDS } from "./tiles";

export const TILE_W = 60;
export const TILE_H = 80;
const DEPTH = 11; // coloured back layer visible below the face: the tile's thickness

/** Tile-back colours (cosmetic, SPEC design 8.6): [light, dark, edge]. */
export const TILE_BACKS = {
  jade: ["#2fbf8f", "#13805d", "#0c5a41"],
  sapphire: ["#4f8dff", "#2453c9", "#173a8f"],
  rouge: ["#ff6b81", "#c9284a", "#8e1832"],
  gilded: ["#ffd76a", "#d99a1b", "#9a6a0c"],
  midnight: ["#5a5f86", "#2a2e4c", "#171a30"],
} as const;
export type TileBack = keyof typeof TILE_BACKS;

let currentBack: TileBack = "jade";

/** Switch the back colour used for new tiles (cached canvases are keyed by it). */
export function setTileBack(back: TileBack) {
  currentBack = back in TILE_BACKS ? back : "jade";
}

export function tileBack(): TileBack {
  return currentBack;
}

const C = {
  face: "#fffdf6",
  faceLow: "#efe6cf",
  faceEdge: "#d8cdb0",
  mid: "#ffffff",
  ink: "#1b1d33",
  red: "#d0213f",
  green: "#13805d",
  blue: "#2453c9",
};

const FACE = { x: 4, y: 4, w: TILE_W - 8, h: TILE_H - DEPTH - 8 };

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number,
  r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function body(ctx: CanvasRenderingContext2D, faceUp: boolean) {
  const [light, dark, edge] = TILE_BACKS[currentBack];
  const w = TILE_W - 2;
  const faceH = TILE_H - DEPTH - 2;
  // soft contact shadow
  ctx.save();
  ctx.shadowColor = "rgba(5, 6, 25, 0.35)";
  ctx.shadowBlur = 3;
  ctx.shadowOffsetY = 1.5;
  roundRect(ctx, 1, DEPTH, w, TILE_H - DEPTH - 1.5, 8);
  ctx.fillStyle = dark;
  ctx.fill();
  ctx.restore();
  // coloured back layer (the thickness), lighter towards the top
  const backGrad = ctx.createLinearGradient(0, DEPTH, 0, TILE_H);
  backGrad.addColorStop(0, light);
  backGrad.addColorStop(1, dark);
  roundRect(ctx, 1, DEPTH, w, TILE_H - DEPTH - 1.5, 8);
  ctx.fillStyle = backGrad;
  ctx.fill();
  ctx.strokeStyle = edge;
  ctx.lineWidth = 1;
  ctx.stroke();
  // thin white middle layer
  roundRect(ctx, 1, 2.5, w, faceH + 2, 8);
  ctx.fillStyle = faceUp ? C.mid : light;
  ctx.fill();
  // face
  roundRect(ctx, 1, 1, w, faceH, 8);
  if (faceUp) {
    const g = ctx.createLinearGradient(0, 1, 0, faceH);
    g.addColorStop(0, C.face);
    g.addColorStop(1, C.faceLow);
    ctx.fillStyle = g;
  } else {
    const g = ctx.createLinearGradient(0, 1, 0, faceH);
    g.addColorStop(0, light);
    g.addColorStop(1, dark);
    ctx.fillStyle = g;
  }
  ctx.fill();
  ctx.strokeStyle = faceUp ? C.faceEdge : edge;
  ctx.lineWidth = 1;
  ctx.stroke();
  // top highlight
  ctx.beginPath();
  ctx.moveTo(9, 2.6);
  ctx.lineTo(TILE_W - 9, 2.6);
  ctx.strokeStyle = "rgba(255,255,255,0.85)";
  ctx.lineWidth = 1.2;
  ctx.stroke();
}

function backEmblem(ctx: CanvasRenderingContext2D, font: string) {
  const faceH = TILE_H - DEPTH - 2;
  const cx = TILE_W / 2;
  const cy = faceH / 2 + 1;
  ctx.beginPath();
  ctx.arc(cx, cy, 13, 0, Math.PI * 2);
  ctx.strokeStyle = "rgba(255,255,255,0.35)";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  text(ctx, "麥", cx, cy + 1, 16, "rgba(255,255,255,0.55)", font);
}

/** Run `draw` with the origin at the face's top-left, so layouts read in face pixels. */
function inFace(ctx: CanvasRenderingContext2D, draw: () => void) {
  ctx.save();
  ctx.translate(FACE.x, FACE.y);
  draw();
  ctx.restore();
}

// 筒 and 條 share one palette: deep green, near-black and red.
const SUIT = { g: "#1d6e35", k: "#1b1b1b", r: "#d3172c" } as const;
type Ink = keyof typeof SUIT;

type Spot = [number, number, Ink];

/**
 * 筒 centres in face pixels (face is 52 × 61). Every coin is the same wheel; 2 to 5
 * print it a touch larger than 6 to 9, as on the reference set.
 */
const DOTS: Record<number, Spot[]> = {
  2: [[26, 16.5, "g"], [26, 44.5, "k"]],
  3: [[12.5, 12.5, "g"], [26, 30.5, "r"], [39.5, 48.5, "k"]],
  4: [[15, 17, "g"], [37, 17, "k"], [15, 44, "k"], [37, 44, "g"]],
  5: [[13, 12, "g"], [39, 12, "k"], [26, 30.5, "r"], [13, 49, "k"], [39, 49, "g"]],
  6: [[16, 10, "g"], [36, 10, "g"], [16, 33, "r"], [36, 33, "r"], [16, 51, "r"], [36, 51, "r"]],
  7: [[11, 8.5, "g"], [26, 15, "g"], [41, 21.5, "g"],
      [16, 37, "r"], [36, 37, "r"], [16, 52.5, "r"], [36, 52.5, "r"]],
  8: [16, 36].flatMap((x) => [7.7, 22.9, 38.1, 53.3].map((y): Spot => [x, y, "k"])),
  9: ([[9.5, "g"], [30.5, "r"], [51.5, "k"]] as const).flatMap(([y, ink]) =>
      [9.5, 26, 42.5].map((x): Spot => [x, y, ink])),
};

/** 2 and 3 have room for bigger coins, so they print them larger. */
const COIN_R: Record<number, number> = { 2: 12, 3: 10.5 };

function circles(ctx: CanvasRenderingContext2D, n: number) {
  inFace(ctx, () => {
    if (n === 1) bigCoin(ctx, 26, 30.5);
    else for (const [x, y, ink] of DOTS[n]) coin(ctx, x, y, COIN_R[n] ?? (n <= 5 ? 8.2 : 7.4), SUIT[ink]);
  });
}

/** A solid coin with six round white petals around its hub: a spoked wheel. */
function coin(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = color;
  ctx.fill();
  petals(ctx, x, y, r * 0.54, r * 0.2, r * 0.16, 6, -Math.PI / 2);
}

/** `count` white oval petals, `along` long radially and `across` wide, at radius `at`. */
function petals(ctx: CanvasRenderingContext2D, x: number, y: number, at: number, along: number,
  across: number, count: number, offset: number) {
  ctx.fillStyle = C.face;
  for (let i = 0; i < count; i++) {
    const a = offset + (i * Math.PI * 2) / count;
    ctx.beginPath();
    ctx.ellipse(x + Math.cos(a) * at, y + Math.sin(a) * at, along, across, a, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** 一筒: green rim, a band of twelve white petals, and a red flower in the middle. */
function bigCoin(ctx: CanvasRenderingContext2D, x: number, y: number) {
  ctx.beginPath();
  ctx.arc(x, y, 20, 0, Math.PI * 2);
  ctx.lineWidth = 2.2;
  ctx.strokeStyle = SUIT.g;
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(x, y, 16.6, 0, Math.PI * 2);
  ctx.fillStyle = SUIT.g;
  ctx.fill();
  petals(ctx, x, y, 12.2, 3.5, 1.75, 12, 0);
  ctx.beginPath();
  ctx.arc(x, y, 7.6, 0, Math.PI * 2);
  ctx.fillStyle = C.face;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(x, y, 6.6, 0, Math.PI * 2);
  ctx.fillStyle = SUIT.r;
  ctx.fill();
  petals(ctx, x, y, 3.6, 1.9, 1.5, 4, Math.PI / 4);
}

/**
 * 條 sticks in face pixels: one length per tile, then [x, y, ink] for each upright stick
 * centred there. Tiles with two rows print the stick a little longer than those with three.
 */
const STICKS: Record<number, [number, Spot[]]> = {
  2: [23, [[26, 17.5, "g"], [26, 44, "k"]]],
  3: [23, [[26, 17.5, "g"], [15, 44, "g"], [37, 44, "g"]]],
  4: [23, [[15, 17.5, "g"], [37, 17.5, "k"], [15, 44, "k"], [37, 44, "g"]]],
  5: [21, [[12, 11.5, "g"], [40, 11.5, "k"], [26, 30.5, "r"], [12, 49.5, "k"], [40, 49.5, "g"]]],
  6: [23, ([[17.5, "k"], [44, "g"]] as const).flatMap(([y, ink]) =>
      [12, 26, 40].map((x): Spot => [x, y, ink]))],
  7: [18.5, [[26, 9.5, "r"], ...[30.5, 51.5].flatMap((y) =>
      ([[12, "g"], [26, "k"], [40, "g"]] as const).map(([x, ink]): Spot => [x, y, ink]))]],
  9: [18.5, ([[12, "g"], [26, "r"], [40, "k"]] as const).flatMap(([x, ink]) =>
      [9.5, 30.5, 51.5].map((y): Spot => [x, y, ink]))],
};

/**
 * 1 is a red line-drawn bird on a green branch. 8 is a black W over a green M. The rest
 * are beaded sticks in green, black and red.
 */
function bamboo(ctx: CanvasRenderingContext2D, n: number) {
  inFace(ctx, () => {
    if (n === 1) bird(ctx);
    else if (n === 8) {
      chain(ctx, [[10, 7.5], [10, 24.5], [26, 8.5], [42, 24.5], [42, 7.5]], SUIT.k);
      chain(ctx, [[10, 53.5], [10, 36.5], [26, 52.5], [42, 36.5], [42, 53.5]], SUIT.g);
    } else {
      const [len, spots] = STICKS[n];
      for (const [x, y, ink] of spots) stick(ctx, x, y - len / 2, x, y + len / 2, SUIT[ink]);
    }
  });
}

/**
 * One continuous beaded chain through pts: a single cord, a bead at each end and exactly one
 * shared bead at every corner, with the beads between spaced evenly along each leg.
 */
function chain(ctx: CanvasRenderingContext2D, pts: [number, number][], color: string) {
  const endR = 3.5;
  const midR = 2.95;
  const beads: { x: number; y: number; a: number; big: boolean }[] = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    const a = Math.atan2(y1 - y0, x1 - x0);
    const n = Math.max(2, Math.round(Math.hypot(x1 - x0, y1 - y0) / 5.2));
    for (let j = i === 0 ? 0 : 1; j <= n; j++) {
      const t = j / n;
      beads.push({ x: x0 + (x1 - x0) * t, y: y0 + (y1 - y0) * t, a, big: j === 0 || j === n });
    }
  }
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = color;
  ctx.lineWidth = 4.6;
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (const [x, y] of pts.slice(1)) ctx.lineTo(x, y);
  ctx.stroke();
  ctx.fillStyle = color;
  for (const b of beads) {
    ctx.beginPath();
    ctx.arc(b.x, b.y, b.big ? endR : midR, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = C.face;
  for (const b of beads) {
    ctx.beginPath();
    if (b.big) ctx.arc(b.x, b.y, 1.75, 0, Math.PI * 2);
    else ctx.ellipse(b.x, b.y, 1.65, 1.15, b.a, 0, Math.PI * 2);
    ctx.fill();
  }
}

/**
 * One stick from (x0, y0) to (x1, y1): a coloured cord strung with white beads,
 * the end beads a little larger than the ones between.
 */
function stick(ctx: CanvasRenderingContext2D, x0: number, y0: number, x1: number, y1: number,
  color: string) {
  const len = Math.hypot(x1 - x0, y1 - y0);
  const endR = 3.5;
  const midR = 2.95;
  const span = len - endR * 2;
  const beads = Math.max(3, Math.round(span / 5.2) + 1);
  ctx.save();
  ctx.translate(x0, y0);
  ctx.rotate(Math.atan2(y1 - y0, x1 - x0) - Math.PI / 2);
  // Along +y now, from 0 to len.
  ctx.lineCap = "round";
  ctx.strokeStyle = color;
  ctx.lineWidth = 4.6;
  ctx.beginPath();
  ctx.moveTo(0, endR);
  ctx.lineTo(0, len - endR);
  ctx.stroke();
  ctx.fillStyle = color;
  const at = (i: number) => endR + (span * i) / (beads - 1);
  for (let i = 0; i < beads; i++) {
    const end = i === 0 || i === beads - 1;
    ctx.beginPath();
    ctx.arc(0, at(i), end ? endR : midR, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = C.face;
  for (let i = 0; i < beads; i++) {
    const end = i === 0 || i === beads - 1;
    ctx.beginPath();
    if (end) ctx.arc(0, at(i), 1.75, 0, Math.PI * 2);
    else ctx.ellipse(0, at(i), 1.15, 1.65, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** 一條: a red horned bird in outline, perched on a curling green branch. */
function bird(ctx: CanvasRenderingContext2D) {
  ctx.lineJoin = "round";
  ctx.lineCap = "round";

  // Branch and hanging fronds.
  ctx.strokeStyle = SUIT.g;
  ctx.lineWidth = 1.7;
  ctx.beginPath();
  ctx.moveTo(6, 41);
  ctx.bezierCurveTo(16, 36, 30, 38, 38, 31);
  ctx.bezierCurveTo(42, 27.5, 46, 28, 45.5, 31);
  ctx.quadraticCurveTo(45, 33, 42.5, 32);
  ctx.stroke();
  ctx.lineWidth = 1.3;
  ctx.beginPath();
  ctx.moveTo(19, 38.5);
  ctx.bezierCurveTo(17, 45, 21, 50, 25, 57);
  ctx.moveTo(24, 38.2);
  ctx.quadraticCurveTo(23, 44, 26, 48);
  ctx.moveTo(29, 37);
  ctx.quadraticCurveTo(29.5, 42, 32, 44.5);
  ctx.moveTo(13, 39.5);
  ctx.quadraticCurveTo(11, 43, 12, 46);
  ctx.stroke();
  ctx.lineWidth = 0.9;
  ctx.beginPath();
  for (const x of [9, 12, 16]) {
    ctx.moveTo(x, 40.5 - (x - 9) * 0.2);
    ctx.lineTo(x - 2.2, 37.6 - (x - 9) * 0.2);
  }
  ctx.stroke();

  // Body: an egg leaning left, its tail resting on the branch.
  const red = SUIT.r;
  ctx.strokeStyle = red;
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.moveTo(27, 19.5);
  ctx.bezierCurveTo(21, 22, 16, 29, 14.5, 37);
  ctx.bezierCurveTo(21, 37, 29.5, 36, 33, 31);
  ctx.bezierCurveTo(35.5, 27.5, 36, 23, 35, 19.5);
  ctx.stroke();
  // Wing feathers.
  ctx.lineWidth = 1.05;
  ctx.beginPath();
  for (const [sx, sy, ex, ey] of [[24, 24.5, 31, 31], [22, 28, 28, 34], [27, 22, 33, 27]]) {
    ctx.moveTo(sx, sy);
    ctx.quadraticCurveTo((sx + ex) / 2 + 2, (sy + ey) / 2 - 2, ex, ey);
  }
  ctx.stroke();
  ctx.fillStyle = red;
  for (const [x, y] of [[20.5, 27], [19, 30.2], [17.8, 33.4]]) {
    ctx.beginPath();
    ctx.arc(x, y, 0.85, 0, Math.PI * 2);
    ctx.fill();
  }
  // Head: a round face under two straight horn tufts, with one large eye.
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.arc(31, 14.5, 5.6, 0, Math.PI * 2);
  ctx.stroke();
  ctx.lineWidth = 1.9;
  ctx.beginPath();
  ctx.moveTo(27, 10.2);
  ctx.lineTo(19.5, 4.5);
  ctx.moveTo(35, 10.2);
  ctx.lineTo(43, 5.5);
  ctx.stroke();
  ctx.lineWidth = 1.3;
  ctx.beginPath();
  ctx.arc(31.6, 14.6, 2.5, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(31.8, 14.6, 1.1, 0, Math.PI * 2);
  ctx.fill();
}

function text(ctx: CanvasRenderingContext2D, s: string, x: number, y: number, size: number,
  color: string, font: string, weight = 700) {
  ctx.font = `${weight} ${size}px ${font}`;
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(s, x, y);
}

const BLOOM = "rgba(226, 92, 112, 0.2)";
const LEAF = "rgba(29, 110, 53, 0.18)";

/** One pointed teardrop petal from (x, y) outward along the angle, red outline on a pink wash. */
function petal(ctx: CanvasRenderingContext2D, x: number, y: number, ang: number, len: number,
  wid: number, width = 1.3) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(ang);
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.bezierCurveTo(len * 0.15, -wid, len * 0.85, -wid, len, 0);
  ctx.bezierCurveTo(len * 0.85, wid, len * 0.15, wid, 0, 0);
  ctx.closePath();
  ctx.fillStyle = BLOOM;
  ctx.fill();
  ctx.strokeStyle = SUIT.r;
  ctx.lineWidth = width;
  ctx.stroke();
  ctx.restore();
}

/** n petals fanned evenly round (x, y), the first pointing along rot. */
function rosette(ctx: CanvasRenderingContext2D, x: number, y: number, len: number, wid: number,
  n: number, rot: number, width = 1.3) {
  for (let i = 0; i < n; i++) petal(ctx, x, y, rot + (i * Math.PI * 2) / n, len, wid, width);
}

/** n round petals (small circles) round (x, y), as on a plum blossom. */
function roundBloom(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, at: number,
  n: number, rot = -Math.PI / 2, width = 1.3) {
  ctx.strokeStyle = SUIT.r;
  ctx.fillStyle = BLOOM;
  ctx.lineWidth = width;
  for (let i = 0; i < n; i++) {
    const a = rot + (i * Math.PI * 2) / n;
    ctx.beginPath();
    ctx.arc(x + Math.cos(a) * at, y + Math.sin(a) * at, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }
}

function disc(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color: string) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = color;
  ctx.fill();
}

/** A pointed green leaf from its base to its tip, bulging w either side, with a midrib. */
function leafBlade(ctx: CanvasRenderingContext2D, x0: number, y0: number, x1: number, y1: number,
  w: number, solid = false) {
  const len = Math.hypot(x1 - x0, y1 - y0);
  const nx = (-(y1 - y0) / len) * w;
  const ny = ((x1 - x0) / len) * w;
  const mx = (x0 + x1) / 2;
  const my = (y0 + y1) / 2;
  ctx.beginPath();
  ctx.moveTo(x0, y0);
  ctx.quadraticCurveTo(mx + nx, my + ny, x1, y1);
  ctx.quadraticCurveTo(mx - nx, my - ny, x0, y0);
  ctx.closePath();
  ctx.fillStyle = solid ? SUIT.g : LEAF;
  ctx.fill();
  ctx.strokeStyle = SUIT.g;
  ctx.lineWidth = 1.1;
  ctx.stroke();
  if (!solid) {
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x0 + (x1 - x0) * 0.82, y0 + (y1 - y0) * 0.82);
    ctx.lineWidth = 0.8;
    ctx.stroke();
  }
}

/** A long curved blade (orchid or narcissus leaf) from a base through a control point to a tip. */
function blade(ctx: CanvasRenderingContext2D, x0: number, y0: number, cx: number, cy: number,
  x1: number, y1: number, w: number) {
  ctx.beginPath();
  ctx.moveTo(x0 - w, y0);
  ctx.quadraticCurveTo(cx - w, cy, x1, y1);
  ctx.quadraticCurveTo(cx + w, cy, x0 + w, y0);
  ctx.closePath();
  ctx.fillStyle = SUIT.g;
  ctx.fill();
}

function stroke(ctx: CanvasRenderingContext2D, color: string, width: number, draw: () => void) {
  ctx.beginPath();
  draw();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
}

/** 春: a peony with two rings of petals, leaves and a short stem. */
function spring(ctx: CanvasRenderingContext2D) {
  stroke(ctx, SUIT.g, 1.4, () => { ctx.moveTo(26, 42); ctx.quadraticCurveTo(25, 50, 27, 56); });
  leafBlade(ctx, 26, 52, 7, 49, 3.2);
  leafBlade(ctx, 26, 52, 45, 48, 3.2);
  leafBlade(ctx, 27, 55, 13, 60, 2.4);
  leafBlade(ctx, 27, 55, 42, 60, 2.4);
  rosette(ctx, 26, 35, 12, 6.6, 6, -Math.PI / 2);
  rosette(ctx, 26, 35, 7, 3.6, 5, -Math.PI / 2 + Math.PI / 5, 1.1);
}

/** 夏: a lotus of five upright petals over water grass. */
function summer(ctx: CanvasRenderingContext2D) {
  stroke(ctx, SUIT.g, 1.4, () => { ctx.moveTo(26, 46); ctx.lineTo(26, 57); });
  leafBlade(ctx, 26, 56, 6, 53, 2.8);
  leafBlade(ctx, 26, 56, 46, 53, 2.8);
  petal(ctx, 26, 47, -Math.PI / 2 - 1.15, 19, 5.4);
  petal(ctx, 26, 47, -Math.PI / 2 + 1.15, 19, 5.4);
  petal(ctx, 26, 47, -Math.PI / 2 - 0.55, 24, 6.4);
  petal(ctx, 26, 47, -Math.PI / 2 + 0.55, 24, 6.4);
  petal(ctx, 26, 47, -Math.PI / 2, 26, 6.8);
  for (const [x0, x1] of [[10, 5], [18, 14], [34, 38]]) {
    stroke(ctx, SUIT.g, 1.2, () => { ctx.moveTo(x0, 60); ctx.quadraticCurveTo(x0 - 1, 57, x1, 54); });
  }
}

/** 秋: a green branch with three leaves, hung with two ripe red fruit. */
function autumn(ctx: CanvasRenderingContext2D) {
  stroke(ctx, SUIT.g, 1.7, () => {
    ctx.moveTo(6, 58);
    ctx.bezierCurveTo(16, 56, 22, 50, 31, 47);
  });
  leafBlade(ctx, 15, 54, 6, 38, 3.4);
  leafBlade(ctx, 20, 51, 18, 30, 3.4);
  leafBlade(ctx, 21, 50, 33, 29, 3.2);
  leafBlade(ctx, 26, 54, 44, 58, 2.8);
  ctx.lineWidth = 1.4;
  for (const [x, y, r] of [[32, 42, 7.5], [41, 38.5, 5.4]] as const) {
    disc(ctx, x, y, r, "#fffdf6");
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = BLOOM;
    ctx.fill();
    ctx.strokeStyle = SUIT.r;
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y, r * 0.58, 0, Math.PI * 2);
    ctx.lineWidth = 1;
    ctx.setLineDash([1.2, 1.6]);
    ctx.stroke();
    ctx.setLineDash([]);
  }
}

/** 冬: narcissus leaves arching round a stem with a tiny red flower and buds. */
function winter(ctx: CanvasRenderingContext2D) {
  blade(ctx, 26, 59, 13, 50, 5, 36, 2.1);
  blade(ctx, 26, 59, 40, 50, 47, 34, 2.1);
  blade(ctx, 26, 59, 19, 44, 16, 27, 1.8);
  blade(ctx, 26, 59, 34, 45, 38, 27, 1.8);
  stroke(ctx, SUIT.g, 1.4, () => { ctx.moveTo(26, 59); ctx.lineTo(26, 37); });
  roundBloom(ctx, 26, 31, 2.7, 3.6, 5, -Math.PI / 2, 1.2);
  disc(ctx, 26, 31, 1.5, SUIT.r);
  disc(ctx, 33.5, 40, 1.9, SUIT.r);
  disc(ctx, 18.5, 40, 1.9, SUIT.r);
}

/** 梅: a five-petal plum blossom above a twig with buds and a second flower. */
function plum(ctx: CanvasRenderingContext2D) {
  stroke(ctx, SUIT.g, 1.5, () => { ctx.moveTo(26, 42); ctx.quadraticCurveTo(25, 48, 25, 53); });
  stroke(ctx, SUIT.g, 1.9, () => {
    ctx.moveTo(4, 58);
    ctx.bezierCurveTo(13, 52, 21, 58, 27, 53);
    ctx.bezierCurveTo(33, 49, 40, 54, 48, 47);
  });
  stroke(ctx, SUIT.g, 1.2, () => { ctx.moveTo(14, 55); ctx.lineTo(10, 50); });
  roundBloom(ctx, 26, 34, 4.4, 5.8, 5, -Math.PI / 2, 1.5);
  disc(ctx, 26, 34, 3.4, "#fffdf6");
  disc(ctx, 26, 34, 1.8, SUIT.r);
  roundBloom(ctx, 41, 42, 2.4, 3.2, 5, -Math.PI / 2 + 0.4, 1.2);
  disc(ctx, 41, 42, 1.2, SUIT.r);
  for (const [x, y] of [[9, 49.5], [34, 51.5], [18, 58]] as const) {
    ctx.beginPath();
    ctx.arc(x, y, 2, 0, Math.PI * 2);
    ctx.fillStyle = BLOOM;
    ctx.fill();
    ctx.strokeStyle = SUIT.r;
    ctx.lineWidth = 1.2;
    ctx.stroke();
  }
}

/** 蘭: long arching leaves with a small orchid on a thin stem. */
function orchid(ctx: CanvasRenderingContext2D) {
  blade(ctx, 22, 59, 12, 46, 7, 29, 1.9);
  blade(ctx, 25, 59, 24, 40, 18, 21, 1.9);
  blade(ctx, 27, 59, 36, 50, 47, 45, 1.9);
  blade(ctx, 24, 59, 15, 54, 4, 52, 1.5);
  stroke(ctx, SUIT.g, 1.3, () => { ctx.moveTo(31, 56); ctx.quadraticCurveTo(33, 44, 34, 36); });
  petal(ctx, 34, 34, -Math.PI / 2, 10, 3.4);
  petal(ctx, 34, 34, -Math.PI / 2 - 0.95, 9, 3.2);
  petal(ctx, 34, 34, -Math.PI / 2 + 0.95, 9, 3.2);
  petal(ctx, 34, 34, Math.PI / 2 - 0.35, 6.5, 3.6);
  disc(ctx, 34, 34, 1.6, SUIT.r);
}

/** 菊: a many-petalled chrysanthemum on a stem with leaves. */
function chrysanthemum(ctx: CanvasRenderingContext2D) {
  stroke(ctx, SUIT.g, 1.5, () => { ctx.moveTo(26, 44); ctx.quadraticCurveTo(24, 51, 26, 58); });
  leafBlade(ctx, 25, 52, 7, 46, 3.4);
  leafBlade(ctx, 26, 54, 45, 49, 3.4);
  leafBlade(ctx, 26, 57, 12, 59, 2);
  rosette(ctx, 26, 34, 12.5, 3.3, 14, -Math.PI / 2, 1.1);
  rosette(ctx, 26, 34, 8.5, 2.8, 10, -Math.PI / 2 + 0.31, 1.1);
  disc(ctx, 26, 34, 3.8, SUIT.r);
  disc(ctx, 26, 34, 1.5, "#fffdf6");
}

/** 竹: three jointed green culms, each with a pair of drooping leaves outward at its tip. */
function bambooPlant(ctx: CanvasRenderingContext2D) {
  const culms = [[12, 34, -1], [26, 26, 0], [40, 31, 1]] as const;
  for (const [x, top] of culms) {
    stroke(ctx, SUIT.g, 3, () => { ctx.moveTo(x, 59); ctx.lineTo(x, top); });
    ctx.strokeStyle = "#fffdf6";
    ctx.lineWidth = 1;
    for (let y = 56; y > top + 3; y -= 9) {
      ctx.beginPath();
      ctx.moveTo(x - 1.7, y);
      ctx.lineTo(x + 1.7, y);
      ctx.stroke();
    }
  }
  for (const [x, top, side] of culms) {
    const dirs = side === 0 ? [-1, 1] : [side];
    for (const d of dirs) {
      leafBlade(ctx, x, top + 4, x + d * 10, top + 12, 2.2, true);
      leafBlade(ctx, x, top + 14, x + d * 9, top + 22, 2, true);
    }
    leafBlade(ctx, x, top, x + (side || 1) * 2.5, top - 4, 1.5, true);
  }
}

const FLOWER_ART = [spring, summer, autumn, winter, plum, orchid, chrysanthemum, bambooPlant];

/**
 * 花牌 k (0 to 7): seasons 春夏秋冬 print a black number top left and the red character top
 * right; plants 梅蘭菊竹 swap them. Below, a line drawing in red and green.
 */
function flowerTile(ctx: CanvasRenderingContext2D, k: number, font: string) {
  inFace(ctx, () => {
    const number = String((k % 4) + 1);
    if (k < 4) {
      text(ctx, number, 8, 9, 13, SUIT.k, font);
      text(ctx, FLOWERS[k], 41, 10, 17, SUIT.r, font);
    } else {
      text(ctx, FLOWERS[k], 10, 10, 17, SUIT.k, font);
      text(ctx, number, 43, 9, 13, SUIT.r, font);
    }
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 18, FACE.w, FACE.h - 18);
    ctx.clip();
    FLOWER_ART[k](ctx);
    ctx.restore();
  });
}

/** Paint tile `id` (or a face-down tile when id is null) at the canvas origin. */
export function paintTile(ctx: CanvasRenderingContext2D, id: number | null, font: string) {
  body(ctx, id !== null);
  if (id === null) {
    backEmblem(ctx, font);
    return;
  }
  const cx = FACE.x + FACE.w / 2;
  if (id < 9) {
    text(ctx, NUMERALS[id], cx, FACE.y + FACE.h * 0.3, 23, C.ink, font);
    text(ctx, "萬", cx, FACE.y + FACE.h * 0.72, 25, C.red, font);
  } else if (id < 18) {
    bamboo(ctx, id - 8);
  } else if (id < 27) {
    circles(ctx, id - 17);
  } else if (id < 31) {
    text(ctx, WINDS[id - 27], cx, FACE.y + FACE.h / 2, 36, C.ink, font);
  } else if (id === 31) {
    text(ctx, DRAGONS[0], cx, FACE.y + FACE.h / 2, 38, C.red, font);
  } else if (id === 32) {
    text(ctx, DRAGONS[1], cx, FACE.y + FACE.h / 2, 36, C.green, font);
  } else if (id === 33) {
    roundRect(ctx, FACE.x + 7, FACE.y + 8, FACE.w - 14, FACE.h - 16, 3);
    ctx.strokeStyle = C.blue;
    ctx.lineWidth = 3;
    ctx.stroke();
  } else {
    flowerTile(ctx, id - 34, font);
  }
}

const cache = new Map<string, HTMLCanvasElement>();

/** Cached, high-DPI canvas for a tile. */
export function tileCanvas(id: number | null, font: string, scale = 2,
  back: TileBack = currentBack): HTMLCanvasElement {
  const key = `${id}:${scale}:${font}:${back}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const c = document.createElement("canvas");
  c.width = TILE_W * scale;
  c.height = TILE_H * scale;
  const ctx = c.getContext("2d")!;
  ctx.scale(scale, scale);
  const saved = currentBack;
  currentBack = back;
  paintTile(ctx, id, font);
  currentBack = saved;
  cache.set(key, c);
  return c;
}

const urlCache = new Map<string, string>();

export function tileDataUrl(id: number | null, font: string, back: TileBack = currentBack): string {
  const key = `${id}:${font}:${back}`;
  let url = urlCache.get(key);
  if (!url) {
    url = tileCanvas(id, font, 2, back).toDataURL("image/png");
    urlCache.set(key, url);
  }
  return url;
}

/** Resolve the loaded calligraphic font family (falls back to system Kai faces). */
export function tileFontFamily(): string {
  if (typeof window === "undefined") return "serif";
  const v = getComputedStyle(document.documentElement).getPropertyValue("--font-wenkai").trim();
  return `${v ? v + ", " : ""}"Kaiti TC", "BiauKai", serif`;
}

const TILE_CHARS = "一二三四五六七八九萬條筒東南西北中發白春夏秋冬梅蘭菊竹1234";
let fontPromise: Promise<string> | null = null;

/** Load the calligraphic glyphs used on tiles before painting (CJK subsets load lazily). */
export function ensureTileFont(): Promise<string> {
  if (!fontPromise) {
    const family = tileFontFamily();
    const first = family.split(",")[0].trim();
    fontPromise = Promise.all([
      document.fonts.load(`700 30px ${first}`, TILE_CHARS),
      document.fonts.load(`400 30px ${first}`, TILE_CHARS),
    ]).then(() => family, () => family);
  }
  return fontPromise;
}
