import { create } from "zustand";
import { useToasts } from "@/components/Game/Toasts";
import { account, ApiError, authToken, profileApi, setAuthToken, tokenAge, type Profile, type UserInfo } from "@/lib/api";
import { translate } from "@/lib/i18n";
import { sfx } from "@/lib/sfx";
import { setTileBack, type TileBack } from "@/lib/tilePainter";
import { CircleCheck, KeyRound, Trophy } from "lucide-react";

/** A progression event pushed by the server after a hand (backend/progression.py). */
export interface ProgressEvent {
  type: "XP" | "LEVEL_UP" | "MISSION_DONE" | "ACHIEVEMENT" | "MATCH_REWARD" | "STATE";
  [key: string]: unknown;
}

interface AccountState {
  user: UserInfo | null;
  profile: Profile | null;
  loaded: boolean;
  lastXp: number;
  /** level and experience before the latest hand's rewards, so the result can grow the bar */
  xpBefore: { level: number; xp: number; xp_next: number } | null;
  resetHandRewards: () => void;
  /** set by a LEVEL_UP event; LevelUpShow plays the full-screen moment and clears it */
  levelUp: { level: number; coins: number } | null;
  clearLevelUp: () => void;
  load: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  applyProgress: (events: ProgressEvent[]) => void;
  signIn: (token: string, user: UserInfo) => void;
  signOut: () => void;
}

function applyCosmetics(profile: Profile) {
  setTileBack((profile.equipped.tile_back ?? "jade") as TileBack);
}

let loading: Promise<void> | null = null;
let synced = false; // the last attempt reached the server
let failures = 0;
let retryTimer: ReturnType<typeof setTimeout> | undefined;
let listening = false;

const isExpired = (e: unknown) => e instanceof ApiError && e.status === 401;

/** Offline, server restarting or rate limited: the token is still good, so keep asking. */
function retryLater() {
  synced = false;
  clearTimeout(retryTimer);
  retryTimer = setTimeout(() => void useAccount.getState().load(), Math.min(60_000, 2_000 * 2 ** failures++));
}

/** Coming back to the page or online: catch up after a failure, or renew an ageing token. */
function listen() {
  if (listening) return;
  listening = true;
  const wake = () => {
    if (document.visibilityState === "hidden") return;
    if (synced) void renewToken();
    else void useAccount.getState().load();
  };
  window.addEventListener("focus", wake);
  window.addEventListener("online", wake);
  document.addEventListener("visibilitychange", wake);
}

const RENEW_AFTER = 24 * 3600;
let renewing = false;

/** Swap a token older than a day for a fresh one, so an active player never expires. */
async function renewToken() {
  const token = authToken();
  const age = token && tokenAge(token);
  // a device clock that is far behind makes the age negative; renew then too
  if (renewing || typeof age !== "number" || Math.abs(age) < RENEW_AFTER) return;
  renewing = true;
  try {
    const r = await account.refresh();
    if (authToken() === token) setAuthToken(r.token); // not after signing in or out meanwhile
  } catch {
    /* the current token still works; the next visit tries again */
  } finally {
    renewing = false;
  }
}

export const useAccount = create<AccountState>((set, get) => ({
  user: null,
  profile: null,
  loaded: false,
  lastXp: 0,
  xpBefore: null,
  resetHandRewards: () => set({ lastXp: 0, xpBefore: null }),
  levelUp: null,
  clearLevelUp: () => set({ levelUp: null }),
  load: () => {
    listen();
    clearTimeout(retryTimer);
    // every visitor gets a (guest) account so levels, missions and coins always work
    loading ??= (async () => {
      let token = authToken();
      let again = false; // signed in or out while waiting, or the session has ended
      try {
        if (!token) {
          const g = await account.guest();
          if (authToken()) return void (again = true);
          setAuthToken(g.token);
          token = authToken();
          set({ user: g.user });
          if (!token) return; // storage unavailable: play without an account
        }
        const user = await account.me();
        const profile = await profileApi.me();
        if (authToken() !== token) return void (again = true);
        applyCosmetics(profile);
        set({ user, profile });
        synced = true;
        failures = 0;
        void renewToken();
      } catch (e) {
        if (authToken() !== token) return void (again = true);
        if (token && isExpired(e)) {
          // only the server's own refusal ends the session; start over as a guest
          setAuthToken(null);
          set({ user: null, profile: null });
          useToasts.getState().push({ icon: KeyRound, tone: "pink", title: translate("登入已過期"),
            body: translate("有綁定帳號的話，請重新登入。") });
          again = failures === 0;
        }
        retryLater();
      } finally {
        set({ loaded: true });
        loading = null;
        if (again) void get().load();
      }
    })();
    return loading;
  },
  refreshProfile: async () => {
    try {
      const profile = await profileApi.me();
      applyCosmetics(profile);
      set({ profile, user: profile.user });
      void renewToken();
    } catch {
      /* offline or signed out */
    }
  },
  applyProgress: (events) => {
    const push = useToasts.getState().push;
    let gained = 0;
    for (const e of events) {
      switch (e.type) {
        case "XP":
          gained += Number(e.xp);
          break;
        case "LEVEL_UP":
          sfx.levelUp();
          set({ levelUp: { level: Number(e.level), coins: Number(e.coins) } });
          break;
        case "MISSION_DONE":
          push({ icon: CircleCheck, tone: "green", title: translate("任務完成：{name}", { name: String(e.name) }),
            body: translate("到大廳領取 {n} 金幣", { n: Number(e.coins) }) });
          break;
        case "ACHIEVEMENT":
          push({ icon: Trophy, tone: "gold", title: translate("成就解鎖：{name}", { name: String(e.name) }),
            body: translate("+{n} 金幣", { n: Number(e.coins) }) });
          break;
        case "MATCH_REWARD":
          gained += Number(e.xp);
          break;
        case "STATE": {
          const prof = get().profile;
          if (prof) {
            set({ xpBefore: { level: prof.level, xp: prof.xp, xp_next: prof.xp_next } });
            set({ profile: { ...prof, level: Number(e.level), xp: Number(e.xp),
              xp_next: Number(e.xp_next), coins: Number(e.coins) } });
          }
          break;
        }
      }
    }
    if (gained) set({ lastXp: gained });
    void get().refreshProfile(); // mission progress and achievements
  },
  signIn: (token, user) => {
    setAuthToken(token);
    set({ user, loaded: true });
    void get().refreshProfile();
  },
  signOut: () => {
    setAuthToken(null);
    set({ user: null, profile: null, loaded: false });
    void get().load();
  },
}));
