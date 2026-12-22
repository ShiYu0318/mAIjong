"use client";

import { TableFelt, TableHud, useTableLayout } from "@/components/Board/TableOverlay";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Check, Download, PanelRight, Share2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { type Annotation, ApiError, apiUrl, authToken, games, type GameSummary, type HandReview, type ReplayFrame } from "@/lib/api";
import { actionLabel, describeAction } from "@/lib/actions";
import { localName, taiName, useT } from "@/lib/i18n";
import { pressable, typing, useReleasePointerFocus } from "@/components/HUD/TableAccess";
import { ReviewMarks, ReviewPanel } from "@/components/Replay/ReviewPanel";
import { MissingState } from "@/components/Game/MissingState";
import { windName } from "@/lib/tiles";
import { useAccount } from "@/store/accountStore";

const headerButton = "flex min-h-8 min-w-8 items-center justify-center rounded border border-ivory/30 px-2 py-1 hover:bg-ivory/10 lg:px-3";

const TableCanvas = dynamic(() => import("@/components/Board/TableCanvas").then((m) => m.TableCanvas), { ssr: false });

export default function ReplayPage() {
  const { id } = useParams<{ id: string }>();
  const t = useT();
  const [tableRef, layout] = useTableLayout();
  const [frames, setFrames] = useState<ReplayFrame[] | null>(null);
  const [game, setGame] = useState<GameSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [i, setI] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [seat, setSeat] = useState(0);
  const [showAll, setShowAll] = useState(true);
  const [notes, setNotes] = useState<Annotation[]>([]);
  const [draft, setDraft] = useState("");
  const [copied, setCopied] = useState(false);
  /** below `lg` the step details fold away; the table gets the room until they are asked for */
  const [details, setDetails] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [reviews, setReviews] = useState<Record<number, HandReview | "failed">>({});
  const userId = useAccount((s) => s.user?.id);
  const accountLoaded = useAccount((s) => s.loaded);

  useEffect(() => {
    games.frames(id).then((d) => {
      setFrames(d.frames);
      setGame(d.game);
      return games.annotations(id).then(setNotes).catch(() => undefined);  // only for real games
    }).catch(() => setError("找不到這段錄影。"));  // translated when shown
  }, [id]);

  // /replay/{id}#review opens the review, on the viewer's own seat when they were in this hand
  useEffect(() => {
    const read = () => {
      if (window.location.hash !== "#review") return;
      setReviewing(true);
      setDetails(true);
      setShowAll(false);
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  const [seatChosen, setSeatChosen] = useState(false);
  useEffect(() => {
    if (!reviewing || !game || !accountLoaded || seatChosen) return;
    setSeatChosen(true);
    const own = game.seats.findIndex((s) => s?.user_id && s.user_id === userId);
    if (own >= 0) setSeat(own);
  }, [reviewing, game, accountLoaded, seatChosen, userId]);
  const wanted = reviewing && seatChosen && !(seat in reviews) ? seat : null;
  useEffect(() => {
    if (wanted === null) return;
    let alive = true;
    games.review(id, wanted).then((v) => alive && setReviews((all) => ({ ...all, [wanted]: v })))
      .catch(() => alive && setReviews((all) => ({ ...all, [wanted]: "failed" })));
    return () => { alive = false; };
  }, [id, wanted]);
  const showTab = (review: boolean) => {
    setReviewing(review);
    if (review) setShowAll(false);  // judge the moves by what could be seen
    window.history.replaceState(null, "", review ? "#review" : window.location.pathname);
  };

  const last = frames ? frames.length - 1 : 0;
  const step = useCallback((d: number) => setI((x) => Math.max(0, Math.min(last, x + d))), [last]);

  useReleasePointerFocus();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (typing(e.target)) return;
      if (e.key === "ArrowRight") step(1);
      if (e.key === "ArrowLeft") step(-1);
      if (e.key === " " && !pressable(e.target)) { e.preventDefault(); setPlaying((p) => !p); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step]);

  useEffect(() => {
    if (!playing) return;
    if (i >= last) { setPlaying(false); return; }
    const timer = setTimeout(() => step(1), 700);
    return () => clearTimeout(timer);
  }, [playing, i, last, step]);

  const names = useMemo(() => (game?.seats ?? []).map((s, k) => (s ? localName(s.name) : t("座位 {n}", { n: k + 1 }))),
    [game, t]);
  const frame = frames?.[i];
  const fixed = useMemo(() => {
    if (!frame) return undefined;
    const view = {
      ...frame.view,
      you: seat,
      players: frame.view.players.map((p) => (showAll || p.seat === seat ? p : { ...p, hand: null })),
    };
    return { view, names };
  }, [frame, seat, showAll, names]);

  if (error) {
    return <MissingState title={t(error)} message={t("錄影可能已經過期，或連結打錯了。")} linkLabel={t("回大廳")} />;
  }
  if (!frames || !frame || !fixed) {
    return <main className="flex h-dvh items-center justify-center text-mist">{t("載入錄影…")}</main>;
  }

  const decision = frame.decision;
  const ranked = decision
    ? Object.entries(decision.scores).map(([a, v]) => [Number(a), v] as const).sort((a, b) => b[1] - a[1]).slice(0, 5)
    : [];
  const review = reviews[seat];
  const here = notes.filter((n) => n.seq === i);

  return (
    <main className="flex h-dvh flex-col">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-felt-line px-3 py-1.5 text-sm sm:px-4 lg:gap-x-4 lg:py-2 short:py-0.5">
        <Link href="/" className="font-display text-xl">{t("麥醬")}</Link>
        <span className="min-w-0 flex-1 truncate text-mist sm:flex-none">
          {t("錄影・{wind}風圈第 {n} 手", { wind: windName(game?.round_wind ?? 0), n: (game?.hand_index ?? 0) + 1 })}
          {frame.view.dealer_streak > 0 && <span className="ml-1 text-gold">{t("連 {n}", { n: frame.view.dealer_streak })}</span>}
        </span>
        {/* second line on portrait phones, inline everywhere else */}
        <div className="flex min-w-0 items-center gap-3 text-mist max-sm:order-last max-sm:w-full">
          <label className="flex min-w-0 items-center gap-2">
            <span className="shrink-0">{t("視角")}</span>
            <select value={seat} onChange={(e) => { setSeatChosen(true); setSeat(Number(e.target.value)); }}
              className="min-w-0 truncate rounded border border-felt-line bg-felt-deep px-2 py-1 text-ivory">
              {names.map((n, k) => <option key={k} value={k}>{n}</option>)}
            </select>
          </label>
          <label className="flex shrink-0 items-center gap-2">
            <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
            {t("顯示所有手牌")}
          </label>
        </div>
        <div className="ml-auto flex shrink-0 gap-2">
          <button onClick={async () => {
            setActionError(null);
            try {
              const { url } = await games.replayUrl(id);
              window.location.href = url.startsWith("http") ? url : `${apiUrl()}${url}`;
            } catch {
              setActionError(t("無法下載錄影檔。"));
            }
          }} aria-label={t("下載錄影檔")} title={t("下載錄影檔")} className={headerButton}>
            <Download size={16} strokeWidth={2.4} aria-hidden="true" className="lg:hidden" />
            <span className="hidden lg:inline">{t("下載錄影檔")}</span>
          </button>
          <button onClick={() => navigator.clipboard?.writeText(window.location.href).then(() => setCopied(true))
            .catch(() => setActionError(t("無法複製連結。")))}
            aria-label={copied ? t("已複製") : t("分享連結")} title={t("分享連結")} className={headerButton}>
            {copied ? <Check size={16} strokeWidth={2.6} aria-hidden="true" className="lg:hidden" />
              : <Share2 size={16} strokeWidth={2.4} aria-hidden="true" className="lg:hidden" />}
            <span className="hidden lg:inline">{copied ? t("已複製") : t("分享連結")}</span>
          </button>
        </div>
        {actionError && <p role="alert" className="w-full text-zhong">{actionError}</p>}
      </header>
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row landscape:flex-row">
        <section ref={tableRef} className="relative min-h-0 min-w-0 flex-1 overflow-hidden">
          {layout && <TableFelt g={layout} />}
          <TableCanvas fixed={fixed} />
          {layout && <TableHud g={layout} view={fixed.view} names={fixed.names} />}
        </section>
        <aside id="replay-details" aria-label={t("這一步的詳情")} className={`${details ? "flex" : "hidden"} shrink-0 flex-col gap-4 overflow-y-auto border-felt-line p-4 text-sm max-lg:portrait:border-t max-lg:landscape:w-56 max-lg:landscape:border-l max-lg:landscape:p-3 md:max-lg:landscape:w-64 lg:flex lg:w-80 lg:border-l ${reviewing ? "max-lg:portrait:max-h-[42dvh]" : "max-lg:portrait:max-h-[30dvh]"}`}>
          <div role="tablist" aria-label={t("錄影資訊")} className="flex shrink-0 gap-1 rounded-full bg-black/25 p-1">
            {([[false, "過程"], [true, "檢討"]] as const).map(([on, label]) => (
              <button key={label} role="tab" aria-selected={reviewing === on} onClick={() => showTab(on)}
                className={`flex-1 rounded-full px-3 py-1 font-bold ${reviewing === on ? "bg-ivory text-ink" : "text-mist hover:text-ivory"}`}>
                {t(label)}
              </button>
            ))}
          </div>
          <div>
            <p className="text-mist">{t("第 {i} / {last} 步", { i, last })}</p>
            {/* the review is about the move made next; the one that led here would only confuse */}
            {!(reviewing && review && review !== "failed" && review.decisions.some((d) => d.step === i)) && <p className="mt-1 text-lg">
              {frame.actor === null ? t("開局") : `${names[frame.actor]} ${describeAction(frame.action!)}`}
            </p>}
          </div>
          {reviewing && (
            <ReviewPanel review={review && review !== "failed" ? review : null} failed={review === "failed"}
              name={names[seat] ?? ""} step={i} onJump={(k) => { setPlaying(false); setI(k); }}
              onRetry={() => setReviews((all) => Object.fromEntries(Object.entries(all).filter(([k]) => Number(k) !== seat)))} />
          )}
          {!reviewing && decision && (
            <div>
              <h2 className="font-display text-xl">{t("AI 的判斷")}{decision.timeout ? t("（逾時代打）") : ""}</h2>
              <ol className="mt-2 space-y-1">
                {ranked.map(([a, v]) => (
                  <li key={a} className={`flex justify-between ${a === decision.chosen ? "text-ivory" : "text-mist"}`}>
                    <span>{actionLabel(a)}{a === decision.chosen ? t("（選擇）") : ""}</span>
                    <span className="tabular">{v.toFixed(2)}</span>
                  </li>
                ))}
              </ol>
            </div>
          )}
          {!reviewing && i === last && game?.result && (
            <div>
              <h2 className="font-display text-xl">{t("結果")}</h2>
              <p className="mt-1">
                {game.result.kind === "DRAW" ? t("流局")
                  : t(game.result.self_draw ? "{who} 自摸" : "{who} 胡牌", { who: names[game.result.winner!] })}
              </p>
              <p className="text-mist">
                {(game.result.tai_breakdown ?? []).map((x) => `${taiName(x.id, x.name)} ${x.tai}`).join(t("、"))}
              </p>
            </div>
          )}
          <div hidden={reviewing}>
            <h2 className="font-display text-xl">{t("這一步的筆記")}</h2>
            {here.length === 0 && <p className="mt-1 text-mist">{t("還沒有筆記。")}</p>}
            {here.map((n) => <p key={n.id} className="mt-1"><span className="text-mist">{t("{user}：", { user: localName(n.user) })}</span>{n.note}</p>)}
            {authToken() ? (
              <form className="mt-2 flex gap-2" onSubmit={async (e) => {
                e.preventDefault();
                if (!draft.trim()) return;
                setActionError(null);
                try {
                  const n = await games.annotate(id, i, draft.trim());
                  setNotes([...notes, n]);
                  setDraft("");
                } catch (err) {
                  setActionError(err instanceof ApiError ? err.message : t("無法新增筆記。"));
                }
              }}>
                <input value={draft} onChange={(e) => setDraft(e.target.value.slice(0, 500))} aria-label={t("新增筆記")}
                  className="min-w-0 flex-1 rounded border border-felt-line bg-felt-deep px-2 py-1" placeholder={t("寫下想法")} />
                <button className="rounded border border-ivory/30 px-2">{t("新增")}</button>
              </form>
            ) : <p className="mt-1 text-xs text-mist">{t("登入後可以新增筆記。")}</p>}
          </div>
        </aside>
      </div>
      <footer className="flex flex-wrap items-center gap-2 border-t border-felt-line px-3 py-2 sm:gap-3 sm:px-4 lg:py-3 short:py-1">
        <button onClick={() => step(-1)} aria-label={t("上一步")} className="shrink-0 rounded border border-ivory/30 px-3 py-1">‹</button>
        <button onClick={() => setPlaying(!playing)} className="w-16 shrink-0 rounded bg-ivory py-1 text-center whitespace-nowrap text-ink">
          {playing ? t("暫停") : t("播放")}
        </button>
        <button onClick={() => step(1)} aria-label={t("下一步")} className="shrink-0 rounded border border-ivory/30 px-3 py-1">›</button>
        {/* reviewing on a portrait phone, the marks need the whole width */}
        <div className={`relative flex min-w-0 flex-1 items-center ${reviewing ? "max-sm:order-first max-sm:mt-1 max-sm:basis-full" : ""}`}>
          {reviewing && review && review !== "failed" && <ReviewMarks review={review} last={last} />}
          <input type="range" min={0} max={last} value={i} onChange={(e) => setI(Number(e.target.value))}
            aria-label={t("時間軸")} className="w-full min-w-0 accent-ivory" />
        </div>
        <span className="tabular ml-auto shrink-0 text-right text-mist lg:w-20">{i}/{last}</span>
        <button onClick={() => setDetails(!details)} aria-expanded={details} aria-controls="replay-details"
          className={`flex shrink-0 items-center gap-1.5 rounded border border-ivory/30 px-2 py-1 whitespace-nowrap lg:hidden ${details ? "bg-ivory/15" : ""}`}>
          <PanelRight size={16} strokeWidth={2.4} aria-hidden="true" className="portrait:rotate-90" />{t("詳情")}
        </button>
      </footer>
    </main>
  );
}
