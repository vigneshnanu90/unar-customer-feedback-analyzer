import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, type TestInfo } from "@playwright/test";
import path from "node:path";

export const ROOT = path.resolve(__dirname, "../../..");
export const SAMPLES = path.join(ROOT, "samples");
const SHOTS = path.join(ROOT, "reports/quality/screenshots");

/** Load the 200-review demo set from the entry page and wait until the demo analysis has finished. */
export async function startDemo(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo scenarios" }).selectOption("standard");
  await page.getByRole("button", { name: "Load scenario" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  // Wait on the server's status (the banner can be "hidden" simply because it has not rendered yet).
  const id = await page.evaluate(() => window.localStorage.getItem("unar.analysis"));
  expect(id).toBeTruthy();
  await expect
    .poll(async () => (await (await page.request.get(`/api/v1/analyses/${id}/status`)).json()).status, { timeout: 60_000 })
    .toBe("completed");
  await expect(page.getByText("Analysing reviews")).toBeHidden({ timeout: 15_000 });
  await expect(page.getByText("Reviews analysed")).toBeVisible();
}

/** WCAG 2.2 A/AA scan; serious and critical violations fail the test, all findings are attached. */
export async function expectAccessible(page: Page, testInfo: TestInfo, label: string): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  await testInfo.attach(`axe-${label}.json`, { body: JSON.stringify(results.violations, null, 2), contentType: "application/json" });
  const blocking = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(blocking.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`), label).toEqual([]);
}

export async function shot(page: Page, testInfo: TestInfo, name: string): Promise<void> {
  await page.waitForTimeout(300); // let fades settle
  const { scroll, client } = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }));
  expect(scroll, `${name}: page must not scroll horizontally`).toBeLessThanOrEqual(client);
  await page.screenshot({ path: path.join(SHOTS, `${testInfo.project.name}-${name}.png`), fullPage: true });
}
