import { expect, type Page, test } from "@playwright/test";
import { autoDecision } from "../../frontend/lib/autoPlay";
import type { Action, ActionType } from "../../frontend/lib/protocol";

type Message = { type: string; payload: Record<string, unknown> };
type View = { game_id: string; you: number; players: { flowers: number[]; seat_wind: number }[] };

/** A table against three AIs, waiting for our discard. From here on the client's moves are
 * recorded instead of sent, so injected requests can be answered without upsetting the game. */
async function heldTable(page: Page) {
  const sent: Message[] = [];
  let hold = false;
  let toClient: (m: string) => void = () => {};
  const last: Record<string, Message["payload"]> = {};
  await page.routeWebSocket(/\/ws\//, (ws) => {
    const server = ws.connectToServer();
    server.onMessage((m) => {
      const frame = JSON.parse(String(m)) as Message;
      const all = frame.type === "BATCH" ? (frame.payload.messages as Message[]) : [frame];
      for (const one of all) last[one.type] = one.payload;
      ws.send(m);
    });
    ws.onMessage((m) => {
      const msg = JSON.parse(String(m)) as Message;
      if (hold && msg.type === "ACTION") sent.push(msg);
      else server.send(m);
    });
    toClient = (m) => ws.send(m);
  });
  await page.goto("/");
  await page.locator("select").filter({ has: page.locator("option[value=none]") }).selectOption("none");
  await page.getByRole("button", { name: /^(開桌|Open table)$/ }).click();
  await page.waitForURL(/\/room\//);
  await page.getByRole("button", { name: /^(開始|Start)$/ }).click();
  const hint = page.getByRole("button", { name: /^(提示|Hint)$/ });
  const pass = page.getByRole("button", { name: /^(過|Pass)$/ });
  await expect(async () => {
    if (await pass.isVisible()) await pass.click({ timeout: 500 }).catch(() => {});
    expect(await hint.isVisible()).toBe(true);
  }).toPass({ timeout: 60_000, intervals: [150] });
  hold = true;
  const inject = (type: string, payload: object) => toClient(JSON.stringify({ type, payload }));
  const view = last.STATE_UPDATE as unknown as View;
  const room = last.ROOM_STATE as { config: object; match: object };
  const ask = (...types: ActionType[]) => inject("ACTION_REQUEST", {
    player: view.you, deadline: null, waits: {}, legal_actions: types.map((action_type) => ({ action_type, tile: null })),
  });
  const moves = () => sent.map((m) => m.payload.action_type);
  return { inject, view, room, ask, moves };
}

const act = (action_type: ActionType, tile: number | null = null): Action => ({ action_type, tile });

test("the automatic options decide only what they are for", () => {
  const all = { win: true, pass: true, discard: true };
  const off = { win: false, pass: false, discard: false };
  const turn = { phase: "DISCARD" as const, turn: 0, you: 0, last_draw: 5 };
  const call = { phase: "RESPONSE" as const, turn: 1, you: 0, last_draw: null };
  const calls = [act("PASS"), act("PON"), act("KONG", 3), act("CHI_LOW")];
  const discards = [act("DISCARD", 2), act("DISCARD", 5), act("TING", 5)];
  const of = (...a: Parameters<typeof autoDecision>) => {
    const d = autoDecision(...a);
    return [d.action?.action_type ?? null, d.action?.tile ?? null, d.stopDiscard];
  };
  expect(of(off, calls, call)).toEqual([null, null, false]);
  expect(of(all, [], turn)).toEqual([null, null, false]);
  expect(of(all, calls, call)).toEqual(["PASS", null, false]);
  expect(of(all, [...calls, act("HU")], call)).toEqual(["HU", null, false]);
  expect(of({ ...off, pass: true }, [...calls, act("HU")], call)).toEqual([null, null, false]);  // never past a win
  expect(of({ ...off, win: true }, calls, call)).toEqual([null, null, false]);
  expect(of({ ...off, discard: true }, discards, turn)).toEqual(["DISCARD", 5, false]);
  expect(of({ ...off, discard: true }, [...discards, act("HU")], turn)).toEqual([null, null, true]);
  expect(of(all, [...discards, act("HU")], turn)).toEqual(["HU", null, false]);
  expect(of(all, [...discards, act("KONG", 9)], turn)).toEqual([null, null, true]);
  expect(of(all, discards, { ...turn, last_draw: null })).toEqual([null, null, false]);  // after a call nothing was drawn
  expect(of(all, discards, { ...turn, you: null })).toEqual([null, null, false]);  // a spectator
});

for (const [width, height] of [[1440, 900], [844, 390]]) {
  test.describe(`table helpers at ${width}x${height}`, () => {
    test.use({ viewport: { width, height } });
    const small = width < 1024;

    test("automatic moves answer the request on the table, wait for a win and reset each hand", async ({ page }) => {
      const { inject, view, room, ask, moves } = await heldTable(page);
      const win = page.getByRole("button", { name: "自動胡" });
      const pass = page.getByRole("button", { name: "不吃碰" });
      const discard = page.getByRole("button", { name: "自動摸切" });
      for (const b of [win, pass, discard]) await expect(b).toHaveAttribute("aria-pressed", "false");

      ask("PASS", "PON");
      await page.waitForTimeout(700);
      expect(moves()).toEqual([]);
      await pass.click();  // counts for the request already up
      await expect.poll(moves).toEqual(["PASS"]);

      await pass.click();
      ask("PASS", "PON");
      await expect(page.getByRole("button", { name: /^碰/ })).toBeVisible();
      // on again and, within the delay, off: nothing was played
      await pass.evaluate(async (el: HTMLElement) => {
        el.click();
        await new Promise((r) => setTimeout(r, 100));
        el.click();
      });
      await page.waitForTimeout(700);
      expect(moves()).toEqual(["PASS"]);
      await pass.click();
      await expect.poll(moves).toEqual(["PASS", "PASS"]);

      ask("PASS", "PON", "HU");
      await page.waitForTimeout(700);
      expect(moves()).toHaveLength(2);
      await win.click();
      await expect.poll(moves).toEqual(["PASS", "PASS", "HU"]);
      await win.click();

      ask("DISCARD", "KONG");
      await discard.click();
      await expect(discard).toHaveAttribute("aria-pressed", "false");  // something to decide
      inject("STATE_UPDATE", { ...view, last_draw: null });
      ask("DISCARD");
      await discard.click();
      await win.click();
      await expect(discard).toHaveAttribute("aria-pressed", "true");
      inject("STATE_UPDATE", { ...view, game_id: "another" });
      await expect(discard).toHaveAttribute("aria-pressed", "false");
      await expect(pass).toHaveAttribute("aria-pressed", "false");
      await expect(win).toHaveAttribute("aria-pressed", "true");

      inject("ROOM_STATE", { ...room, config: { ...room.config, tutor: true } });
      await expect(win).toBeHidden();
      inject("ROOM_STATE", room);
      await expect(win).toBeVisible();
      inject("ROOM_STATE", { ...room, scenario: { id: "x", title: "防守", description: "", category: "防守" } });
      await expect(win).toBeHidden();
      await page.reload();
      await expect(win).toHaveAttribute("aria-pressed", "true");  // the one choice that is kept
    });

    test("the tai table opens over the table, finds items and marks ours", async ({ page }) => {
      const { inject, view, ask, moves } = await heldTable(page);
      const me = { ...view.players[view.you], flowers: [34 + view.players[view.you].seat_wind] };
      inject("STATE_UPDATE", { ...view, dealer: view.you, dealer_streak: 2,
        players: view.players.map((p, i) => (i === view.you ? me : p)) });
      ask("PASS", "PON");
      const sheet = page.getByRole("dialog", { name: "台數表" });
      if (small) {
        await page.getByRole("button", { name: "選單" }).focus();
        await page.keyboard.press("Enter");
        await page.getByRole("button", { name: "台數表" }).focus();
        await page.keyboard.press("Enter");
      } else await page.getByRole("button", { name: "台數表" }).click();
      await expect(sheet.locator("[data-tai]")).toHaveCount(38);
      await expect(sheet.locator("[data-met]")).toContainText("莊家、連莊拉莊、正花");
      await expect(sheet.locator("[data-tai=T06]")).toContainText("不並計：自摸、門清");
      await sheet.getByRole("searchbox").fill("8");
      await expect(sheet.locator("[data-tai=T24]")).toBeVisible();
      await expect(sheet.locator("[data-tai=T01]")).toBeHidden();
      await sheet.getByRole("searchbox").fill("四喜");
      await expect(sheet.locator("[data-tai]")).toHaveCount(2);
      await sheet.getByRole("button", { name: "關閉" }).focus();
      await page.keyboard.press("Escape");
      await expect(sheet).toBeHidden();
      expect(moves()).toEqual([]);  // Esc closed the sheet and did not pass
      if (small) await expect(page.getByRole("button", { name: "選單" })).toBeFocused();
      await page.keyboard.press("b");
      await expect(sheet).toBeVisible();
      await sheet.getByRole("button", { name: "關閉" }).focus();
      await page.keyboard.press("b");
      await expect(sheet).toBeHidden();
    });

    test("the match record lists each hand and adds up", async ({ page }) => {
      const { inject, room } = await heldTable(page);
      const open = async () => {
        if (small) await page.getByRole("button", { name: "選單" }).click();
        await page.getByRole("button", { name: "本場戰績" }).click();
      };
      const sheet = page.getByRole("dialog", { name: "本場戰績" });
      await open();
      await expect(sheet).toContainText("打完第一手後");
      await page.keyboard.press("Escape");
      const base = { round_wind: 0, flower_win: false };
      inject("ROOM_STATE", { ...room, match: { ...room.match, hands_played: 3, history: [
        { ...base, dealer: 0, streak: 0, winner: 2, loser: 1, self_draw: false, tai: 4,
          items: [{ id: "T29", tai: 4 }], payments: [0, -300, 300, 0] },
        { ...base, dealer: 1, streak: 0, winner: null, loser: null, self_draw: false, tai: 0, items: [], payments: [0, 0, 0, 0] },
        { ...base, dealer: 1, streak: 1, winner: 0, loser: null, self_draw: true, tai: 6,
          items: [{ id: "T06", tai: 3 }, { id: "T09", tai: 1 }, { id: "T09", tai: 1 }], payments: [900, -400, -250, -250] },
      ] } });
      await open();
      const row = (n: number) => sheet.locator(`[data-hand="${n}"]`);
      await expect(row(1)).toContainText("電腦三號 胡牌");
      await expect(row(1)).toContainText("電腦二號 放槍");
      await expect(row(1)).toContainText("碰碰胡");
      await expect(row(2)).toContainText("流局");
      await expect(row(3)).toContainText("連 1");
      await expect(row(3)).toContainText("門清自摸、三元刻 ×2");
      await expect(sheet.locator("[data-total]")).toHaveText(["+900", "-700", "+50", "-250"]);
      const wide = await sheet.getByRole("region").evaluate((el) => el.scrollWidth - el.clientWidth);
      expect(wide).toBeLessThanOrEqual(1);
    });

    test("bubbles, switches and the header keep clear of everything else", async ({ page }) => {
      await page.addInitScript(() => localStorage.setItem("maijong.locale", "en"));
      const { inject, view } = await heldTable(page);
      const tiles = [...Array(34).keys()];
      inject("ACTION_REQUEST", { player: view.you, deadline: Date.now() / 1000 + 25, waits: {},
        legal_actions: [...tiles.flatMap((tile) => [act("DISCARD", tile), act("TING", tile)]), act("KONG", 3), act("HU")] });
      await page.keyboard.press("ArrowRight");
      await page.waitForTimeout(500);
      const long = "這是一段很長的話，用來確認對話泡泡會截斷，不會蓋住整張牌桌或任何按鈕，後面還有好多好多字";
      for (const seat of [0, 1, 2, 3]) inject("CHAT", { seat, message: seat === 2 ? "打得好" : long, ...(seat === 2 ? { phrase: "nice" } : {}) });
      await expect(page.locator("[data-bubble]")).toHaveCount(4);
      await expect(page.locator("[data-bubble]").filter({ hasText: "Well played" })).toHaveCount(1);
      await page.waitForTimeout(450);
      const hits = await page.evaluate(() => {
        const box = (el: Element) => el.getBoundingClientRect();
        const table = box(document.querySelector("[data-table-felt]")!.parentElement!);
        const mine = box(document.querySelector("[data-seat-panel='0']")!);
        const name = (el: Element) => el.getAttribute("data-bubble") ?? el.getAttribute("data-seat-panel") ?? el.textContent;
        const out: string[] = [];
        const bubbles = [...document.querySelectorAll("[data-bubble]")];
        const panels = [...document.querySelectorAll("[data-seat-panel]")];
        const buttons = [...document.querySelectorAll(".table-actions button, [data-auto] button, [data-tile-info] > *")];
        const check = (as: Element[], bs: Element[]) => {
          for (const a of as) for (const b of bs) {
            const [p, q] = [box(a), box(b)];
            if (p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1) out.push(`${name(a)} x ${name(b)}`);
          }
        };
        check(bubbles, [...panels, ...buttons]);
        check([...document.querySelectorAll("[data-auto] button")], panels);
        for (const b of bubbles) {
          const r = box(b);
          if (r.bottom > mine.top || r.left < table.left || r.right > table.right || r.top < table.top) out.push(`${name(b)} leaves the table`);
        }
        const header = document.querySelector("header")!;
        if (header.scrollWidth > header.clientWidth + 1) out.push("header overflows");
        return out;
      });
      expect(hits).toEqual([]);
      await expect(page.locator("[data-bubble]")).toHaveCount(0, { timeout: 5000 });
    });
  });
}

test("the table header fits the smallest landscape phone in English", async ({ page }) => {
  await page.setViewportSize({ width: 667, height: 375 });
  await page.addInitScript(() => localStorage.setItem("maijong.locale", "en"));
  const { inject, view } = await heldTable(page);
  inject("STATE_UPDATE", { ...view, dealer_streak: 9, hand_no: 28, round_wind: 1 });
  await expect(page.locator("header")).toContainText("streak 9");
  expect(await page.locator("header").evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
  await expect(page.getByRole("button", { name: "Menu" })).toBeInViewport({ ratio: 1 });
});

test("a quick phrase shows beside the speaker's seat, in each reader's language", async ({ page, browser }) => {
  await page.goto("/");
  await page.locator("select").filter({ has: page.locator("option[value=open]") }).nth(1).selectOption("open");
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  const friend = await (await browser.newContext({ viewport: { width: 844, height: 390 } })).newPage();
  await friend.addInitScript(() => localStorage.setItem("maijong.locale", "en"));
  await friend.goto(page.url());
  await friend.getByRole("button", { name: "Take a seat" }).click();
  await expect(friend.getByRole("heading", { name: "Waiting to start" })).toBeVisible();
  await page.getByRole("button", { name: "開始", exact: true }).click();

  await page.getByRole("button", { name: "快捷用語" }).click();
  await page.getByRole("button", { name: "打得好" }).click();
  await expect(page.locator("[data-bubble='0']")).toContainText("打得好");
  await expect(friend.locator("[data-bubble]")).toContainText("Well played");
  await page.getByRole("button", { name: "快捷用語" }).click();
  await expect(page.getByRole("button", { name: "謝謝" })).toBeDisabled();  // one every two seconds
  await expect(page.getByRole("button", { name: "謝謝" })).toBeEnabled();
  await expect(friend.locator("[data-bubble]")).toHaveCount(0, { timeout: 5000 });

  await friend.getByRole("button", { name: "Quick phrases" }).click();
  await friend.getByLabel("Hide other players' bubbles").check();
  await page.getByRole("button", { name: "謝謝" }).click();
  await expect(friend.getByRole("button", { name: "Log and chat, 2 unread" })).toBeVisible();
  await expect(friend.locator("[data-bubble]")).toHaveCount(0);
  await friend.getByRole("button", { name: "Hurry up, please" }).click();
  await expect(friend.locator("[data-bubble='0']")).toContainText("Hurry up, please");  // our own still shows
  await expect(page.locator("[data-bubble]").filter({ hasText: "快一點嘛" })).toBeVisible();
  await page.getByRole("tab", { name: /聊天/ }).click();
  await expect(page.locator("aside")).toContainText("謝謝");
  await friend.getByRole("button", { name: /^Log and chat/ }).click();
  await expect(friend.getByRole("dialog", { name: "Log and chat" })).toContainText("Thank you");
});

test("the tai lesson leads to the full table, which fits a phone in both languages", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/tutor/lesson/tai");
  await page.getByRole("link", { name: "看完整台數表" }).click();
  await expect(page.getByRole("heading", { name: "台數表" })).toBeVisible();
  await expect(page.locator("[data-tai]")).toHaveCount(38);
  await page.evaluate(() => localStorage.setItem("maijong.locale", "en"));
  await page.reload();
  await expect(page.getByRole("heading", { name: "Tai table" })).toBeVisible();
  const chinese = (await page.locator("main").innerText()).match(/[\u4e00-\u9fff]{2,}/g) ?? [];
  expect(chinese.filter((w) => w !== "中文")).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});
