/** Table helpers the player switches on: automatic moves and speech bubbles. */
import { create } from "zustand";
import type { AutoFlags } from "@/lib/autoPlay";

const WIN_KEY = "maijong.autoWin";
const MUTE_KEY = "maijong.muteBubbles";

const save = (key: string, on: boolean) => {
  try {
    localStorage.setItem(key, on ? "1" : "0");
  } catch {
    /* private mode */
  }
};

interface AssistState {
  auto: AutoFlags;
  /** hide what the other players say above their seats (the chat keeps it) */
  bubblesMuted: boolean;
  setAuto: (key: keyof AutoFlags, on: boolean) => void;
  setBubblesMuted: (muted: boolean) => void;
  /** a new hand: only 自動胡 carries over */
  newHand: () => void;
  load: () => void;
}

export const useAssist = create<AssistState>((set, get) => ({
  auto: { win: false, pass: false, discard: false },
  bubblesMuted: false,
  setAuto: (key, on) => {
    if (key === "win") save(WIN_KEY, on);
    set({ auto: { ...get().auto, [key]: on } });
  },
  setBubblesMuted: (bubblesMuted) => {
    save(MUTE_KEY, bubblesMuted);
    set({ bubblesMuted });
  },
  newHand: () => {
    const { auto } = get();
    if (auto.pass || auto.discard) set({ auto: { ...auto, pass: false, discard: false } });
  },
  load: () => {
    try {
      set({
        auto: { ...get().auto, win: localStorage.getItem(WIN_KEY) === "1" },
        bubblesMuted: localStorage.getItem(MUTE_KEY) === "1",
      });
    } catch {
      /* ignore */
    }
  },
}));
