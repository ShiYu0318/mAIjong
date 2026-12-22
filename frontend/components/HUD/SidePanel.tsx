"use client";

import { MessageSquareText } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Sheet } from "@/components/HUD/Sheet";
import { chatText } from "@/content/phrases";
import { useT } from "@/lib/i18n";
import { useGame } from "@/store/gameStore";

type Tab = "log" | "chat";

export function SidePanel({ names, initialTab = "log", onChatSeen }: {
  names: string[]; initialTab?: Tab; onChatSeen?: () => void;
}) {
  const log = useGame((s) => s.log);
  const chat = useGame((s) => s.chat);
  const sendChat = useGame((s) => s.sendChat);
  const watching = useGame((s) => s.seat === null);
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
            <p key={i} className="py-0.5"><span className="text-mist">{t("{user}：", { user: names[c.seat] })}</span>{chatText(c, t)}</p>
          ))}
        <div ref={endRef} />
      </div>
      {tab === "chat" && !watching && (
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
 * counts the messages that came in meanwhile. */
export function SideSheet({ names }: { names: string[] }) {
  const chat = useGame((s) => s.chat);
  const mySeat = useGame((s) => s.seat);
  const t = useT();
  const [open, setOpen] = useState(false);
  const [seenAt, setSeenAt] = useState(0);
  const unread = chat.filter((c) => c.at > seenAt && c.seat !== mySeat).length;
  const onChatSeen = useCallback(() => setSeenAt(useGame.getState().chat.at(-1)?.at ?? 0), []);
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
        <Sheet label={t("牌局紀錄與聊天")} onClose={() => setOpen(false)} belowLg>
          <SidePanel names={names} initialTab={unread ? "chat" : "log"} onChatSeen={onChatSeen} />
        </Sheet>
      )}
    </div>
  );
}
