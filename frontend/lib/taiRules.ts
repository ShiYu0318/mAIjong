import { taiName, translate } from "@/lib/i18n";

export type TaiRules = "gamesofa" | "south" | "north" | "classic";

/** Regional tai tables: name and the values that differ from the default. Mirrors
 * engine/score.py TAI_PRESETS (tests/engine/test_score.py compares the two). */
export const TAI_RULES: Record<TaiRules, { label: string; values: Record<string, number> }> = {
  gamesofa: { label: "神來也（預設）", values: {} },
  south: { label: "南部常見", values: { T17: 16, T23: 16 } },
  north: { label: "北部常見", values: { T15: 16, T23: 16 } },
  classic: { label: "傳統條文", values: { T15: 16, T17: 16, T23: 16, T24: 12, T26: 16, T27: 6 } },
};

const NAMES: Record<string, string> = {
  T15: "天胡", T17: "人胡", T23: "字一色", T24: "清一色", T26: "五暗刻", T27: "四暗刻",
};

/** "天胡 16、字一色 16", or null for the default table. */
export function taiRulesSummary(rules: TaiRules | undefined): string | null {
  const values = Object.entries(TAI_RULES[rules ?? "gamesofa"]?.values ?? {});
  if (!values.length) return null;
  return values.map(([id, tai]) => `${taiName(id, NAMES[id])} ${tai}`).join(translate("、"));
}
