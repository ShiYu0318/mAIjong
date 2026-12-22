import { useGame } from "@/store/gameStore";
import type { ServerMessage } from "./protocol";
import { wsUrl } from "./api";

/** WebSocket with automatic reconnection and keep-alive pings. */
export class GameSocket {
  private ws: WebSocket | null = null;
  private closed = false;
  private retries = 0;
  private ping: ReturnType<typeof setInterval> | null = null;
  private retry: ReturnType<typeof setTimeout> | null = null;

  constructor(private roomId: string, private token: string | null,
    private onRefused?: () => void) {}

  connect() {
    const store = useGame.getState();
    store.setStatus(this.retries ? "reconnecting" : "connecting");
    // batch=1: the server packs each burst of messages into one BATCH frame (SPEC P11-7)
    const q = this.token ? `?token=${encodeURIComponent(this.token)}&batch=1` : "?batch=1";
    const ws = new WebSocket(`${wsUrl()}/ws/game/${this.roomId}${q}`);
    this.ws = ws;
    ws.onopen = () => {
      if (this.closed) return;
      this.retries = 0;
      useGame.getState().setStatus("open");
      useGame.getState().setSender((m) => this.send(m));
      this.ping = setInterval(() => this.send({ type: "PING" }), 30_000);
    };
    ws.onmessage = (e) => {
      if (this.closed) return;
      let frame: ServerMessage;
      try {
        frame = JSON.parse(e.data) as ServerMessage;
      } catch {
        return; // ignore malformed frame
      }
      const handle = useGame.getState().handle;
      for (const msg of unpackFrame(frame)) handle(msg);
    };
    ws.onclose = (e) => {
      if (this.ping) clearInterval(this.ping);
      // we closed it: the store may already belong to the next table (a rematch)
      if (this.closed) return;
      useGame.getState().setSender(null);
      if (e.code >= 4400) {
        // the server refused this ticket (4401, 4403) or no longer has the table (4404)
        if ([4401, 4403, 4404].includes(e.code)) this.onRefused?.();
        useGame.getState().setStatus("closed");
        return;
      }
      this.retries += 1;
      useGame.getState().setStatus("reconnecting");
      this.retry = setTimeout(() => this.connect(), Math.min(10_000, 500 * 2 ** this.retries));
    };
  }

  send(msg: object) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(msg));
  }

  close() {
    this.closed = true;
    if (this.ping) clearInterval(this.ping);
    if (this.retry) clearTimeout(this.retry);
    this.ws?.close();
  }
}

/** A BATCH frame carries several server messages in order; anything else is one message. */
export function unpackFrame(frame: ServerMessage): ServerMessage[] {
  if (frame.type === "BATCH") {
    const messages = (frame.payload as { messages?: ServerMessage[] } | undefined)?.messages;
    return Array.isArray(messages) ? messages : [];
  }
  return [frame];
}
