"use client";

import { useEffect, useRef } from "react";
import { CircleAlert, CircleCheck, CircleDot, type LucideIcon } from "lucide-react";
import { TileImage } from "@/components/Hand/TileImage";
import { describeAction } from "@/lib/actions";
import type { HandReview, ReviewDecision } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { reviewReasons, shantenText } from "@/lib/reviewText";

const VERDICTS: Record<ReviewDecision["verdict"], { label: string; icon: LucideIcon; tone: string }> = {
  best: { label: "好選擇", icon: CircleCheck, tone: "text-jade" },
  fine: { label: "也可以", icon: CircleDot, tone: "text-gold" },
  questionable: { label: "可檢討", icon: CircleAlert, tone: "text-[#ff8a9e]" },
};

function Verdict({ v }: { v: ReviewDecision["verdict"] }) {
  const t = useT();
  const { label, icon: Icon, tone } = VERDICTS[v];
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 font-bold ${tone}`}>
      <Icon size={15} strokeWidth={2.6} aria-hidden="true" />{t(label)}
    </span>
  );
}

type Move = ReviewDecision["chosen"];

/** The tile an action is about: its own, or the discard a call was made on. */
const tileOf = (a: Move, d: ReviewDecision) => a.tile ?? d.called;

function MoveBox({ label, move, facts, d }: { label: string; move: Move; facts: ReviewDecision["mine"]; d: ReviewDecision }) {
  const t = useT();
  const tile = tileOf(move, d);
  return (
    <div className="min-w-0 flex-1 rounded-xl bg-black/25 p-2 text-center">
      <p className="text-xs text-mist">{label}</p>
      {tile !== null && <span className="mt-1 flex justify-center"><TileImage id={tile} width={34} /></span>}
      <p className="mt-1 font-bold">{describeAction(move)}</p>
      {facts && (
        <p className="tabular mt-0.5 text-xs text-ivory-dim">
          {shantenText(facts.shanten)}
          {facts.live !== undefined && ` · ${t("{n} 張", { n: facts.live })}`}
        </p>
      )}
    </div>
  );
}

function DecisionCard({ d }: { d: ReviewDecision }) {
  const t = useT();
  const same = d.chosen.action_type === d.suggested.action_type && d.chosen.tile === d.suggested.tile;
  return (
    <section data-review-card aria-label={t("這一步的檢討")} className="rounded-2xl bg-ivory/8 p-3 ring-1 ring-ivory/15">
      <p className="flex items-center justify-between gap-2">
        <span className="text-mist">{t("第 {n} 巡", { n: d.turn })}</span><Verdict v={d.verdict} />
      </p>
      <div className="mt-2 flex gap-2">
        <MoveBox label={t("實際")} move={d.chosen} facts={d.mine} d={d} />
        {!same && <MoveBox label={t("AI 建議")} move={d.suggested} facts={d.ai} d={d} />}
      </div>
      {reviewReasons(d).map((r) => <p key={r} className="mt-2 leading-snug">{r}</p>)}
    </section>
  );
}

function DecisionList({ items, step, onJump }: { items: ReviewDecision[]; step: number; onJump: (step: number) => void }) {
  const t = useT();
  return (
    <ul className="mt-1.5 space-y-1.5">
      {items.map((d) => {
        const played = tileOf(d.chosen, d);
        return (
          <li key={d.step}>
            <button onClick={() => onJump(d.step)} aria-current={d.step === step ? "step" : undefined}
              className={`flex w-full items-center gap-2 rounded-xl px-2 py-1.5 text-left hover:bg-ivory/15 ${
                d.step === step ? "bg-ivory/15 ring-1 ring-ivory/40" : "bg-black/25"}`}>
              {played !== null && <TileImage id={played} width={20} />}
              <span className="min-w-0 flex-1">
                <span className="block text-xs text-mist">{t("第 {n} 巡", { n: d.turn })}</span>
                <span className="block truncate">{describeAction(d.chosen)}</span>
              </span>
              <Verdict v={d.verdict} />
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** How one seat's moves compare with the AI's; choosing a decision jumps the replay to it. */
export function ReviewPanel({ review, name, failed, onRetry, step, onJump }: {
  review: HandReview | null; name: string; failed: boolean; onRetry: () => void; step: number;
  onJump: (step: number) => void;
}) {
  const t = useT();
  const box = useRef<HTMLDivElement>(null);
  const jumped = useRef(false);
  const show = () => box.current?.scrollIntoView({ block: "nearest" });
  const jump = (k: number) => {
    if (k === step) return show();  // already on it: nothing will change to trigger the effect
    jumped.current = true;
    onJump(k);
  };
  useEffect(() => {  // picked further down the list: bring the explanation into view
    if (jumped.current) show();
    jumped.current = false;
  }, [step]);
  if (failed) {
    return (
      <div role="alert">
        <p>{t("這手牌暫時無法檢討。")}</p>
        <button onClick={onRetry} className="mt-2 rounded border border-ivory/30 px-3 py-1 hover:bg-ivory/10">{t("再試一次")}</button>
      </div>
    );
  }
  if (!review) return <p className="text-mist" role="status">{t("正在檢討這手牌…")}</p>;
  const here = review.decisions.find((d) => d.step === step);
  const key = review.key_steps.map((k) => review.decisions.find((d) => d.step === k)!);
  const skipped = review.automatic > 0
    && <p className="text-xs text-mist">{t("有 {n} 次是逾時或離線時由電腦代打，沒有算進來。", { n: review.automatic })}</p>;
  if (review.accuracy === null) {
    return <div className="space-y-2"><p>{t("{who} 這手沒有需要自己選擇的時候。", { who: name })}</p>{skipped}</div>;
  }
  return (
    <>
      {here && <div ref={box} className="scroll-m-4"><DecisionCard d={here} /></div>}
      <div>
        <p className="flex items-baseline justify-between gap-2">
          <span className="min-w-0 truncate text-mist">{t("{who} 的準確度", { who: name })}</span>
          <span data-accuracy className="tabular font-display text-3xl font-black text-gold">{Math.round(review.accuracy)}%</span>
        </p>
        <ul className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5">
          {(["best", "fine", "questionable"] as const).map((v) => (
            <li key={v} className="flex items-center gap-1"><Verdict v={v} /><span className="tabular">{review.counts[v]}</span></li>
          ))}
        </ul>
      </div>
      <div>
        <h2 className="font-display text-xl">{t("最值得檢討")}</h2>
        {key.length ? <DecisionList items={key} step={step} onJump={jump} />
          : <p className="mt-1">{t("每一步都和 AI 高手的看法一致，打得漂亮！")}</p>}
      </div>
      <details>
        <summary className="cursor-pointer text-mist hover:text-ivory">{t("全部 {n} 個決定", { n: review.decisions.length })}</summary>
        <DecisionList items={review.decisions} step={step} onJump={jump} />
      </details>
      <div className="space-y-1.5 text-xs leading-relaxed text-mist">
        <p>{t("這是 AI 高手的意見，不是標準答案：只看當時看得到的牌，不看最後的輸贏。準確度是每個決定和 AI 建議的接近程度。")}</p>
        {skipped}
      </div>
    </>
  );
}

/** Ticks above the scrubber where a move is worth another look (the list has the same moves). */
export function ReviewMarks({ review, last }: { review: HandReview; last: number }) {
  return (
    <div className="pointer-events-none absolute inset-x-2 -top-1.5 h-2" aria-hidden="true">
      {review.decisions.filter((d) => d.verdict === "questionable").map((d) => (
        <span key={d.step} data-review-mark
          className={`absolute bottom-0 w-1 -translate-x-1/2 rounded-full bg-zhong ${review.key_steps.includes(d.step) ? "h-3" : "h-1.5"}`}
          style={{ left: `${(d.step / Math.max(1, last)) * 100}%` }} />
      ))}
    </div>
  );
}
