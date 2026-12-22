"use client";

import { MessageSquareText, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useT } from "@/lib/i18n";
import { useGame } from "@/store/gameStore";

type Tab = "log" | "chat";

export function SidePanel({ names, initialTab = "log", onChatSeen }: {
  names: string[]; initialTab?: Tab; onChatSeen?: () => void;
}) {
  const log = useGame((s) => s.log);
  const chat = useGame((s) => s.chat);
  const sendChat = useGame((s) => s.sendChat);
  const t = useT();
  const [tab, setTab] = useState<Tab>(initialTab);
  const [text, setText] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [log, chat, tab]);
  useEffect(() => {
    if (tab === "chat") onChatSeen?.();
  }, [chat, tab, onChatSeen]);

  return (
    <aside className="flex h-full flex-col rounded-xl border border-felt-line bg-felt-deep/80 text-sm">
      <div className="flex border-b border-felt-line" role="tablist">
        {(["log", "chat"] as const).map((tb) => (
          <button key={tb} role="tab" aria-selected={tab === tb} onClick={() => setTab(tb)}
            className={`flex-1 py-2 ${tab === tb ? "text-ivory" : "text-mist"}`}>
            {tb === "log" ? t("牌局紀錄") : `${t("聊天")}${chat.length ? ` (${chat.length})` : ""}`}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-3 py-2">
        {tab === "log"
          ? log.map((l, i) => <p key={i} className="py-0.5 text-mist">{l}</p>)
          : chat.map((c, i) => (
            <p key={i} className="py-0.5"><span className="text-mist">{t("{user}：", { user: names[c.seat] })}</span>{c.message}</p>
          ))}
        <div ref={endRef} />
      </div>
      {tab === "chat" && (
        <form className="flex gap-2 border-t border-felt-line p-2" onSubmit={(e) => {
          e.preventDefault();
          sendChat(text);
          setText("");
        }}>
          <input value={text} onChange={(e) => setText(e.target.value.slice(0, 200))} aria-label={t("聊天訊息")}
            className="min-w-0 flex-1 rounded-md border border-felt-line bg-felt px-2 py-1.5" placeholder={t("說點什麼")} />
          <button className="rounded-md border border-ivory/30 px-3">{t("送出")}</button>
        </form>
      )}
    </aside>
  );
}

/** Below `lg` the panel has no room beside the table: a header button opens it as a sheet and
 * counts the messages that came in meanwhile. A native modal dialog keeps focus inside, closes
 * on Esc and gives focus back to the button. */
export function SideSheet({ names }: { names: string[] }) {
  const chat = useGame((s) => s.chat);
  const mySeat = useGame((s) => s.seat);
  const t = useT();
  const [open, setOpen] = useState(false);
  const [seenAt, setSeenAt] = useState(0);
  const ref = useRef<HTMLDialogElement>(null);
  const unread = chat.filter((c) => c.at > seenAt && c.seat !== mySeat).length;
  const onChatSeen = useCallback(() => setSeenAt(useGame.getState().chat.at(-1)?.at ?? 0), []);
  useEffect(() => {
    if (!open) return;
    ref.current?.showModal();
    // widened past `lg`: the panel is beside the table again
    const wide = window.matchMedia("(min-width: 64rem)");
    const close = () => ref.current?.close();
    wide.addEventListener("change", close);
    return () => wide.removeEventListener("change", close);
  }, [open]);
  return (
    <div className="lg:hidden">
      <button type="button" onClick={() => setOpen(true)} aria-haspopup="dialog" aria-expanded={open}
        aria-label={unread ? t("牌局紀錄與聊天，{n} 則未讀", { n: unread }) : t("牌局紀錄與聊天")}
        className="relative flex size-9 items-center justify-center rounded-full bg-black/25 text-ivory hover:bg-black/40">
        <MessageSquareText size={18} strokeWidth={2.4} aria-hidden="true" />
        {unread > 0 && (
          <span data-unread className="tabular absolute -top-1 -right-1 min-w-4.5 rounded-full bg-zhong px-1 text-center text-[11px] leading-4.5 font-black">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>
      {open && (
        <dialog ref={ref} aria-label={t("牌局紀錄與聊天")} onClose={() => setOpen(false)}
          onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}
          className="fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-80 max-w-[85vw] bg-transparent text-ivory backdrop:bg-black/40">
          <div className="flex h-full flex-col gap-2 bg-felt p-3 whitespace-normal shadow-2xl">
            <button type="button" onClick={() => ref.current?.close()} aria-label={t("關閉")}
              className="flex size-9 shrink-0 items-center justify-center self-end rounded-full bg-black/25 hover:bg-black/40">
              <X size={18} strokeWidth={2.6} aria-hidden="true" />
            </button>
            <div className="min-h-0 flex-1">
              <SidePanel names={names} initialTab={unread ? "chat" : "log"} onChatSeen={onChatSeen} />
            </div>
          </div>
        </dialog>
      )}
    </div>
  );
}
