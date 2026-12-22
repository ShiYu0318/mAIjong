/** Wire types mirroring backend/ws/view.py and backend/ws/hub.py. */
import type { TaiRules } from "@/lib/taiRules";

export type ActionType =
  | "DISCARD" | "KONG" | "PON" | "CHI_LOW" | "CHI_MID" | "CHI_HIGH" | "HU" | "PASS" | "TING";

export interface Action {
  action_type: ActionType;
  tile: number | null;
}

export interface MeldView {
  type: "CHI" | "PON" | "MING_KONG" | "ADD_KONG" | "AN_KONG";
  tiles: (number | null)[];
  called: number | null;
  from_player: number | null;
}

export interface PlayerView {
  seat: number;
  seat_wind: number;
  hand: number[] | null;
  hand_count: number;
  melds: MeldView[];
  flowers: number[];
  discards: number[];
  /** per discard: true when it was the tile just drawn (shown greyed out) */
  tsumogiri?: boolean[];
  score: number;
  declared_ting: boolean;
  /** own seat only: [wait tile, copies not yet seen] while the hand is ready */
  waits?: [number, number][];
}

export interface TaiItem {
  id: string;
  name: string;
  tai: number;
}

export interface HandResult {
  kind: "HU" | "DRAW";
  winner?: number;
  loser?: number | null;
  self_draw?: boolean;
  win_tile?: number | null;
  hand?: number[];
  flower_win?: string | null;
  tai_breakdown?: TaiItem[];
  dealer_tai?: number;
  tai_by_payer?: Record<string, number>;
  payments: number[];
  reason?: string;
}

export interface GameView {
  game_id: string;
  phase: "DISCARD" | "RESPONSE" | "ROB_KONG" | "ENDED";
  turn: number;
  dealer: number;
  dealer_streak: number;
  round_wind: number;
  drawable: number;
  last_discard: [number, number] | null;
  last_draw: number | null;
  acting: number[];
  players: PlayerView[];
  you: number | null;
  result: HandResult | null;
  /** which hand of the match this is, from 1 (live tables only, not replays) */
  hand_no?: number;
}

export interface SeatInfo {
  seat: number;
  name: string;
  is_bot: boolean;
  bot_level: number | null;
  connected: boolean;
  taken_over: boolean;
  user_id: string | null;
}

export interface RoomInfo {
  room_id: string;
  code: string;
  type: string;
  status: "WAITING" | "IN_GAME" | "ROUND_END" | "GAME_END";
  host_id: string | null;
  seats: (SeatInfo | null)[];
  /** the practice question, for scenario rooms */
  scenario?: ScenarioInfo | null;
  /** seconds until bots fill a waiting quick match; null otherwise */
  fill_in?: number | null;
  /** people watching without a seat */
  spectators?: number;
  config: {
    time_limit: number | null;
    rounds: number;
    base_points: number;
    tai_points: number;
    tai_cap: number | null;
    /** regional tai table; missing on servers from before it existed */
    tai_rules?: TaiRules;
    bot_levels: (number | null)[];
    /** guided game: the coach comments on every discard */
    tutor?: boolean;
  };
  match: {
    dealer: number;
    dealer_streak: number;
    round_wind: number;
    hands_played: number;
    scores: number[];
    finished: boolean;
    history?: HandRecord[];
  } | null;
}

/** A finished hand of the match, for the score sheet. */
export interface HandRecord {
  dealer: number;
  streak: number;
  round_wind: number;
  /** null: nobody won */
  winner: number | null;
  loser: number | null;
  self_draw: boolean;
  flower_win: boolean;
  tai: number;
  items: { id: string; tai: number }[];
  payments: number[];
}

export interface ServerMessage {
  type: string;
  payload: Record<string, unknown>;
}

export interface WinPayload extends HandResult {
  winner: number;
  melds: MeldView[];
  flowers: number[];
}

export interface ScenarioInfo {
  id: string;
  title: string;
  description: string;
  category: string;
}

export interface ScenarioCandidate {
  tile: number;
  shanten_after: number;
  uke_count: number;
  uke_ire: number[];
  waits?: number[];
  best_tai?: number | null;
  danger?: number;
}

/** SCENARIO_RESULT: how the player's key move in a practice scenario rates. */
export interface ScenarioResult {
  kind: "discard" | "call";
  verdict: "best" | "good" | "worse";
  explanation: string;
  // discard drills: candidate rows; call drills: actions as {action_type, tile}
  best: ScenarioCandidate | { action_type: string; tile: number | null };
  chosen: ScenarioCandidate & { action_type?: string };
  candidates?: ScenarioCandidate[];
}
