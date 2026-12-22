/** The tai table shown at the table and in the lessons: every scoring item of
 * engine/score.py. tests/engine/test_tai_table.py checks ids, names, values and exclusions
 * against the engine, so keep one row per line. */
import type { GameView } from "@/lib/protocol";

export interface TaiRow {
  id: string;
  name: string;
  tai: number;
  /** the other value the engine gives it, explained in the condition */
  alt?: number;
  when: string;
  en: string;
  /** items this one replaces: they are not counted beside it */
  not?: string[];
}

export const TAI_TABLE: TaiRow[] = [
  { id: "T01", name: "莊家", tai: 1, when: "莊家胡牌，或莊家要付錢時；只算在莊家和對方之間", en: "The dealer wins or pays; counted only between the dealer and that player" },
  { id: "T02", name: "連莊拉莊", tai: 2, when: "每連一次莊多 2 台，和莊家台一起算", en: "2 more for every hand the dealer has kept the deal, on top of Dealer" },
  { id: "T03", name: "宣告聽牌", tai: 1, when: "宣告聽牌後胡牌", en: "Win after declaring ready" },
  { id: "T04", name: "自摸", tai: 1, alt: 2, when: "自己摸到胡的牌；地聽後自摸算 2 台", en: "Draw the winning tile yourself; 2 tai after Ready from the deal" },
  { id: "T05", name: "門清", tai: 1, when: "沒有吃、碰、明槓，胡別人打的牌", en: "No exposed sets, won on a discard" },
  { id: "T06", name: "門清自摸", tai: 3, when: "沒有吃、碰、明槓，而且自摸", en: "No exposed sets, won by self-draw", not: ["T04", "T05"] },
  { id: "T07", name: "圈風刻", tai: 1, when: "有當圈風牌的刻子或槓", en: "Pung or kong of the round wind" },
  { id: "T08", name: "門風刻", tai: 1, when: "有自己門風的刻子或槓", en: "Pung or kong of your seat wind" },
  { id: "T09", name: "三元刻", tai: 1, when: "中、發、白的刻子或槓，每組 1 台", en: "Pung or kong of dragons, 1 for each set" },
  { id: "T10", name: "正花", tai: 1, when: "和自己門風對應的花，每張 1 台（東：春梅、南：夏蘭、西：秋菊、北：冬竹）", en: "Flower of your seat wind, 1 each (East: Spring, Plum; South: Summer, Orchid; West: Autumn, Chrysanthemum; North: Winter, Bamboo)" },
  { id: "T11", name: "花槓", tai: 2, when: "春夏秋冬或梅蘭菊竹收齊一組，每組 2 台；該組不再算正花", en: "All four seasons or all four plants, 2 for each group; that group's own flower is not added" },
  { id: "T12", name: "配牌花胡", tai: 4, when: "開局補花就完成八仙過海或七搶一，另外加算", en: "Added when the opening flowers already make Eight immortals or Seven robs one" },
  { id: "T13", name: "八仙過海", tai: 8, when: "一個人收齊八張花", en: "Hold all eight flowers", not: ["T10", "T11"] },
  { id: "T14", name: "七搶一", tai: 8, when: "有七張花，搶走別家的第八張", en: "Hold seven flowers and take the eighth from another player", not: ["T10", "T11"] },
  { id: "T15", name: "天胡", tai: 24, when: "莊家開局的牌就胡了", en: "The dealer wins with the opening hand" },
  { id: "T16", name: "地胡", tai: 16, when: "閒家第一次摸牌就自摸", en: "Another player wins on their very first draw" },
  { id: "T17", name: "人胡", tai: 8, when: "胡別家打出的第一張牌，而且還沒有人吃碰槓", en: "Win on a player's first discard, before any call", not: ["T18"] },
  { id: "T18", name: "地聽", tai: 4, when: "打第一張牌就宣告聽牌，而且還沒有吃碰槓", en: "Declare ready with your first discard, before any call of your own", not: ["T03", "T05", "T06"] },
  { id: "T19", name: "大四喜", tai: 16, when: "東南西北四組刻子", en: "Pungs of all four winds", not: ["T07", "T08"] },
  { id: "T20", name: "小四喜", tai: 8, when: "三組風牌刻子，剩下的風牌做將", en: "Pungs of three winds and a pair of the fourth" },
  { id: "T21", name: "大三元", tai: 8, when: "中發白三組刻子", en: "Pungs of all three dragons", not: ["T09"] },
  { id: "T22", name: "小三元", tai: 4, when: "兩組三元牌刻子，剩下的三元牌做將", en: "Pungs of two dragons and a pair of the third", not: ["T09"] },
  { id: "T23", name: "字一色", tai: 8, when: "全部都是字牌", en: "Winds and dragons only", not: ["T29"] },
  { id: "T24", name: "清一色", tai: 8, when: "全部同一種花色，沒有字牌", en: "One suit only, no winds or dragons" },
  { id: "T25", name: "湊一色", tai: 4, when: "一種花色加上字牌", en: "One suit plus winds or dragons" },
  { id: "T26", name: "五暗刻", tai: 8, when: "五組沒有靠別人的刻子（含暗槓）", en: "Five concealed pungs (concealed kongs count)", not: ["T27", "T28"] },
  { id: "T27", name: "四暗刻", tai: 5, when: "四組沒有靠別人的刻子（含暗槓）", en: "Four concealed pungs (concealed kongs count)", not: ["T28"] },
  { id: "T28", name: "三暗刻", tai: 2, when: "三組沒有靠別人的刻子（含暗槓）", en: "Three concealed pungs (concealed kongs count)" },
  { id: "T29", name: "碰碰胡", tai: 4, when: "五組都是刻子或槓，沒有順子", en: "Five pungs or kongs, no chows" },
  { id: "T30", name: "平胡", tai: 2, when: "五組順子、將是數字牌、沒有花、聽兩面，而且不是自摸", en: "Five chows, a number pair, no flowers, an open wait, and not self-drawn" },
  { id: "T31", name: "全求人", tai: 2, when: "五組都是吃碰槓來的，最後胡別人打的牌", en: "All five sets exposed, won on a discard", not: ["T35"] },
  { id: "T32", name: "半求人", tai: 1, when: "五組都是吃碰槓來的，最後自摸", en: "All five sets exposed, won by self-draw", not: ["T35"] },
  { id: "T33", name: "中洞", tai: 1, when: "只聽順子中間那張，例如 46 聽 5", en: "The only wait is the middle of a chow, such as 5 for 4-6", not: ["T34", "T35"] },
  { id: "T34", name: "邊張", tai: 1, when: "只聽 12 的 3，或 89 的 7", en: "The only wait is 3 for 1-2, or 7 for 8-9", not: ["T35"] },
  { id: "T35", name: "單釣", tai: 1, when: "只聽將的那一張", en: "The only wait completes the pair" },
  { id: "T36", name: "搶槓", tai: 1, when: "胡別人加槓的那張牌", en: "Win on the tile another player adds to a pung" },
  { id: "T37", name: "槓上開花", tai: 1, when: "補花、暗槓或加槓後補進的牌自摸", en: "Self-draw on the tile that replaces a flower, a concealed kong or an added kong" },
  { id: "T38", name: "海底撈月", tai: 1, when: "自摸最後一張能摸的牌，或胡最後打出的那張", en: "Win on the last tile that can be drawn, or on the discard after it" },
];

/** Values of a table with house rules replace the standard ones. */
export type TaiValues = Record<string, number>;

export const taiValue = (row: TaiRow, values?: TaiValues) => values?.[row.id] ?? row.tai;

/** Items that are not counted beside this one, whichever of the two names the other. */
export const notWith = (row: TaiRow) =>
  TAI_TABLE.filter((o) => row.not?.includes(o.id) || o.not?.includes(row.id));

/** Items our own seat already meets, where a look at our own tiles is enough to tell. */
export function metNow(view: GameView | null): Set<string> {
  const met = new Set<string>();
  const me = view && view.you !== null ? view.players[view.you] : null;
  if (!view || !me) return met;
  if (view.dealer === view.you) {
    met.add("T01");
    if (view.dealer_streak > 0) met.add("T02");
  }
  if (me.declared_ting) met.add("T03");
  const set = (tile: number) => (me.hand ?? []).filter((x) => x === tile).length >= 3
    || me.melds.some((m) => m.type !== "CHI" && m.tiles[0] === tile);
  if (set(27 + view.round_wind)) met.add("T07");
  if (set(27 + me.seat_wind)) met.add("T08");
  if ([31, 32, 33].some(set)) met.add("T09");
  for (const first of [34, 38]) {  // seasons, then plants
    if ([0, 1, 2, 3].every((i) => me.flowers.includes(first + i))) met.add("T11");
    else if (me.flowers.includes(first + me.seat_wind)) met.add("T10");
  }
  return met;
}
