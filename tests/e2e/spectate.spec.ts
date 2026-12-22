import { expect, test } from "@playwright/test";

const API = `${process.env.E2E_API ?? "http://localhost:8010"}/api/v1`;

test("a link to a table that is playing lets people watch without a seat", async ({ page, browser }) => {
  const res = await page.request.post(`${API}/rooms`, { data: { type: "PRIVATE", config: {
    time_limit: null, rounds: 1, bot_delay: 0, bot_levels: [null, 3, 3, 3] } } });
  const { room_id } = (await res.json()) as { room_id: string };
  const url = `/room/${room_id}`;
  await page.goto(url);
  await page.getByRole("button", { name: "入座" }).click();
  await expect(page.getByRole("heading", { name: "等待開局" })).toBeVisible();

  // the table is full: the waiting room can be watched too, but not started from there
  const watcher = await (await browser.newContext()).newPage();
  await watcher.goto(url);
  await expect(watcher.getByRole("heading", { name: "這桌已經坐滿了。" })).toBeVisible();
  await watcher.getByRole("button", { name: "觀戰" }).click();
  await expect(watcher.getByText("你正在觀戰，開打後會直接看到牌桌。")).toBeVisible();
  await expect(watcher.getByRole("button", { name: "開始", exact: true })).toHaveCount(0);
  await expect(page.getByRole("img", { name: "1 人觀戰" })).toBeVisible();

  await page.getByRole("button", { name: "開始", exact: true }).click();
  await expect(watcher.getByText("觀戰中", { exact: true })).toBeVisible();
  await expect(watcher.locator("[data-seat-panel]")).toHaveCount(4);
  await expect(page.locator("[data-seat-panel]")).toHaveCount(4);

  // nothing to play with, whoever's turn it is
  await expect(page.getByRole("group", { name: "可執行的動作" })).toBeVisible();
  await expect(watcher.getByRole("group", { name: "可執行的動作" })).toHaveCount(0);
  await expect(watcher.locator("[data-hand-list]")).toHaveCount(0);

  const bottom = watcher.locator('[data-seat-panel="0"]');
  const seatOne = (await page.locator('[data-seat-panel="0"]').getAttribute("aria-label"))!;
  await expect(bottom).toHaveAttribute("aria-label", seatOne);
  await watcher.getByRole("button", { name: "換個座位看" }).click();
  const seatTwo = (await page.locator('[data-seat-panel="1"]').getAttribute("aria-label"))!;
  await expect(bottom).toHaveAttribute("aria-label", seatTwo);

  // they read the chat but cannot write in it
  await watcher.getByRole("tab", { name: /聊天/ }).click();
  await page.getByRole("tab", { name: /聊天/ }).click();
  await page.getByRole("textbox", { name: "聊天訊息" }).fill("大家好");
  await page.getByRole("button", { name: "送出" }).click();
  await expect(watcher.locator("aside").getByText("大家好")).toBeVisible();
  await expect(watcher.getByRole("textbox")).toHaveCount(0);

  // someone who arrives later gets the same offer, and leaving is counted
  const late = await (await browser.newContext()).newPage();
  await late.goto(url);
  await expect(late.getByRole("heading", { name: "牌局已經開始了。" })).toBeVisible();
  await late.getByRole("button", { name: "觀戰" }).click();
  await expect(page.getByRole("img", { name: "2 人觀戰" })).toBeVisible();
  await late.close();
  await expect(page.getByRole("img", { name: "1 人觀戰" })).toBeVisible();
});

test("a practice table is not offered for watching", async ({ page, browser }) => {
  const list = (await (await page.request.get(`${API}/practice/scenarios`)).json()) as { id: string }[];
  const { room } = (await (await page.request.post(`${API}/practice/scenarios/${list[0].id}/play`)).json()) as { room: { room_id: string } };
  const other = await (await browser.newContext()).newPage();
  await other.goto(`/room/${room.room_id}`);
  await expect(other.getByRole("heading", { name: "牌局已經開始了。" })).toBeVisible();
  await expect(other.getByRole("button", { name: "觀戰" })).toHaveCount(0);
});
