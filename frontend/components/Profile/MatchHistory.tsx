"use client";

import { ChevronDown } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Medal } from "@/components/Game/Medal";
import { Panel } from "@/components/Game/Panel";
import { type HistoryHand, type HistoryMatch, profileApi } from "@/lib/api";
import { dateLocale, localName, useT } from "@/lib/i18n";
import { windName } from "@/lib/tiles";

const OUTCOME: Record<HistoryHand["outcome"], [string, string]> = {
  self_draw: ["自摸", "text-jade"], win: ["胡了", "text-jade"], deal_in: ["放槍", "text-[#ff8a9e]"],
  draw: ["流局", "text-mist"], other: ["別人胡", "text-mist"],
};

function Score({ n, className = "" }: { n: number; className?: string }) {
  return (
    <span className={`tabular text-right font-black ${n > 0 ? "text-jade" : n < 0 ? "text-[#ff8a9e]" : "text-mist"} ${className}`}>
      {n > 0 ? `+${n}` : n}
    </span>
  );
}

function HandRow({ h }: { h: HistoryHand }) {
  const t = useT();
  const [word, tone] = OUTCOME[h.outcome];
  const title = t("{wind}風圈第 {n} 手", { wind: windName(h.round_wind), n: h.hand_index + 1 });
  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-0.5 border-t border-white/10 py-2 sm:grid-cols-[11rem_1fr_5rem_auto]">
      <span className="text-sm">
        {title}{h.dealer_streak > 0 && <span className="ml-1.5 text-gold">{t("連 {n}", { n: h.dealer_streak })}</span>}
      </span>
      <span className="max-sm:order-3">
        <span className={`font-bold ${tone}`}>{t(word)}</span>
        {h.tai !== null && <span className="tabular ml-2 text-sm text-mist">{t("{n} 台", { n: h.tai })}</span>}
        {h.taken_over && <span className="ml-2 rounded-full bg-black/30 px-2 py-0.5 text-xs text-mist">{t("電腦代打，不計入戰績")}</span>}
      </span>
      <Score n={h.score_change} />
      <span className="flex justify-end gap-3 text-sm max-sm:order-4">
        <Link href={`/replay/${h.game_id}`} aria-label={`${t("錄影")} ${title}`} className="py-1 text-cyan underline">{t("錄影")}</Link>
        <Link href={`/replay/${h.game_id}#review`} aria-label={`${t("檢討")} ${title}`} className="py-1 text-cyan underline">{t("檢討")}</Link>
      </span>
    </li>
  );
}

function MatchCard({ m, open }: { m: HistoryMatch; open: boolean }) {
  const t = useT();
  const when = new Date(m.created_at.endsWith("Z") || /[+-]\d\d:\d\d$/.test(m.created_at) ? m.created_at : `${m.created_at}Z`);
  return (
    <details open={open} className="group rounded-2xl bg-black/20 px-3 sm:px-4">
      <summary className="flex cursor-pointer list-none items-center gap-3 py-3 [&::-webkit-details-marker]:hidden">
        {m.placement !== null ? <Medal place={m.placement} size={28} label={t("第 {n} 名", { n: m.placement })} />
          : <span className="w-7 text-center text-xs leading-tight text-mist">{t("未完")}</span>}
        <span className="min-w-0 flex-1">
          <span className="block font-bold">
            {when.toLocaleString(dateLocale(), { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}
            <span className="ml-2 text-sm font-normal whitespace-nowrap text-mist">{t("{n} 手", { n: m.hands.length })}</span>
          </span>
          <span className="block truncate text-sm text-mist">{t("對手：{names}", { names: m.opponents.map((n) => localName(n)).join(t("、")) })}</span>
        </span>
        <Score n={m.score} className="text-lg" />
        <ChevronDown size={18} aria-hidden="true" className="shrink-0 text-mist transition-transform group-open:rotate-180" />
      </summary>
      <ul className="pb-1">{m.hands.map((h) => <HandRow key={h.game_id} h={h} />)}</ul>
    </details>
  );
}

type Page = Awaited<ReturnType<typeof profileApi.history>>;

/** Recent matches with their hands; `first` is the page the profile already loaded. */
export function MatchHistory({ first }: { first: Page }) {
  const t = useT();
  const [data, setData] = useState(first);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {  // the section is not there yet when the browser looks for #history
    if (window.location.hash === "#history") box.current?.scrollIntoView();
  }, []);
  const go = async (page: number) => {
    setBusy(true);
    setError(false);
    try {
      setData(await profileApi.history(page));
      box.current?.scrollIntoView({ block: "start" });
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };
  const nav = "rounded-full bg-black/25 px-4 py-1.5 font-bold text-ivory-dim hover:bg-black/40 disabled:opacity-40";
  return (
    <div ref={box} id="history" className="scroll-mt-4">
      <Panel title={t("最近的牌局")} className="mt-5 max-sm:!p-4">
        <div className="space-y-3" aria-busy={busy}>
          {data.matches.map((m, i) => <MatchCard key={m.match_id} m={m} open={data.page === 1 && i === 0} />)}
        </div>
        {error && <p role="alert" className="mt-3 text-[#ff8a9e]">{t("操作失敗，請再試一次。")}</p>}
        {data.pages > 1 && (
          <nav aria-label={t("牌局分頁")} className="mt-4 flex items-center justify-center gap-4">
            <button className={nav} disabled={busy || data.page <= 1} onClick={() => void go(data.page - 1)}>{t("較新")}</button>
            <span className="tabular text-sm text-mist">{data.page} / {data.pages}</span>
            <button className={nav} disabled={busy || data.page >= data.pages} onClick={() => void go(data.page + 1)}>{t("較舊")}</button>
          </nav>
        )}
      </Panel>
    </div>
  );
}
