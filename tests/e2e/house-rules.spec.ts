import { expect, test } from "@playwright/test";

test("a table can use another region's tai and everyone sees it before the start", async ({ page, browser }) => {
  await page.goto("/");
  await page.getByLabel("座位 2").selectOption("open");
  const picker = page.getByLabel(/^台數規則/);
  await expect(picker).toHaveValue("gamesofa");
  await picker.selectOption("north");
  await expect(page.getByText("天胡 16、字一色 16")).toBeVisible();
  await page.getByRole("button", { name: "開桌" }).click();
  await page.waitForURL(/\/room\//);
  await expect(page.getByText("台數規則：北部常見（天胡 16、字一色 16）")).toBeVisible();

  const friend = await (await browser.newContext()).newPage();
  await friend.goto(page.url());
  await friend.getByRole("button", { name: "入座" }).click();
  await expect(friend.getByText(/台數規則：北部常見/)).toBeVisible();

  // the table's own tai table shows the changed values
  await page.getByRole("button", { name: "開始", exact: true }).click();
  await expect(page.locator("canvas")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "台數表" }).click();
  await expect(page.getByRole("dialog", { name: "台數表" }).getByText(/台數規則：北部常見/)).toBeVisible();
});
