"use client";

import { TAI_TABLE } from "@/content/taiTable";
import { splitLevel, taiName, useT } from "@/lib/i18n";
import type { HandRecord } from "@/lib/protocol";
import { windName } from "@/lib/tiles";

const ZH = new Map(TAI_TABLE.map((r) => [r.id, r.name]));
const signed = (n: number) => (n > 0 ? `+${n}` : String(n));
const tone = (n: number) => (n > 0 ? "text-jade" : n < 0 ? "text-zhong" : "text-mist");

/** The match so far, one row per hand: who won from whom, and how the scores moved. */
export function MatchRecord({ history, names, mySeat }: {
  history: HandRecord[]; names: string[]; mySeat: number | null;
}) {
  const t = useT();
  if (!history.length) return <p className="py-10 text-center text-mist">{t("打完第一手後，這裡會列出每一手的結果。")}</p>;
  const short = (seat: number) => splitLevel(names[seat] ?? `#${seat + 1}`).base;
  const running = [0, 0, 0, 0];
  const rows = history.map((h) => {
    h.payments.forEach((p, seat) => { running[seat] += p; });
    return { h, totals: [...running] };
  });
  const how = (h: HandRecord) => {
    if (h.winner === null) return t("流局");
    const who = short(h.winner);
    return t(h.flower_win ? "{who} 花牌胡" : h.self_draw ? "{who} 自摸" : "{who} 胡牌", { who });
  };
  // several of one kind (three dragons, two flowers) come as separate items
  const tai = (h: HandRecord) => [...new Set(h.items.map((i) => i.id))].map((id) => {
    const n = h.items.filter((i) => i.id === id).length;
    return taiName(id, ZH.get(id) ?? t("屁胡")) + (n > 1 ? ` ×${n}` : "");
  }).join(t("、"));
  const mine = (seat: number) => (seat === mySeat ? "bg-gold/10" : "");
  return (
    <div className="h-full overflow-auto" tabIndex={0} role="region" aria-label={t("每一手的結果")}>
      <table className="w-full min-w-[36rem] border-separate border-spacing-0 text-sm">
        <thead className="sticky top-0 z-10 bg-felt">
          <tr className="text-left text-mist">
            <th scope="col" className="border-b border-white/15 px-2 py-2 font-bold">{t("局")}</th>
            <th scope="col" className="border-b border-white/15 px-2 py-2 font-bold">{t("結果")}</th>
            {[0, 1, 2, 3].map((seat) => (
              <th key={seat} scope="col" className={`w-20 border-b border-white/15 px-2 py-2 text-right font-bold ${mine(seat)}`}>
                <span className={`block max-w-20 truncate ${seat === mySeat ? "text-gold" : ""}`}>{short(seat)}</span>
                <span data-total={seat} className={`tabular block text-base font-black ${tone(running[seat])}`}>{signed(running[seat])}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ h, totals }, i) => (
            <tr key={i} data-hand={i + 1} className="align-top">
              <th scope="row" className="border-b border-white/10 px-2 py-2 text-left font-normal whitespace-nowrap">
                <span className="block font-black">{t("第 {n} 手", { n: i + 1 })}</span>
                <span className="block text-xs text-mist">
                  {t("{wind}風圈", { wind: windName(h.round_wind) })}{h.streak > 0 && ` · ${t("連 {n}", { n: h.streak })}`}
                </span>
              </th>
              <td className="border-b border-white/10 px-2 py-2">
                <span className="font-black">{how(h)}</span>
                {h.winner !== null && <span className="ml-2 font-black text-gold">{t("{n} 台", { n: h.tai })}</span>}
                {h.loser !== null && <span className="block text-xs text-zhong">{t("{who} 放槍", { who: short(h.loser) })}</span>}
                <span className="block text-xs text-mist">{t("莊家：{who}", { who: short(h.dealer) })}</span>
                {h.items.length > 0 && <span className="block text-xs text-ivory-dim">{tai(h)}</span>}
              </td>
              {h.payments.map((p, seat) => (
                <td key={seat} className={`tabular border-b border-white/10 px-2 py-2 text-right ${mine(seat)}`}>
                  <span className={`block font-black ${tone(p)}`}>{signed(p)}</span>
                  <span className="block text-xs text-mist" title={t("累計")}>{totals[seat]}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
