import { expect, type Page, test } from "@playwright/test";

type Played = { games: string[]; seat: number };

/** Play a whole one-round match as this browser's guest through the API: win when possible,
 * let every call go, otherwise throw the first tile (so there is something to review). */
async function playMatch(page: Page): Promise<Played> {
  const [me] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/api/v1/profile/me") && r.ok()), page.goto("/")]);
  const api = me.url().replace("/profile/me", "");
  const headers = { Authorization: (await me.request().allHeaders()).authorization };
  const post = async (path: string, data: object) => (await page.request.post(api + path, { headers, data })).json();
  const room = await post("/rooms", { type: "PRIVATE", config: { rounds: 1, time_limit: null, bot_delay: 0,
    next_hand_delay: 0, bot_levels: [null, 3, 3, 3] } });
  const seat = await post(`/rooms/${room.room_id}/join`, {});
  const socket = `${api.replace(/^http/, "ws").replace("/api/v1", "")}/ws/game/${room.room_id}?token=${seat.ws_token}`;
  const ended = page.evaluate(([url, mine]) => new Promise<string[]>((resolve, reject) => {
    const games = new Set<string>();  // a resync repeats the notice of the hand just saved
    const ws = new WebSocket(url as string);
    ws.onerror = () => reject(new Error("socket failed"));
    ws.onmessage = (e) => {
      const { type, payload } = JSON.parse(e.data);
      if (type === "JOINED") document.title = "joined";
      if (type === "HAND_SAVED") games.add(payload.game_id);
      if (type === "GAME_END") resolve([...games]);
      if (type !== "ACTION_REQUEST" || payload.player !== mine) return;
      const legal = payload.legal_actions as { action_type: string }[];
      const pick = ["HU", "PASS"].map((k) => legal.find((a) => a.action_type === k)).find(Boolean) ?? legal[0];
      ws.send(JSON.stringify({ type: "ACTION", payload: pick }));
    };
  }), [socket, seat.seat] as const);
  await expect(page).toHaveTitle("joined");
  await post(`/rooms/${room.room_id}/start`, {});
  return { games: await ended, seat: seat.seat };
}

test("a new player's profile leads to a first game", async ({ page }) => {
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "還沒有牌局紀錄" })).toBeVisible();
  await page.getByRole("link", { name: "去打一場" }).click();
  await expect(page.getByRole("button", { name: "開桌" })).toBeVisible();
});

test("the profile lists a finished match and leads to the review of a hand", async ({ page }) => {
  const { games, seat } = await playMatch(page);
  await page.goto("/profile#history");
  await expect(page.getByRole("region", { name: "戰績" })).toContainText(`/ ${games.length} 手`, { timeout: 30_000 });
  const history = page.locator("#history");
  await expect(history).toBeInViewport();
  await expect(history.locator("details")).toHaveCount(1);
  await expect(history.getByRole("link", { name: /^錄影/ })).toHaveCount(games.length);
  await expect(history.getByRole("img", { name: /^第 [1-4] 名$/ })).toBeVisible();

  await history.getByRole("link", { name: /^檢討/ }).first().click();
  await expect(page).toHaveURL(new RegExp(`/replay/${games[0]}#review$`), { timeout: 30_000 });  // first compile
  await expect(page.getByRole("tab", { name: "檢討" })).toHaveAttribute("aria-selected", "true", { timeout: 30_000 });
  await expect(page.getByLabel("視角")).toHaveValue(String(seat));
  await expect(page.locator("[data-accuracy]")).toHaveText(/^\d+%$/);
  await expect(page.getByLabel("顯示所有手牌")).not.toBeChecked();
});

for (const [width, height] of [[1440, 900], [390, 844], [844, 390]]) {
  test(`the review jumps to a questionable move at ${width}x${height}`, async ({ page }) => {
    const { games, seat } = await playMatch(page);
    // the first tile thrown every time: some hand of the match has a questionable move
    let id = "";
    let key = 0;
    for (const g of games) {
      const frames = page.waitForResponse((r) => r.url().includes(`/games/${g}/review?seat=${seat}`));
      await page.goto("about:blank");
      await page.setViewportSize({ width, height });
      await page.goto(`/replay/${g}#review`);
      const review = await (await frames).json();
      const worst = review.decisions.find((d: { step: number }) => d.step === review.key_steps[0]);
      if (worst?.verdict !== "questionable") continue;
      [id, key] = [g, worst.step];
      break;
    }
    expect(id).not.toBe("");
    await expect(page.locator("[data-review-mark]").first()).toBeAttached();
    const first = page.locator("#replay-details li button").first();
    await first.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("slider", { name: "時間軸" })).toHaveValue(String(key));
    const card = page.locator("[data-review-card]");
    await expect(card).toBeInViewport();
    await expect(card).toContainText("可檢討");
    await expect(card).toContainText("實際");
    await expect(page.locator("[data-seat-panel]")).toHaveCount(4);
    // picking the move that is already shown brings its card back too
    await first.focus();
    await page.keyboard.press("Enter");
    await expect(card).toBeInViewport();

    await page.getByRole("tab", { name: "過程" }).click();
    await expect(card).toBeHidden();
    await expect(page).toHaveURL(new RegExp(`/replay/${id}$`));
  });
}

test("profile and review read in English", async ({ page }) => {
  const { games } = await playMatch(page);
  await page.evaluate(() => localStorage.setItem("maijong.locale", "en"));
  for (const path of ["/profile", ...games.slice(0, 3).map((g) => `/replay/${g}#review`)]) {
    await page.goto("about:blank");
    await page.goto(path);
    await expect(page.locator(path === "/profile" ? "#history" : "[data-accuracy]")).toBeVisible();
    const list = page.locator("#replay-details details summary");
    if (await list.count()) {
      await list.click();
      for (const b of (await page.locator("#replay-details li button").all()).slice(0, 12)) {
        await b.click();
        await expect(page.locator("[data-review-card]")).toBeVisible();
        expect((await page.locator("#replay-details").innerText()).match(/[\u4e00-\u9fff]{2,}/g) ?? []).toEqual([]);
      }
    }
    const chinese = (await page.locator("body").innerText()).match(/[\u4e00-\u9fff]{2,}/g) ?? [];
    expect(chinese.filter((w) => w !== "中文"), path).toEqual([]);
  }
});
