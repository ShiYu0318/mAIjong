"use client";

import { PageShell } from "@/components/Game/PageShell";
import { useCallback, useEffect, useState } from "react";
import { TileImage } from "@/components/Hand/TileImage";
import { type QuizAnswer, type QuizPosition, tutor } from "@/lib/api";
import { difficultyFor, quizRate, recordQuiz } from "@/lib/progress";
import { tileName, windName } from "@/lib/tiles";
import { explainEn } from "@/lib/explain";
import { useLocale, useT } from "@/lib/i18n";
import { GameIcon } from "@/components/Game/GameIcon";
import { CircleHelp } from "lucide-react";

const VERDICT = { best: "最佳選擇", good: "不錯的選擇", worse: "還有更好的打法" };
const DIFF = ["", "入門", "中等", "進階"];

type Meld = QuizPosition["opponent_melds"][number][number];

/** One set; concealed kongs come face down from opponents and show their middle when yours. */
function MeldTiles({ meld, width }: { meld: Meld; width: number }) {
  const t = useT();
  const faces = meld.tiles.map((x, i) => (meld.type === "AN_KONG" && (i === 0 || i === 3) ? null : x));
  const known = meld.tiles.filter((x) => x !== null);
  const label = known.length ? known.map(tileName).join(t("、")) : t("暗槓");
  return (
    <span role="group" aria-label={t("副露：{m}", { m: label })} className="flex gap-[1px]">
      {faces.map((x, i) => <TileImage key={i} id={x} width={width} />)}
    </span>
  );
}

export default function QuizPage() {
  const t = useT();
  const en = useLocale((s) => s.locale) === "en";
  const [token, setToken] = useState<string | null>(null);
  const [pos, setPos] = useState<QuizPosition | null>(null);
  const [answer, setAnswer] = useState<QuizAnswer | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const [difficulty, setDifficulty] = useState(2);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setPos(null);
    setAnswer(null);
    setPicked(null);
    setError(null);
    const d = difficultyFor(quizRate());
    setDifficulty(d);
    try {
      const q = await tutor.quiz(d);
      setToken(q.quiz_token);
      setPos(q.position);
    } catch {
      setError(t("出題失敗，請確認後端已啟動。"));
    }
  }, [t]);

  useEffect(() => {
    load();
  }, [load]);

  const choose = async (tile: number, index: number) => {
    if (!token || answer) return;
    setPicked(index);
    try {
      const a = await tutor.answer(token, tile);
      recordQuiz(a.verdict !== "worse");
      setAnswer(a);
    } catch {
      setError(t("評分失敗，請換一題。"));
    }
  };

  // the fresh draw stands apart on the right, as at the table
  const drawnAt = pos && pos.last_draw !== null ? pos.hand.lastIndexOf(pos.last_draw) : -1;
  const order = pos ? pos.hand.map((_, i) => i).filter((i) => i !== drawnAt) : [];
  if (drawnAt >= 0) order.push(drawnAt);

  return (
    <PageShell icon={<GameIcon icon={CircleHelp} tone="pink" size={60} />} backHref="/tutor" backLabel={t("AI 教練")} title={t("決策問答")}>
      <p className="mt-3 text-mist">{t("輪到你打牌，選一張打出。難度：{d}（依答對率自動調整）", { d: t(DIFF[difficulty]) })}</p>
      {error && <p role="alert" className="mt-4 text-zhong">{error}</p>}
      {!pos && !error && <p className="mt-10 text-mist">{t("從牌局中抽題…")}</p>}
      {pos && (
        <>
          <p className="mt-6 text-sm text-mist">
            {t("{round}風圈・你是{seat}家・牌牆剩 {n} 張", { round: windName(pos.round_wind), seat: windName(pos.seat_wind), n: pos.drawable })}
            {pos.declared.some((d, i) => d && i !== pos.seat) ? t("・有對手已宣告聽牌") : ""}
          </p>
          <div className="mt-6 space-y-2">
            {pos.discards.map((d, p) => (
              <div key={p} className={`flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl px-3 py-2 ${pos.declared[p] && p !== pos.seat ? "bg-zhong/15 ring-1 ring-zhong/40" : "bg-black/20"}`}>
                <span className="w-full text-sm font-black text-mist sm:w-24">
                  {p === pos.seat ? t("你") : t("對手{n}", { n: p + 1 })}{pos.declared[p] ? t("（聽）") : ""}
                </span>
                <div className="flex flex-wrap gap-[1px]">{d.map((x, i) => <TileImage key={i} id={x} width={22} />)}</div>
                {/* your own sets stand next to your hand below */}
                {p !== pos.seat && pos.opponent_melds[p].map((m, i) => (
                  <span key={`m${i}`} className="border-l border-white/15 pl-3"><MeldTiles meld={m} width={22} /></span>
                ))}
              </div>
            ))}
          </div>
          <div className="panel mt-8 p-4">
            <div className="flex flex-wrap items-end gap-[3px]">
              {order.map((i) => (
                <button key={i} onClick={() => choose(pos.hand[i], i)} disabled={!!answer}
                  className={`transition ${i === drawnAt ? "ml-4" : ""} ${picked === i ? "-translate-y-3 drop-shadow-[0_0_10px_rgb(56_208_255/0.8)]" : "hover:-translate-y-2"}`}
                  aria-label={t(i === drawnAt ? "打出剛摸到的 {tile}" : "打出 {tile}", { tile: tileName(pos.hand[i]) })}>
                  <TileImage id={pos.hand[i]} width={44} className="h-auto w-9 sm:w-11" />
                </button>
              ))}
            </div>
            {(pos.melds.length > 0 || pos.flowers.length > 0) && (
              <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-white/10 pt-3 text-sm text-mist">
                {pos.melds.length > 0 && (
                  <span className="flex flex-wrap items-center gap-2">{t("副露")}
                    {pos.melds.map((m, i) => <MeldTiles key={i} meld={m} width={30} />)}
                  </span>
                )}
                {pos.flowers.length > 0 && (
                  <span className="flex flex-wrap items-center gap-2">{t("花牌")}
                    <span className="flex gap-[1px]">{pos.flowers.map((x) => <TileImage key={x} id={x} width={30} />)}</span>
                  </span>
                )}
              </div>
            )}
          </div>
        </>
      )}
      {answer && (
        <section className="mt-8 border-t border-felt-line pt-6">
          <p className={`font-display text-3xl ${answer.verdict === "worse" ? "text-zhong" : "text-ivory"}`}>
            {t(VERDICT[answer.verdict])}
          </p>
          <p className="mt-3 leading-relaxed">{en ? explainEn(answer.candidates, answer.chosen) : answer.explanation}</p>
          <ol className="mt-4 space-y-1 text-sm">
            {answer.candidates.map((c, i) => (
              <li key={c.tile} className="flex items-center gap-3">
                <span className="tabular w-5 text-mist">{i + 1}</span>
                <TileImage id={c.tile} width={24} />
                <span>{c.shanten_after === 0 ? t("聽牌") : t("{n} 向聽", { n: c.shanten_after })}</span>
                <span className="tabular text-mist">{t("進張 {n} 張", { n: c.uke_count })}</span>
              </li>
            ))}
          </ol>
          <button onClick={load} className="btn-game mt-6 btn-primary px-6 py-3">{t("下一題")}</button>
        </section>
      )}
    </PageShell>
  );
}
