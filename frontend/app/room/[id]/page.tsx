"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Eye } from "lucide-react";
import { ActionBar, ReadyWaits, TileInfo } from "@/components/HUD/ActionBar";
import { AwayNotice } from "@/components/HUD/AwayNotice";
import { CoachNote } from "@/components/HUD/CoachNote";
import { ScenarioBanner, ScenarioFeedback } from "@/components/HUD/ScenarioPanel";
import { HintPanel } from "@/components/HUD/HintPanel";
import { ResultOverlay } from "@/components/HUD/ResultOverlay";
import { SidePanel } from "@/components/HUD/SidePanel";
import { AutoPlay } from "@/components/HUD/AutoPlay";
import { TableTools } from "@/components/HUD/TableTools";
import { HandList, TableAnnouncer, useTableKeys } from "@/components/HUD/TableAccess";
import { TableFelt, TableHud, useTableLayout } from "@/components/Board/TableOverlay";
import { GameButton } from "@/components/Game/GameButton";
import { SeatSwitch, SpectatorBanner, SpectatorCount } from "@/components/HUD/Spectator";
import { WaitingRoom } from "@/components/HUD/WaitingRoom";
import { ApiError, clearTicket, loadTicket, rooms, saveTicket } from "@/lib/api";
import { MissingState } from "@/components/Game/MissingState";
import type { RoomInfo } from "@/lib/protocol";
import { localName, translate, useT } from "@/lib/i18n";
import { windName } from "@/lib/tiles";
import { besideMyPanel } from "@/lib/tableLayout";
import { GameSocket } from "@/lib/ws";
import { useGame } from "@/store/gameStore";

const TableCanvas = dynamic(() => import("@/components/Board/TableCanvas").then((m) => m.TableCanvas), {
  ssr: false,
});

const STATUS_TEXT: Record<string, string> = {
  connecting: "連線中…",
  reconnecting: "連線中斷，重新連線中…",
  closed: "已離線",
};

export default function RoomPage() {
  const { id } = useParams<{ id: string }>();
  // a rematch goes from one table straight to the next: start over with nothing of the old one
  return <RoomView key={id} id={id} />;
}

function RoomView({ id }: { id: string }) {
  const [ticket, setTicket] = useState<{ seat: number; token: string } | null | undefined>(undefined);
  const router = useRouter();
  const leaving = useRef(false);
  /** without a ticket: looking on from outside instead of at the invite page */
  const [watching, setWatching] = useState(false);
  const [name, setName] = useState("");
  const [joinError, setJoinError] = useState<string | null>(null);
  /** the table an invite link points at, looked up before offering a seat */
  const [invite, setInvite] = useState<RoomInfo | "missing" | null>(null);
  const status = useGame((s) => s.status);
  const room = useGame((s) => s.room);
  const view = useGame((s) => s.view);
  const seat = useGame((s) => s.seat);
  const error = useGame((s) => s.error);
  const t = useT();
  const [tableRef, layout] = useTableLayout();
  useTableKeys();

  useEffect(() => {
    useGame.getState().reset();
    setTicket(loadTicket(id));
  }, [id]);

  useEffect(() => {
    if (ticket !== null || watching) return;
    rooms.get(id).then(setInvite).catch(() => setInvite("missing"));
  }, [id, ticket, watching]);

  useEffect(() => {
    if (!ticket && !watching) return;
    useGame.getState().reset();
    const sock = new GameSocket(id, ticket?.token ?? null, () => {
      if (leaving.current) return;  // our own goodbye; we are on the way to the lobby
      // fall back to the invite page, which says what became of the table
      setInvite(null);
      setWatching(false);
      if (!ticket) return;
      clearTicket(id);
      setTicket(null);
    });
    sock.connect();
    return () => sock.close();
  }, [id, ticket, watching]);

  const leave = async () => {
    if (!ticket) return;
    leaving.current = true;
    try {
      await rooms.leave(id, ticket.token);
    } catch (e) {
      leaving.current = false;
      throw e;
    }
    clearTicket(id);
    router.push("/");
  };

  if (ticket === undefined) return null;

  if (ticket === null && !watching) {
    if (invite === null) return null;
    const watch = invite !== "missing" && invite.type !== "PRACTICE" && (
      <GameButton size="lg" onClick={() => setWatching(true)}>
        <Eye size={20} strokeWidth={2.6} aria-hidden="true" />{t("觀戰")}
      </GameButton>
    );
    if (invite === "missing") {
      return <MissingState title={t("找不到這個房間。")} message={t("這一桌可能已經結束，或連結打錯了。")} linkLabel={t("回大廳")} />;
    }
    if (invite.status === "GAME_END") {
      return <MissingState title={t("這一桌已經打完了。")} message={t("請朋友按「再來一場」後，把新的房間碼給你。")} linkLabel={t("回大廳")} />;
    }
    if (invite.status !== "WAITING") {
      return <MissingState title={t("牌局已經開始了。")} linkLabel={t("回大廳")} action={watch}
        message={watch ? t("這一桌已經開打，不能入座，但可以在旁邊看。") : t("這一桌已經開打，無法再入座。")} />;
    }
    if (!invite.seats.some((x) => x === null)) {
      return <MissingState title={t("這桌已經坐滿了。")} message={t("請朋友開一桌留空位給你，或回大廳快速配對。")} linkLabel={t("回大廳")} action={watch} />;
    }
    return (
      <main className="mx-auto max-w-md px-5 py-16">
        <section className="panel animate-pop-in p-6 sm:p-8">
          <h1 className="font-display text-4xl font-black">{t("加入這一桌")}</h1>
          <p className="mt-2 text-mist">
            {t("房間碼")}{" "}
            <span className="tabular font-display text-xl font-black tracking-[0.18em] text-gold">{invite.code}</span>
          </p>
          <form className="mt-6 flex gap-2" onSubmit={async (e) => {
            e.preventDefault();
            try {
              const j = await rooms.join(id, name || undefined);
              saveTicket(id, j);
              setTicket({ seat: j.seat, token: j.ws_token });
            } catch (err) {
              setJoinError(err instanceof ApiError ? err.message : t("無法加入"));
            }
          }}>
            <input value={name} onChange={(e) => setName(e.target.value.slice(0, 20))} placeholder={t("暱稱")}
              aria-label={t("暱稱")} className="min-w-0 flex-1 rounded-xl border border-white/10 bg-felt-deep px-3 py-2" />
            <GameButton type="submit" className="shrink-0">{t("入座")}</GameButton>
          </form>
          {joinError && <p role="alert" className="mt-3 font-bold text-zhong">{joinError}</p>}
        </section>
        <Link href="/" className="mt-6 inline-block text-mist underline">{t("回大廳")}</Link>
      </main>
    );
  }

  const names = (room?.seats ?? []).map((s, i) => (s ? localName(s.name) : t("座位 {n}", { n: i + 1 })));

  if (room?.status === "WAITING" || (!view && room)) {
    return room.status === "WAITING" ? <WaitingRoom room={room} seat={seat} onLeave={leave} /> : <Loading />;
  }
  if (!room) return <Loading text={t(STATUS_TEXT[status] ?? "載入中…")} />;

  return (
    <main className="flex h-dvh flex-col">
      <div role="dialog" aria-label={t("請橫向遊玩")} className="table-rotate fixed inset-0 z-50 flex-col items-center justify-center gap-5 bg-[#10162e] px-8 text-center">
        <span aria-hidden="true" className="text-6xl">↻</span>
        <h1 className="font-display text-3xl font-black">{t("請橫向遊玩")}</h1>
        <p className="max-w-xs text-mist">{t("將手機轉成橫向，完整查看四家牌面與手牌。")}</p>
        <Link href="/" className="mt-4 text-gold underline">{t("回大廳")}</Link>
      </div>
      <header className="relative z-30 flex items-center gap-3 border-b border-white/10 bg-black/25 px-3 py-2 text-sm whitespace-nowrap backdrop-blur short:py-0.5 sm:gap-4 sm:px-4">
        <Link href="/" className="font-display text-xl font-black text-gold">{t("麥醬")}</Link>
        <span className="text-mist"><span className="hidden sm:inline">{t("房間")} </span><span className="tabular text-ivory">{room.code}</span></span>
        {view && (
          <span className="text-mist">
            {t("{wind}風圈・第 {n} 手", { wind: windName(view.round_wind), n: view.hand_no ?? (room.match?.hands_played ?? 0) + 1 })}
            {view.dealer_streak > 0 && <span className="ml-1 text-gold">{t("連 {n}", { n: view.dealer_streak })}</span>}
          </span>
        )}
        {STATUS_TEXT[status] && <span className="min-w-0 truncate text-zhong">{t(STATUS_TEXT[status])}</span>}
        <SpectatorCount />
        <TableTools names={names} />
      </header>
      <div className="flex min-h-0 flex-1">
        <section ref={tableRef} className="relative min-w-0 flex-1 overflow-hidden">
          {layout && <TableFelt g={layout} />}
          <TableCanvas />
          {layout && view && (
            <TableHud g={layout} view={view} names={names} timeLimit={room.config.time_limit} />
          )}
          {layout && <AutoPlay g={layout} />}
          <HandList />
          <TableAnnouncer />
          {/* two strips beside our own panel, so neither help text nor buttons cover it */}
          {layout && (
            <div className="pointer-events-none absolute inset-x-3 z-10 flex items-end justify-between"
              style={{ bottom: layout.handBlock + layout.handH * 0.28 + 4, ["--strip" as string]: `${besideMyPanel(layout)}px` }}>
              <div className="flex w-(--strip) flex-col items-start gap-2 [&>*]:pointer-events-auto">
                {watching ? <SpectatorBanner names={names} /> : <><CoachNote /><ReadyWaits /><TileInfo /></>}
              </div>
              <div className="flex w-(--strip) flex-col items-end [&>*]:pointer-events-auto">{watching ? <SeatSwitch /> : <div className="table-actions"><ActionBar /></div>}</div>
            </div>
          )}
          {error && (
            <p role="alert" className="absolute top-3 left-1/2 z-10 -translate-x-1/2 rounded-md bg-zhong/90 px-3 py-1.5 text-sm">
              {error}
            </p>
          )}
          {!watching && <HintPanel />}
          <AwayNotice names={names} />
          {room.scenario && <ScenarioBanner info={room.scenario} />}
          {room.scenario && <ScenarioFeedback info={room.scenario} />}
          <ResultOverlay names={names} />
        </section>
        <div className="hidden w-72 shrink-0 p-3 lg:block">
          <SidePanel names={names} />
        </div>
      </div>
    </main>
  );
}

function Loading({ text = translate("載入中…") }: { text?: string }) {
  return <main className="flex h-dvh items-center justify-center text-mist">{text}</main>;
}
