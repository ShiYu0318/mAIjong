"use client";

import { History } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { GameIcon } from "@/components/Game/GameIcon";
import { Panel } from "@/components/Game/Panel";
import { MatchHistory } from "@/components/Profile/MatchHistory";
import { Stats } from "@/components/Profile/Stats";
import { type PlayerStats, profileApi } from "@/lib/api";
import { useT } from "@/lib/i18n";

/** The player's own results: statistics and recent matches, or a way into the first game. */
export function Record({ userId }: { userId: string }) {
  const t = useT();
  const [data, setData] = useState<{ stats: PlayerStats; history: Awaited<ReturnType<typeof profileApi.history>> } | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    let alive = true;
    setFailed(false);
    Promise.all([profileApi.stats(), profileApi.history(1)])
      .then(([stats, history]) => alive && setData({ stats, history }))
      .catch(() => alive && setFailed(true));
    return () => { alive = false; };
  }, []);
  useEffect(() => load(), [load, userId]);

  if (failed) {
    return (
      <Panel className="mt-5" role="alert">
        <p>{t("戰績暫時讀不到。")}</p>
        <button onClick={load} className="mt-2 text-cyan underline">{t("再試一次")}</button>
      </Panel>
    );
  }
  if (!data) return <p className="mt-5 text-mist" role="status">{t("載入中…")}</p>;
  if (data.history.total === 0) {
    return (
      <Panel className="mt-5 flex flex-col items-center gap-3 py-8 text-center">
        <GameIcon icon={History} tone="cyan" size={64} />
        <h2 className="font-display text-2xl font-black">{t("還沒有牌局紀錄")}</h2>
        <p className="max-w-md text-ivory-dim">{t("打完第一手，胡牌率、名次和每一手的錄影與檢討就會出現在這裡。")}</p>
        <Link href="/" className="btn-game btn-primary mt-2 px-8 py-3 text-lg">{t("去打一場")}</Link>
      </Panel>
    );
  }
  return <><Stats stats={data.stats} /><MatchHistory key={userId} first={data.history} /></>;
}
