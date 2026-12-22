import { expect, type Page, test } from "@playwright/test";

test("create a table with AI seats and play several turns", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "麥醬" })).toBeVisible();
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await expect(page.getByRole("heading", { name: "等待開局" })).toBeVisible();
  await page.getByRole("button", { name: "開始" }).click();

  const canvas = page.locator("canvas");
  await expect(canvas).toBeVisible({ timeout: 30_000 });
  const log = page.locator("aside p");

  // act whenever asked: pass on calls, otherwise discard the right-most tile
  for (let i = 0; i < 25 && (await log.count()) < 8; i++) {
    const pass = page.getByRole("button", { name: "過", exact: true });
    if (await pass.isVisible().catch(() => false)) {
      await pass.click();
    } else if (await page.getByRole("button", { name: "提示", exact: true }).isVisible().catch(() => false)) {
      const box = (await canvas.boundingBox())!;
      const x = box.x + box.width / 2;
      const y = box.y + box.height - 45;
      await page.mouse.click(x, y);
      await page.mouse.click(x, y);
    }
    await page.waitForTimeout(800);
  }
  expect(await log.count()).toBeGreaterThanOrEqual(8);
});

test("player panels sit at the middle of the four table edges without covering the felt", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await page.getByRole("button", { name: "開始", exact: true }).click();
  await expect(page.locator("[data-seat-panel]")).toHaveCount(4);
  const positions = await page.evaluate(() => {
    const felt = document.querySelector<HTMLElement>("[data-table-felt]")!.getBoundingClientRect();
    return [...document.querySelectorAll<HTMLElement>("[data-seat-panel]")].map((panel) => {
      const box = panel.getBoundingClientRect();
      return {
        seat: Number(panel.dataset.seatPanel),
        outside: panel.dataset.seatPanel === "0" ? box.top >= felt.bottom
          : panel.dataset.seatPanel === "1" ? box.left >= felt.right
          : panel.dataset.seatPanel === "2" ? box.bottom <= felt.top
          : box.right <= felt.left,
        centered: panel.dataset.seatPanel === "0" || panel.dataset.seatPanel === "2"
          ? Math.abs((box.left + box.right) / 2 - (felt.left + felt.right) / 2) < 4
          : Math.abs((box.top + box.bottom) / 2 - (felt.top + felt.bottom) / 2) < 4,
      };
    });
  });
  await expect(page.locator("canvas")).toBeVisible();
  expect(positions).toEqual([0, 1, 2, 3].map((seat) => ({ seat, outside: true, centered: true })));
});

test("play with the keyboard only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await page.getByRole("button", { name: "開始" }).click();
  await expect(page.locator("canvas")).toBeVisible({ timeout: 30_000 });
  const handList = page.getByRole("region", { name: "你的手牌" });
  const log = page.locator("aside p");

  let discarded = false;
  for (let i = 0; i < 40 && !discarded; i++) {
    if (await page.getByRole("button", { name: "過", exact: true }).isVisible().catch(() => false)) {
      await page.keyboard.press("x");
    } else if (await page.getByRole("button", { name: "提示", exact: true }).isVisible().catch(() => false)) {
      // our discard turn (the help text is hidden when a kong or win is also possible)
      const before = await log.count();
      await page.keyboard.press("ArrowLeft");
      await expect(handList.locator("button[aria-pressed=true]")).toHaveCount(1);
      await page.keyboard.press("Enter");
      await expect.poll(() => log.count()).toBeGreaterThan(before);
      discarded = true;
    }
    await page.waitForTimeout(500);
  }
  expect(discarded).toBe(true);
  await expect(page.locator("[aria-live=polite]").first()).not.toBeEmpty();
});

test("switch the interface to English and keep the choice", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "切換語言" }).click();
  await expect(page.getByRole("heading", { name: "Quick match" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Open a table" })).toBeVisible();
  await page.getByRole("button", { name: "Open table" }).click();
  await page.waitForURL(/\/room\//);
  await expect(page.getByRole("heading", { name: "Waiting to start" })).toBeVisible();
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByRole("tab", { name: "Log" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Switch language" }).click();
  await expect(page.getByRole("tab", { name: "牌局紀錄" })).toBeVisible();
});

test("a double tap on the daily bonus claims it once", async ({ page }) => {
  const codes: number[] = [];
  page.on("response", (r) => { if (r.url().includes("/profile/bonus")) codes.push(r.status()); });
  await page.goto("/");
  await page.getByRole("button", { name: /領取 \d+/ }).dblclick();
  await expect(page.getByRole("button", { name: "已領取" })).toBeVisible();
  expect(codes).toEqual([200]);
});

test("joining a table that already started explains why, in the interface language", async ({ page, browser }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  const code = (await page.locator(".tabular.text-gold").first().innerText()).trim();
  await page.getByRole("button", { name: "開始", exact: true }).click();
  await expect(page.getByRole("tab", { name: "牌局紀錄" })).toBeVisible({ timeout: 30_000 });

  const late = await (await browser.newContext()).newPage();
  await late.goto("/");
  await late.getByLabel("六碼房間碼").fill(code);
  await late.getByRole("button", { name: "加入", exact: true }).click();
  await expect(late.getByText("牌局已經開始，無法加入。")).toBeVisible();
});

test("every page reads in English once switched", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("maijong.locale", "en"));
  const pages = ["/", "/agents", "/lab", "/offline", "/practice", "/tutor", "/tutor/analyze", "/tutor/quiz",
    "/tutor/lesson/calls", "/tutor/lesson/nope", "/leaderboard", "/profile", "/shop", "/no-such-page"];
  for (const path of pages) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    // runs of two or more Chinese characters; the language toggle says 中文 and the footer
    // carries the author's own name
    // (the server sends Chinese; the page switches once its script has run)
    await expect.poll(async () => ((await page.locator("body").innerText()).match(/[\u4e00-\u9fff]{2,}/g) ?? [])
      .filter((w) => w !== "中文" && w !== "黃士育"), { message: path }).toEqual([]);
  }
});

const API = "http://localhost:8010/api/v1";

test("missing pages say what is missing and lead back", async ({ page }) => {
  const annotationCalls: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/annotations")) annotationCalls.push(r.url()); });
  const cases: [string, string][] = [
    ["/no-such-page", "找不到這個頁面"],
    ["/agents/does-not-exist", "找不到這個代理程式。"],
    ["/replay/does-not-exist", "找不到這段錄影。"],
    ["/tutor/lesson/does-not-exist", "找不到這堂課。"],
    ["/room/does-not-exist", "找不到這個房間。"],
  ];
  for (const [path, text] of cases) {
    await page.goto(path);
    await expect(page.getByText(text), path).toBeVisible();
  }
  await page.goto("/no-such-page");
  await page.getByRole("link", { name: "回大廳" }).click();
  await expect(page.getByRole("heading", { name: "快速配對" })).toBeVisible();
  expect(annotationCalls).toEqual([]);  // notes are only fetched for replays that exist
});

test("an invite link seats a friend while waiting and explains once the game started", async ({ page, browser }) => {
  await page.goto("/");
  await page.getByLabel("座位 2").selectOption("open");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  const invite = page.url();
  const code = (await page.locator(".tabular.text-gold").first().innerText()).trim();

  const friend = await (await browser.newContext()).newPage();
  await friend.goto(invite);
  await expect(friend.getByText(code)).toBeVisible();
  await friend.getByRole("button", { name: "入座" }).click();
  await expect(friend.getByRole("heading", { name: "等待開局" })).toBeVisible();

  await page.getByRole("button", { name: "開始", exact: true }).click();
  await expect(page.getByRole("tab", { name: "牌局紀錄" })).toBeVisible({ timeout: 30_000 });
  const late = await (await browser.newContext()).newPage();
  await late.goto(invite);
  await expect(late.getByRole("heading", { name: "牌局已經開始了。" })).toBeVisible();
});

test("an invite to a table with no open seat says it is full", async ({ page, browser }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "開桌" }).click();  // every other seat is an AI by default
  await page.waitForURL(/\/room\//);
  const friend = await (await browser.newContext()).newPage();
  await friend.goto(page.url());
  await expect(friend.getByRole("heading", { name: "這桌已經坐滿了。" })).toBeVisible();
});

test("no sound starts before the first tap", async ({ page }) => {
  const warnings: string[] = [];
  page.on("console", (m) => { if (/AudioContext/.test(m.text())) warnings.push(m.text()); });
  await page.goto("/dev/result");  // the result show plays sounds on its own
  await page.waitForTimeout(3000);
  expect(warnings).toEqual([]);
});

test("lesson progress follows the account to another device", async ({ page, request }) => {
  const id = Date.now() % 1_000_000;
  const reg = await (await request.post(`${API}/auth/register`, {
    data: { username: `prog${id}`, email: `prog${id}@example.com`, password: "secret123" },
  })).json();
  await request.put(`${API}/tutor/progress/tiles`, {
    headers: { Authorization: `Bearer ${reg.token}` }, data: { status: "COMPLETED", quiz_score: 1 },
  });
  // a fresh browser that only knows the account, not the local lesson record
  await page.addInitScript((token) => localStorage.setItem("maijong.token", token), reg.token);
  await page.goto("/tutor");
  await expect(page.getByText("1 / 8")).toBeVisible();
});

test("decision quiz tiles are named for screen readers", async ({ page }) => {
  await page.goto("/tutor/quiz");
  const first = page.getByRole("button", { name: /^打出 / }).first();
  await expect(first).toBeVisible({ timeout: 15_000 });
  expect(await first.getAttribute("aria-label")).not.toMatch(/^打出 \d+$/);
});

test("the header keeps the hand number while its result shows", async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto("/");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await page.getByRole("button", { name: "開始", exact: true }).click();
  const header = page.locator("header").first();
  await expect(header).toContainText("第 1 手", { timeout: 30_000 });
  // the round is named once, in the header, not over the discards
  await expect(page.getByText(/東風圈・第 1 手/)).toHaveCount(1);
  const result = page.getByRole("dialog", { name: "本手結果" });
  while (!(await result.isVisible())) {
    const pass = page.getByRole("button", { name: "過", exact: true });
    if (await pass.isVisible()) await pass.click().catch(() => {});
    else if (await page.getByRole("button", { name: "提示", exact: true }).isVisible()) {
      await page.keyboard.press("ArrowRight");
      await page.keyboard.press("Enter");
    }
    await page.waitForTimeout(150);
  }
  await page.waitForTimeout(800);  // the room update with the new count arrives after the result
  await expect(header).toContainText("第 1 手");
});

test.describe("phone screen", () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

  test("lobby and table fit without sideways scrolling", async ({ page }) => {
    const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "快速配對" })).toBeVisible();
    await page.waitForTimeout(1500);
    expect(await overflow()).toBeLessThanOrEqual(1);
    await page.getByRole("button", { name: "開桌" }).click();
    await page.waitForURL(/\/room\//);
    await page.getByRole("button", { name: "開始" }).click();
    await expect(page.locator("canvas")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("region", { name: "你的手牌" })).toBeAttached();
    expect(await overflow()).toBeLessThanOrEqual(1);
  });

  test("portrait play asks for landscape and landscape keeps the table accessible", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "開桌" }).click();
    await page.waitForURL(/\/room\//);
    await page.getByRole("button", { name: "開始", exact: true }).click();
    await expect(page.getByRole("dialog", { name: "請橫向遊玩" })).toBeVisible();
    await page.setViewportSize({ width: 844, height: 390 });
    await expect(page.getByRole("dialog", { name: "請橫向遊玩" })).toBeHidden();
    await expect(page.locator("canvas")).toBeVisible();
    await expect(page.locator("[data-seat-panel]")).toHaveCount(4);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });

  test("the leaderboard podium fits in English", async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem("maijong.locale", "en"));
    await page.goto("/leaderboard");
    const podium = page.getByRole("region", { name: "Top three" }).or(page.locator("section[aria-label='Top three']"));
    await expect(podium.first()).toBeVisible();
    const box = await podium.first().evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
    expect(box.scroll).toBeLessThanOrEqual(box.client + 1);
  });

  test("account, sound and language fold into the phone menu", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("button", { name: "切換語言" })).toBeHidden();
    await page.getByRole("button", { name: "選單" }).click();
    await expect(page.getByRole("button", { name: "切換語言" })).toBeVisible();
    await expect(page.getByRole("button", { name: "綁定帳號" })).toBeVisible();
  });
});

test("level-up moment plays and closes on a tap", async ({ page }) => {
  await page.goto("/dev/ui");
  await page.getByRole("button", { name: "升級演出" }).click();
  const show = page.getByRole("button", { name: "升級！等級 12" });
  await expect(show).toBeVisible();
  await expect(page.getByText("LEVEL UP")).toBeVisible();
  await show.click();
  await expect(show).toBeHidden();
});

test("result show counts down to the next hand and lists readiness on a draw", async ({ page }) => {
  await page.goto("/dev/result");
  await expect(page.getByRole("dialog", { name: "本手結果" })).toBeVisible();
  await expect(page.getByText(/下一手 \d+ 秒後開始/)).toBeVisible();
  await expect(page.getByText("總台數")).toBeVisible({ timeout: 10_000 });
  await page.goto("/dev/result?draw");
  await expect(page.getByText("海底流局")).toBeVisible();
  await expect(page.getByText("聽牌 · 已宣告")).toBeVisible();
  await expect(page.getByText("未聽").first()).toBeVisible();
});

const TOKEN = "maijong.token";

test("a guest keeps the account through an outage and catches up afterwards", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Lv.1").first()).toBeVisible();
  const token = await page.evaluate((k) => localStorage.getItem(k), TOKEN);
  let guests = 0;
  page.on("request", (r) => { if (r.url().endsWith("/auth/guest") && r.method() === "POST") guests++; });
  for (const status of [0, 503, 429]) {
    const handler = (r: import("@playwright/test").Route) =>
      status ? r.fulfill({ status, json: { detail: "x" }, headers: { "access-control-allow-origin": "*" } }) : r.abort();
    await page.route("**/api/v1/**", handler);
    await page.reload();
    await page.waitForTimeout(1500);
    expect(await page.evaluate((k) => localStorage.getItem(k), TOKEN), String(status)).toBe(token);
    await page.unroute("**/api/v1/**", handler);
    await expect(page.getByText("Lv.1").first()).toBeVisible({ timeout: 15_000 });  // retried on its own
  }
  expect(await page.evaluate((k) => localStorage.getItem(k), TOKEN)).toBe(token);
  expect(guests).toBe(0);
});

test("a token the server refuses starts a new guest and says so", async ({ page }) => {
  await page.addInitScript((k) => {
    if (!sessionStorage.getItem("seeded")) localStorage.setItem(k, "expired.token.value");
    sessionStorage.setItem("seeded", "1");
  }, TOKEN);
  await page.goto("/");
  await expect(page.getByText("登入已過期")).toBeVisible();
  await expect(page.getByText("Lv.1").first()).toBeVisible();
  expect(await page.evaluate((k) => localStorage.getItem(k), TOKEN)).not.toBe("expired.token.value");
});

test("a token older than a day is renewed", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Lv.1").first()).toBeVisible();
  const stored = () => page.evaluate((k) => localStorage.getItem(k), TOKEN);
  const old = await stored();
  await page.waitForTimeout(1100);  // tokens issued within the same second are identical
  await page.clock.setFixedTime(Date.now() + 25 * 3600 * 1000);
  await page.reload();
  await expect.poll(stored).not.toBe(old);
  const name = (token: string | null) => JSON.parse(atob(token!.split(".")[1])).sub;
  expect(name(await stored())).toBe(name(old));  // still the same account
});

const QUIZ = {
  seat: 1, hand: [1, 2, 3, 9, 10, 13, 13, 19, 20, 27, 31], last_draw: 13,
  melds: [{ type: "AN_KONG", tiles: [5, 5, 5, 5] }, { type: "PON", tiles: [33, 33, 33] }],
  opponent_melds: [
    [{ type: "CHI", tiles: [14, 15, 16] }, { type: "AN_KONG", tiles: [null, null, null, null] }],
    [{ type: "AN_KONG", tiles: [5, 5, 5, 5] }, { type: "PON", tiles: [33, 33, 33] }],
    [], [{ type: "MING_KONG", tiles: [30, 30, 30, 30] }],
  ],
  flowers: [35, 39], discards: [[27, 28, 8, 26, 0, 18, 9, 17, 22, 21, 11], [29, 30, 8, 0], [31, 32, 26, 25, 12], [18, 0, 28]],
  declared: [true, false, false, false], seat_wind: 1, round_wind: 0, drawable: 41,
};

for (const width of [390, 1280]) {
  test(`the quiz shows all melds, flowers and the fresh draw apart at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.route("**/tutor/quiz?*", (r) => r.fulfill({
      json: { quiz_token: "t", position: QUIZ }, headers: { "access-control-allow-origin": "*" } }));
    await page.goto("/tutor/quiz");
    await expect(page.getByRole("group", { name: "副露：6條、7條、8條" })).toBeVisible();
    await expect(page.getByRole("group", { name: "副露：暗槓" })).toBeVisible();
    await expect(page.getByRole("group", { name: /^副露：/ })).toHaveCount(5);
    await expect(page.getByAltText("夏", { exact: true })).toBeVisible();
    const drawn = page.getByRole("button", { name: "打出剛摸到的 5條" });
    await expect(page.getByRole("button", { name: /^打出/ }).last()).toHaveAccessibleName("打出剛摸到的 5條");
    await expect(drawn).toHaveCSS("margin-left", "16px");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
}

/** Seat this browser at a table made over the API (for settings the lobby does not offer). */
async function sitAt(page: Page, config: object) {
  await page.goto("/");
  const { room_id } = await (await page.request.post(`${API}/rooms`, { data: { type: "PRIVATE", config } })).json();
  const j = await (await page.request.post(`${API}/rooms/${room_id}/join`, { data: {} })).json();
  await page.evaluate(([id, ticket]) => localStorage.setItem(`maijong.ticket.${id}`, ticket),
    [room_id, JSON.stringify({ seat: j.seat, token: j.ws_token })]);
  await page.goto(`/room/${room_id}`);
  await page.getByRole("button", { name: "開始", exact: true }).click();
}

/** Pass and discard until the hand is over; returns the result dialog. */
async function playToResult(page: Page) {
  const result = page.getByRole("dialog", { name: "本手結果" });
  while (!(await result.isVisible())) {
    const pass = page.getByRole("button", { name: "過", exact: true });
    if (await pass.isVisible()) await pass.click().catch(() => {});
    else if (await page.getByRole("button", { name: "提示", exact: true }).isVisible()) {
      await page.keyboard.press("ArrowRight");
      await page.keyboard.press("Enter");
    }
    await page.waitForTimeout(100);
  }
  return result;
}

test("reloading while a result is up brings it back with the same hand number", async ({ page }) => {
  test.setTimeout(240_000);
  await sitAt(page, { bot_levels: [null, 3, 3, 3], bot_delay: 0, time_limit: null, next_hand_delay: 30 });
  const result = await playToResult(page);
  await expect(page.getByText(/下一手 \d+ 秒後開始/)).toBeVisible();
  await page.reload();
  await expect(result).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/下一手 \d+ 秒後開始/)).toBeVisible();
  await expect(page.locator("header").first()).toContainText("第 1 手");
  await page.getByRole("button", { name: "看牌桌" }).click();
  await expect(result).toBeHidden();
});

test("a result does not cover the next hand when its start was missed", async ({ page }) => {
  test.setTimeout(240_000);
  let offline = false;
  let drop = () => {};
  await page.routeWebSocket(/\/ws\/game\//, (ws) => {
    if (offline) return void ws.close();
    const server = ws.connectToServer();
    ws.onMessage((m) => server.send(m));
    server.onMessage((m) => { if (!offline) ws.send(m); });
    drop = () => void ws.close({ code: 1001 });
  });
  await sitAt(page, { bot_levels: [null, 3, 3, 3], bot_delay: 0, time_limit: null, next_hand_delay: 3 });
  const result = await playToResult(page);
  offline = true;
  drop();
  await page.waitForTimeout(5000);  // the next hand starts meanwhile
  offline = false;
  await expect(result).toBeHidden({ timeout: 20_000 });
  await expect(page.locator("header").first()).toContainText("第 2 手");
});

test("a device clock that is off does not change the seconds left", async ({ page }) => {
  await page.addInitScript(() => {
    const real = Date.now.bind(Date);
    Date.now = () => real() + 20_000;  // 20 seconds fast
  });
  await sitAt(page, { bot_levels: [null, 3, 3, 3], bot_delay: 0, time_limit: 30 });
  await expect(page.getByRole("button", { name: "延長 15 秒" })).toBeVisible({ timeout: 30_000 });
  const clock = page.getByLabel(/剩餘 \d+ 秒/);
  expect(Number((await clock.getAttribute("aria-label"))!.match(/\d+/)![0])).toBeGreaterThan(20);
});

test("only the host starts, and a guest can leave the seat and hand it on", async ({ page, browser }) => {
  await page.goto("/");
  await page.getByLabel("座位 2").selectOption("open");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await expect(page.getByText("房主", { exact: true })).toHaveCount(1);

  const friend = await (await browser.newContext()).newPage();
  await friend.goto("/");  // gets an account of its own
  await expect(friend.getByText("Lv.1").first()).toBeVisible();
  await friend.goto(page.url());
  await friend.getByRole("button", { name: "入座" }).click();
  await expect(friend.getByText("等待房主開始…")).toBeVisible();
  await expect(friend.getByRole("button", { name: "開始", exact: true })).toHaveCount(0);

  // the guest leaves: their place is free again and the lobby opens
  await friend.getByRole("button", { name: "離開座位" }).click();
  await friend.waitForURL((u) => u.pathname === "/");
  await expect(page.getByText("空位", { exact: true })).toHaveCount(1);

  // back again, and now the host leaves: the friend becomes the host
  await friend.goto(page.url());
  await friend.getByRole("button", { name: "入座" }).click();
  await expect(friend.getByText("等待房主開始…")).toBeVisible();
  await page.getByRole("button", { name: "離開座位" }).click();
  await page.waitForURL((u) => u.pathname === "/");
  await expect(friend.getByRole("button", { name: "開始", exact: true })).toBeVisible();
});

test("the invite link can be copied without the clipboard API", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(Navigator.prototype, "clipboard", { get: () => undefined });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await page.getByRole("button", { name: "複製邀請連結" }).click();
  await expect(page.getByRole("button", { name: "已複製連結" })).toBeVisible();
  await expect(page.getByRole("button", { name: "複製邀請連結" })).toBeVisible();  // ready again

  await page.evaluate(() => { document.execCommand = () => false; });
  await page.getByRole("button", { name: "複製邀請連結" }).click();
  await expect(page.getByLabel("邀請連結", { exact: true })).toHaveValue(page.url());
});

/** Opens a table against three AIs and starts it. The returned function adds messages of its
 * own to what the server sends, for moments that are too rare to wait for. */
async function openTable(page: Page, onMessage?: (m: { type: string; payload: object }) => void): Promise<(type: string, payload: object) => void> {
  let send: (m: string) => void = () => {};
  await page.routeWebSocket(/\/ws\//, (ws) => {
    ws.connectToServer().onMessage((m) => {
      const frame = JSON.parse(String(m));
      for (const one of frame.type === "BATCH" ? frame.payload.messages : [frame]) onMessage?.(one);
      ws.send(m);
    });
    send = (m) => ws.send(m);
  });
  await page.goto("/");
  await page.getByLabel("每次行動時限").selectOption("none");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await page.getByRole("button", { name: "開始", exact: true }).click();
  return (type, payload) => send(JSON.stringify({ type, payload }));
}

/** Passes on calls until it is our turn to discard. */
async function myTurn(page: Page) {
  const hint = page.getByRole("button", { name: "提示", exact: true });
  const pass = page.getByRole("button", { name: "過", exact: true });
  await expect(async () => {
    if (await pass.isVisible()) await pass.click({ timeout: 500 }).catch(() => {});
    expect(await hint.isVisible()).toBe(true);
  }).toPass({ timeout: 60_000, intervals: [150] });
  return hint;
}

test("Enter presses the focused button, not the table behind it", async ({ page }) => {
  await openTable(page);
  const hint = await myTurn(page);
  const log = page.locator("aside p");
  const selected = page.locator("[data-hand-list] button[aria-pressed=true]");
  const mine = log.filter({ hasText: /訪客\d+.* 打出/ });
  const before = await mine.count();
  await hint.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "打牌提示" })).toBeVisible();
  await expect(selected).toHaveCount(0);  // nothing was picked up on the table

  // the tile list works on its own: Enter picks the focused tile, arrows move along, Enter discards
  await page.locator("[data-hand-list] button:enabled").first().focus();
  await page.keyboard.press("Enter");
  await expect(selected).toHaveCount(1);
  await page.keyboard.press("ArrowRight");
  await expect(selected).toBeFocused();
  expect(await mine.count()).toBe(before);
  await page.keyboard.press("Enter");
  await expect(mine).toHaveCount(before + 1);
});

test("keys go on playing the table after a mouse click on a button", async ({ page }) => {
  await openTable(page);
  const hint = await myTurn(page);
  const mine = page.locator("aside p").filter({ hasText: /訪客\d+.* 打出/ });
  const before = await mine.count();
  await hint.click();
  await expect(page.getByRole("region", { name: "打牌提示" })).toBeVisible();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(mine).toHaveCount(before + 1);
});

for (const [width, height] of [[1440, 900], [1280, 720], [1024, 768], [844, 390], [667, 375]]) {
  test(`nothing covers the player panels at ${width}x${height}, and the match end fits`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const inject = await openTable(page);
    await myTurn(page);
    const overlaps = () => page.evaluate(() => {
      const box = (el: Element) => el.getBoundingClientRect();
      const hit = (a: DOMRect, b: DOMRect) =>
        a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
      const table = box(document.querySelector("[data-table-felt]")!.parentElement!);
      const panels = [...document.querySelectorAll("[data-seat-panel]")];
      const over = [...document.querySelectorAll(".table-actions button, [data-play-help], [data-tile-info] > *")];
      const seconds = document.querySelector("[data-seconds]");
      const left = document.querySelector("[data-tiles-left]");
      return {
        cut: panels.filter((p) => box(p).top < table.top || box(p).left < table.left || box(p).right > table.right).length,
        covered: panels.flatMap((p) => over.filter((o) => hit(box(p), box(o))).map((o) => o.textContent)),
        digits: seconds && left ? hit(box(seconds), box(left)) : null,
      };
    });
    await expect(page.locator("[data-play-help]").or(page.getByRole("button", { name: /^(自摸|槓)/ })).first()).toBeVisible();
    expect(await overlaps()).toMatchObject({ cut: 0, covered: [] });

    // every button at once, on the clock, with a ready hand after the discard
    const tiles = [...Array(34).keys()];
    inject("ACTION_REQUEST", {
      player: 0, deadline: Date.now() / 1000 + 25, waits: Object.fromEntries(tiles.map((t) => [t, [[2, 3], [5, 1], [8, 4]]])),
      legal_actions: [...tiles.flatMap((tile) => [{ action_type: "DISCARD", tile }, { action_type: "TING", tile }]),
        { action_type: "KONG", tile: 3 }, { action_type: "HU", tile: null }],
    });
    await expect(page.locator("[data-seconds]")).toBeVisible();
    await page.keyboard.press("ArrowRight");
    await expect(page.locator("[data-tile-info]")).toBeVisible();
    await page.waitForTimeout(500);  // the buttons pop in
    expect(await overlaps()).toEqual({ cut: 0, covered: [], digits: false });

    inject("WIN_DECLARED", {
      kind: "HU", winner: 1, loser: 2, self_draw: false, win_tile: 13, flower_win: null, dealer_tai: 1,
      hand: [9, 10, 11, 12, 13, 14, 15, 16, 17, 9, 10, 11, 13, 13], melds: [{ tiles: [1, 2, 3], type: "CHI" }], flowers: [],
      tai_breakdown: [{ id: "T24", name: "清一色", tai: 8 }, { id: "T05", name: "門清", tai: 1 }],
      tai_by_payer: { 2: 10 }, payments: [0, 600, -600, 0],
    });
    inject("GAME_END", { final_scores: [0, 600, -600, 0], ranks: [2, 1, 4, 2] });
    await expect(page.getByText(/第 4 名/)).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("link", { name: "回大廳" }).last()).toBeInViewport({ ratio: 1 });
    // the hand that decided it can still be read: its last line scrolls into view
    await page.getByText("付 10 台").scrollIntoViewIfNeeded({ timeout: 10_000 });
    await expect(page.getByText("付 10 台")).toBeInViewport();
  });
}

test("the raised tile of the lobby hand is not cut off", async ({ page }) => {
  await page.goto("/");
  const gap = await page.getByLabel("平胡牌型範例").evaluate((row) =>
    row.lastElementChild!.getBoundingClientRect().top - row.getBoundingClientRect().top);
  expect(gap).toBeGreaterThanOrEqual(0);
});

test.describe("below the large breakpoint", () => {
  test.use({ viewport: { width: 844, height: 390 }, isMobile: true, hasTouch: true });

  test("log and chat open as a sheet and count unread messages", async ({ page }) => {
    const inject = await openTable(page);
    const button = page.getByRole("button", { name: /^牌局紀錄與聊天/ });
    await expect(button).toBeVisible();
    await expect(page.locator("canvas")).toBeVisible({ timeout: 30_000 });
    inject("CHAT", { seat: 1, message: "哈囉" });
    inject("CHAT", { seat: 2, message: "快點啦" });
    await expect(page.getByRole("button", { name: "牌局紀錄與聊天，2 則未讀" })).toBeVisible();
    await button.focus();
    await page.keyboard.press("Enter");
    const sheet = page.getByRole("dialog", { name: "牌局紀錄與聊天" });
    await expect(sheet.getByText("快點啦")).toBeVisible();  // unread messages open the chat tab
    expect(await sheet.evaluate((el) => el.contains(document.activeElement))).toBe(true);
    await page.keyboard.press("Escape");
    await expect(sheet).toBeHidden();
    await expect(button).toBeFocused();
    await expect(page.getByRole("button", { name: "牌局紀錄與聊天", exact: true })).toBeVisible();

    await button.tap();
    await expect(sheet.getByRole("tab", { name: "牌局紀錄" })).toHaveAttribute("aria-selected", "true");
    await page.touchscreen.tap(100, 200);
    await expect(sheet).toBeHidden();
  });
});

for (const [width, height] of [[390, 844], [390, 664], [844, 390], [667, 375]]) {
  test(`a replay shows every player and folds its details at ${width}x${height}`, async ({ page }) => {
    // a recording of the opening is enough: borrow the view of a running table
    let view: object | null = null;
    await openTable(page, (m) => { if (m.type === "STATE_UPDATE") view ??= m.payload; });
    await expect.poll(() => view, { timeout: 30_000 }).not.toBeNull();
    const seats = ["訪客", "電腦二號（普通）", "電腦三號（普通）", "電腦四號（普通）"].map((name) => ({ name }));
    await page.route(/\/games\/sample/, (route) => route.fulfill({
      json: route.request().url().includes("annotations") ? [] : {
        game: { seats, round_wind: 0, hand_index: 0, result: { kind: "DRAW" } },
        frames: [0, 1].map((seq) => ({ seq, view, actor: null, action: null,
          decision: seq ? { scores: { 0: 1, 1: 0.5 }, chosen: 0, timeout: false } : null })),
      },
    }));
    await page.setViewportSize({ width, height });
    await page.goto("/replay/sample");
    const panels = page.locator("[data-seat-panel]");
    await expect(panels).toHaveCount(4);
    for (const panel of await panels.all()) await expect(panel).toBeInViewport({ ratio: 1 });
    const play = page.getByRole("button", { name: "播放", exact: true });
    expect((await play.boundingBox())!.height).toBeLessThan(40);

    const toggle = page.getByRole("button", { name: "詳情" });
    await expect(page.getByText("第 0 / 1 步")).toBeHidden();
    await toggle.click();
    await page.getByRole("button", { name: "下一步" }).click();
    await expect(page.getByText("第 1 / 1 步")).toBeInViewport();
    await expect(page.getByRole("heading", { name: "AI 的判斷" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "結果" })).toBeVisible();
    for (const panel of await panels.all()) await expect(panel).toBeInViewport({ ratio: 1 });
    await expect(page.locator("canvas")).toBeVisible({ timeout: 30_000 });  // loaded on its own
    // the canvas follows the table area when the details take part of it
    await expect.poll(() => page.evaluate(() => {
      const c = document.querySelector("canvas")!.getBoundingClientRect();
      const host = document.querySelector("[data-table-felt]")!.parentElement!.getBoundingClientRect();
      return Math.abs(c.width - host.width) + Math.abs(c.height - host.height);
    })).toBeLessThan(3);
    await toggle.click();
    await expect(page.getByText("第 1 / 1 步")).toBeHidden();
  });
}
