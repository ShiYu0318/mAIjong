import { type Browser, expect, type Page, test } from "@playwright/test";

const API = `${process.env.E2E_API ?? "http://localhost:8010"}/api/v1`;

/** People and AIs at a table that plays without pauses; good AIs win hands, so the match ends. */
async function table(page: Page, browser: Browser, humans: 1 | 2 = 2) {
  const res = await page.request.post(`${API}/rooms`, { data: { type: "PRIVATE", config: {
    time_limit: null, rounds: 1, bot_delay: 0, next_hand_delay: 0,
    bot_levels: [null, humans === 2 ? null : 3, 3, 3] } } });
  const { room_id } = (await res.json()) as { room_id: string };
  const pages = [page];
  if (humans === 2) pages.push(await (await browser.newContext()).newPage());
  for (const p of pages) {
    await p.goto(`/room/${room_id}`);
    await p.getByRole("button", { name: "入座" }).click();
    await expect(p.getByRole("heading", { name: "等待開局" })).toBeVisible();
  }
  const room = (await (await page.request.get(`${API}/rooms/${room_id}`)).json()) as { seats: { name: string }[] };
  return { id: room_id, pages, names: room.seats.map((s) => s.name) };
}

/** Plays this page's seat to the end of the match over a second connection. */
const autoplay = (page: Page, api: string) => page.evaluate((base) => new Promise<void>((done) => {
  const id = location.pathname.split("/").pop();
  const { token } = JSON.parse(localStorage.getItem(`maijong.ticket.${id}`)!) as { token: string };
  const ws = new WebSocket(`${base.replace(/^http/, "ws").replace("/api/v1", "")}/ws/game/${id}?token=${token}`);
  let timer: ReturnType<typeof setTimeout>;
  let hand: number[] = [];
  // keep what has company: a hand that never gets ready would draw and replay the dealer forever
  const worth = (x: number) => hand.reduce((n, y) => n + (x === y ? 3
    : x < 27 && y < 27 && Math.floor(x / 9) === Math.floor(y / 9) ? Math.max(0, 3 - Math.abs(x - y)) : 0), 0);
  ws.onmessage = (e) => {
    const { type, payload } = JSON.parse(e.data);
    if (type === "GAME_END") { ws.close(); done(); }
    if (type === "STATE_UPDATE" && payload.you !== null) hand = payload.players[payload.you].hand;
    if (type !== "ACTION_REQUEST") return;
    const legal = payload.legal_actions as { action_type: string; tile: number }[];
    const act = ["HU", "PASS", "TING"].map((k) => legal.find((a) => a.action_type === k)).find(Boolean)
      ?? legal.filter((a) => a.action_type === "DISCARD").sort((a, b) => worth(a.tile) - worth(b.tile))[0];
    // only the newest request, and below the server's limit of 20 messages a second
    clearTimeout(timer);
    timer = setTimeout(() => ws.send(JSON.stringify({ type: "ACTION", payload: act })), 55);
  };
}), api);

async function playOut(pages: Page[]) {
  await pages[0].getByRole("button", { name: "開始", exact: true }).click();
  await Promise.all(pages.map((p) => autoplay(p, API)));
  for (const p of pages) await expect(p.getByRole("heading", { name: "最終名次" })).toBeVisible();
}

test("two friends play again: same table, own seats, and it starts by itself", async ({ page, browser }) => {
  test.setTimeout(240_000);
  const { id, names, pages: [a, b] } = await table(page, browser);
  await playOut([a, b]);

  await a.getByRole("button", { name: "再來一場" }).click();
  await a.waitForURL((u) => u.pathname.startsWith("/room/") && !u.pathname.endsWith(id));
  await expect(a.getByRole("heading", { name: "等待開局" })).toBeVisible();
  await expect(b.getByText(`${names[0]} 想再來一場`)).toBeVisible();

  await b.getByRole("button", { name: "再來一場" }).click();
  await expect(b).toHaveURL(a.url());
  for (const [i, p] of [a, b].entries()) {
    await expect(p.locator('[data-seat-panel="0"]')).toHaveAttribute("aria-label", names[i]);
    await expect(p.getByRole("dialog", { name: "本手結果" })).toHaveCount(0);  // nothing of the old table
  }
  // the new connection sends: the end of the old one must not cut it off
  await b.waitForTimeout(500);
  await b.getByRole("tab", { name: "聊天" }).click();
  await b.getByRole("textbox", { name: "聊天訊息" }).fill("再打一場");
  await b.getByRole("button", { name: "送出" }).click();
  await a.getByRole("tab", { name: /聊天/ }).click();
  await expect(a.locator("aside").getByText("再打一場")).toBeVisible();
});

test("a table that was cleared away says so instead of failing silently", async ({ page, browser }) => {
  test.setTimeout(120_000);
  const { pages } = await table(page, browser, 1);
  await playOut(pages);
  await page.route("**/rematch", (r) => r.fulfill({ status: 404, json: { detail: "room not found" },
    headers: { "access-control-allow-origin": "*" } }));
  await page.getByRole("button", { name: "再來一場" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "這一桌已經收掉了，請回大廳重新開桌。" })).toBeVisible();
  await page.unroute("**/rematch");
  await page.getByRole("button", { name: "再來一場" }).click();  // alone with AIs it starts right away
  await expect(page.locator("[data-seat-panel]")).toHaveCount(4);
});
