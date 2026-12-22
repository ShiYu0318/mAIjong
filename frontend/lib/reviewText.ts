import type { ReviewDecision } from "./api";
import { translate as t } from "./i18n";

export function shantenText(n: number): string {
  return n < 0 ? t("胡牌") : n === 0 ? t("聽牌") : t("{n} 向聽", { n });
}

const pct = (v: number | null | undefined) => Math.round((v ?? 0) * 100);

const THREAT = {
  declared: "有人已經宣告聽牌", suspected: "有人看起來快聽牌了", late: "牌牆快摸完了",
} as const;

/** Why the AI would have played something else, most important first. */
export function reviewReasons(d: ReviewDecision): string[] {
  const { mine, ai } = d;
  const say: Record<string, () => string> = {
    missed_win: () => t("這裡可以胡牌，卻放過了。"),
    shanten: () => t("這樣打完是 {mine}，照建議打是 {ai}。", { mine: shantenText(mine!.shanten), ai: shantenText(ai!.shanten) }),
    live: () => t(mine!.shanten === 0 ? "能胡的牌還有 {mine} 張，建議的打法有 {ai} 張。"
      : "有效進張 {mine} 張，建議的打法有 {ai} 張。", { mine: mine!.live ?? 0, ai: ai!.live ?? 0 }),
    tai: () => t("胡牌最多約 {mine} 台，建議的打法約 {ai} 台。", { mine: mine!.tai ?? 0, ai: ai!.tai ?? 0 }),
    danger: () => t("{why}，這張的危險度是 {mine}，建議的牌是 {ai}（滿分 100）。",
      { why: t(THREAT[d.threat ?? "late"]), mine: pct(mine!.danger), ai: pct(ai!.danger) }),
    fold: () => t("AI 在這裡先求不放槍，寧可離聽牌遠一點。"),
    declare: () => t("可以宣告聽牌多拿 1 台，但沒有宣告。"),
    call_back: () => t("叫了這張牌，反而離聽牌更遠。"),
    call_skipped: () => t("叫這張牌可以離聽牌更近一步。"),
    call_idle: () => t("叫了牌卻沒有離聽牌更近，手牌也少了變化。"),
    call_other: () => t("兩種叫法一樣快，AI 比較喜歡另一種。"),
    value_pon: () => t("碰這張字牌就有台。"),
    kong_skipped: () => t("可以槓，槓了能多摸一張。"),
    kong_breaks: () => t("槓掉這些牌會離聽牌更遠。"),
  };
  const out = d.reasons.map((r) => say[r]?.()).filter((x): x is string => !!x);
  if (out.length) return out;
  return [d.verdict === "best" ? t("和 AI 高手的看法一致。") : t("和建議的打法差距不大。")];
}
