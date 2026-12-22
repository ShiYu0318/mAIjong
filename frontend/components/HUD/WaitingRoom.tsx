"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Check, Copy, Crown, LogOut } from "lucide-react";
import { PlayerBar } from "@/components/Account/PlayerBar";
import { Avatar } from "@/components/Game/Avatar";
import { GameButton } from "@/components/Game/GameButton";
import { SpectatorCount } from "@/components/HUD/Spectator";
import { rooms } from "@/lib/api";
import { localName, useT } from "@/lib/i18n";
import type { RoomInfo } from "@/lib/protocol";
import { sfx } from "@/lib/sfx";
import { TAI_RULES, taiRulesSummary } from "@/lib/taiRules";

const LEVEL = ["", "初學", "入門", "普通", "進階", "高手"];

/** Copy without the clipboard API, which browsers only offer on https and localhost (not on
 * the http address of a machine on the same Wi-Fi). */
async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement("textarea");
    box.value = text;
    box.readOnly = true;
    box.style.cssText = "position:fixed;top:0;opacity:0";
    document.body.append(box);
    box.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    } finally {
      box.remove();
    }
  }
}

export function WaitingRoom({ room, seat, onLeave }: {
  room: RoomInfo; seat: number | null; onLeave: () => Promise<void>;
}) {
  const t = useT();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"start" | "leave" | null>(null);
  const [copied, setCopied] = useState<"no" | "yes" | "failed">("no");
  const start = async () => {
    setBusy("start");
    setError(null);
    try {
      await rooms.start(room.room_id);
    } catch (e) {
      sfx.error();
      setError(e instanceof Error ? e.message : t("無法開始"));
      setBusy(null);
    }
  };
  const leave = async () => {
    setBusy("leave");
    setError(null);
    try {
      await onLeave();
    } catch (e) {
      sfx.error();
      setError(e instanceof Error ? e.message : t("無法離開"));
      setBusy(null);
    }
  };
  useEffect(() => {
    if (copied !== "yes") return;
    const id = setTimeout(() => setCopied("no"), 2500);
    return () => clearTimeout(id);
  }, [copied]);
  const link = typeof window !== "undefined" ? window.location.href : "";
  const quick = room.type === "QUICK";
  const taiList = taiRulesSummary(room.config.tai_rules);
  // a table without a host account can be started by anyone sitting at it
  const canStart = seat !== null
    && (quick || room.host_id === null || room.seats[seat]?.user_id === room.host_id);
  // a fresh deadline each time the server reports how long is left (no clock comparison)
  const fillAt = useMemo(() => (room.fill_in != null ? Date.now() + room.fill_in * 1000 : null), [room]);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (fillAt === null) return;
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, [fillAt]);
  const left = fillAt === null ? null : Math.max(0, Math.ceil((fillAt - now) / 1000));
  return (
    <main className="mx-auto max-w-3xl px-4 pt-4 pb-12 sm:px-8">
      <header className="flex justify-end"><PlayerBar compact /></header>
      <section className="panel mt-8 animate-pop-in p-6 sm:p-8">
        <div className="flex items-start justify-between gap-3">
          <h1 className="font-display text-5xl font-black">{quick ? t("配對中…") : t("等待開局")}</h1>
          <SpectatorCount />
        </div>
        <p className="mt-2 text-mist">
          {quick
            ? left !== null && left > 0
              ? t("正在找實力相近的玩家；{n} 秒後由 AI 補滿空位。", { n: left })
              : t("沒有等到其他玩家，AI 正在入座。")
            : seat === null ? t("你正在觀戰，開打後會直接看到牌桌。")
              : canStart ? t("把房間碼給朋友，或直接開始，空位會由 AI 補上。")
              : t("把房間碼給朋友；房主開始後，空位會由 AI 補上。")}
        </p>
        {quick && left !== null && (
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-black/30" aria-hidden="true">
            <div className="h-full rounded-full bg-gradient-to-r from-gold to-amber transition-[width] duration-500"
              style={{ width: `${Math.min(100, (left / 30) * 100)}%` }} />
          </div>
        )}
        {taiList && (
          <p className="mt-2 font-bold text-gold">
            {t("台數規則：{name}（{list}）", { name: t(TAI_RULES[room.config.tai_rules!].label), list: taiList })}
          </p>
        )}
        {!quick && <div className="mt-6 flex flex-wrap items-center gap-4">
          <span className="tabular rounded-2xl bg-black/30 px-5 py-2 font-display text-5xl font-black tracking-[0.18em] text-gold">
            {room.code}
          </span>
          <GameButton variant={copied === "yes" ? "green" : "ghost"} size="sm" className="flex items-center gap-1.5"
            onClick={async () => setCopied(await copyText(link) ? "yes" : "failed")}>
            {copied === "yes" ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
            <span aria-live="polite">{copied === "yes" ? t("已複製連結") : t("複製邀請連結")}</span>
          </GameButton>
        </div>}
        {copied === "failed" && (
          <label className="mt-3 block text-sm text-mist">
            {t("無法自動複製，請長按或按 Ctrl+C 複製這個連結：")}
            <input readOnly autoFocus value={link} aria-label={t("邀請連結")} onFocus={(e) => e.target.select()}
              className="mt-1 w-full rounded-xl border border-white/10 bg-felt-deep px-3 py-2 text-ivory" />
          </label>
        )}
        <ul className="mt-6 grid gap-3 sm:grid-cols-2">
          {room.seats.map((s, i) => (
            <li key={i} className={`flex animate-rise items-center gap-3 rounded-2xl p-3 ${seat === i ? "bg-gold/15 ring-1 ring-gold/60" : "bg-black/20"}`}
              style={{ animationDelay: `${i * 70}ms` }}>
              {s ? <Avatar name={s.name} size={40} /> : (
                <span className="flex size-[48px] items-center justify-center rounded-full border-2 border-dashed border-white/25 text-mist">?</span>
              )}
              <span className="flex-1">
                <span className="block text-sm text-mist">{t("座位 {n}", { n: i + 1 })}{seat === i ? t("（你）") : ""}</span>
                <span className="block font-black">
                  {s === null ? t("空位") : s.is_bot ? t("AI {level}", { level: t(LEVEL[s.bot_level ?? 3]) }) : localName(s.name)}
                </span>
              </span>
              {s && room.host_id !== null && s.user_id === room.host_id && (
                <span className="flex shrink-0 items-center gap-1 rounded-full bg-gold/20 px-2.5 py-1 text-xs font-black text-gold">
                  <Crown size={13} strokeWidth={2.6} aria-hidden="true" />{t("房主")}
                </span>
              )}
            </li>
          ))}
        </ul>
        {error && <p role="alert" className="mt-4 animate-wiggle font-bold text-zhong">{error}</p>}
        {canStart ? (
          <GameButton size="xl" className="mt-8 w-full" onClick={start} disabled={busy !== null}>
            {busy === "start" ? t("開局中…") : quick ? t("不等了，直接和 AI 開打") : t("開始")}
          </GameButton>
        ) : (
          <p role="status" className="mt-8 rounded-2xl bg-black/20 px-4 py-4 text-center text-lg font-black text-ivory-dim">
            {seat === null ? t("等待開局…") : t("等待房主開始…")}
          </p>
        )}
        {seat === null ? (
          <p className="mt-4 text-center">
            <Link href="/" className="font-bold text-ivory-dim underline-offset-4 hover:text-ivory hover:underline">{t("回大廳")}</Link>
          </p>
        ) : (
          <div className="mt-4 text-center">
            <GameButton variant="ghost" size="sm" className="inline-flex items-center gap-1.5" onClick={leave}
              disabled={busy !== null}>
              <LogOut size={16} aria-hidden="true" />{t("離開座位")}
            </GameButton>
          </div>
        )}
      </section>
    </main>
  );
}
