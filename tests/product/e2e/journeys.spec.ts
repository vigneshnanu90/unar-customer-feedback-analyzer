import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { expectAccessible, SAMPLES, shot, startDemo } from "./helpers";

test.describe("AC-4 dashboard reconciles persisted rows (labelled demo)", () => {
  test("demo is labelled, completes, and charts drill into filtered reviews", async ({ page }, testInfo) => {
    await startDemo(page);
    await expect(page.getByText("Demo · sample analysis, not live AI").or(page.getByText("Demo data")).locator("visible=true").first()).toBeVisible();
    await expect(page.getByText("Live AI", { exact: true })).toHaveCount(0);
    await expect(page.getByText("Sentiment", { exact: true }).first()).toBeVisible();
    await shot(page, testInfo, "dashboard");
    await expectAccessible(page, testInfo, "dashboard");

    // Accessible alternative to the chart: table view.
    await page.getByRole("button", { name: "View as table" }).first().click();
    await expect(page.getByRole("table").first()).toBeVisible();
    await page.getByRole("button", { name: "View as chart" }).first().click();

    // Legend button drills down to negative reviews.
    await page.getByRole("button", { name: /^Negative \d/ }).first().click();
    await expect(page).toHaveURL(/\/reviews\?sentiment=negative/);
    await expect(page.getByText(/^\d+ reviews$/)).toBeVisible();
  });
});

test.describe("AC-1 validate and preview multilingual CSV with explicit exclusions", () => {
  test("mixed file shows exclusions with row numbers, then analyses the valid rows", async ({ page }, testInfo) => {
    await page.goto("/upload");
    await page.getByLabel("Choose file").setInputFiles(path.join(SAMPLES, "invalid-mixed-rows.csv"));
    await expect(page.getByRole("status").filter({ hasText: "5 of 12 rows are ready to analyse" })).toBeVisible();
    await expect(page.getByText("Excluded rows")).toBeVisible();
    await expect(page.getByText("duplicate_review_id")).toBeVisible();
    await shot(page, testInfo, "upload-validated");
    await expectAccessible(page, testInfo, "upload");
    await page.getByRole("button", { name: "Start analysis" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(page.getByText("Reviews analysed")).toBeVisible();
  });

  test("a file with missing columns is rejected with a clear message", async ({ page }) => {
    await page.goto("/upload");
    await page.getByLabel("Choose file").setInputFiles(path.join(SAMPLES, "invalid-missing-columns.csv"));
    await expect(page.getByRole("alert")).toContainText("The file could not be imported");
  });
});

test.describe("AC-3 triage HIGH reviews in the drawer", () => {
  test("open with the keyboard, copy-only reply, resolve, Esc closes and focus returns", async ({ page }, testInfo) => {
    await startDemo(page);
    await page.goto("/reviews?urgency=high");
    const firstRow = testInfo.project.name === "mobile" ? page.locator('main ul[aria-label="Reviews"] li button').first() : page.locator("tbody tr td button").first();
    await firstRow.focus();
    const opener = await firstRow.elementHandle(); // the exact element, not a re-resolving locator
    await page.keyboard.press("Enter");
    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByText("Human review required. Unar never posts replies.")).toBeVisible();
    await expect(drawer.getByRole("button", { name: "Copy reply" })).toBeVisible();
    await drawer.getByRole("button", { name: "Mark resolved" }).click();
    await expect(drawer.getByRole("button", { name: "Reopen" })).toBeVisible();
    await expect(drawer.getByRole("button", { name: "Reopen" })).toBeFocused(); // focus stays in the drawer
    await expect(drawer.getByText("Resolved")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    await expect.poll(() => opener!.evaluate((el) => el.isConnected && el === document.activeElement)).toBe(true);

    // Accessibility scan of the open drawer runs after the keyboard flow: axe running mid-flow made the
    // focus assertion intermittent (10/10 passes without it), so the two checks are kept separate.
    await page.keyboard.press("Enter");
    await expect(drawer).toBeVisible();
    await shot(page, testInfo, "drawer");
    await expectAccessible(page, testInfo, "drawer");
  });
});

test.describe("AC-3 urgent inbox", () => {
  test("lists only high-urgency open items", async ({ page }, testInfo) => {
    await startDemo(page);
    await page.goto("/urgent");
    await expect(page.getByRole("heading", { name: "Urgent inbox" })).toBeVisible();
    await expect(page.getByText(/^\d+ reviews$/)).toBeVisible();
    const scope = testInfo.project.name === "mobile" ? page.locator("main ul") : page.locator("tbody");
    await expect(scope.getByText("Medium")).toHaveCount(0);
    await expect(scope.getByText("Low", { exact: true })).toHaveCount(0);
    await expect(scope.getByText("Resolved")).toHaveCount(0);
    await shot(page, testInfo, "urgent");
    await expectAccessible(page, testInfo, "urgent");
  });
});

test.describe("AC-5 weekly report", () => {
  test("verified numbers are separate from AI prose with three actions", async ({ page }, testInfo) => {
    await startDemo(page);
    await page.goto("/reports");
    await expect(page.getByRole("heading", { name: "Verified numbers" })).toBeVisible();
    await expect(page.getByText("Calculated from stored reviews. AI does not produce these numbers.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Top complaints" })).toBeVisible();
    const actions = page.locator("section[aria-labelledby='actions-heading'] ol > li");
    await expect(actions).toHaveCount(3);
    await shot(page, testInfo, "report");
    await expectAccessible(page, testInfo, "report");
  });
});

test.describe("AC-3 history, Excel-safe Tamil export and delete", () => {
  test("export is Excel-safe and delete asks for confirmation", async ({ page }, testInfo) => {
    await startDemo(page);
    await page.goto("/history");
    await expect(page.getByRole("heading", { name: "History" })).toBeVisible();
    await shot(page, testInfo, "history");
    await expectAccessible(page, testInfo, "history");

    if (testInfo.project.name === "desktop") {
      const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: /Export CSV/ }).first().click()]);
      expect(download.suggestedFilename()).toMatch(/^unar-demo-fixture/);
      const body = fs.readFileSync((await download.path())!, "utf-8");
      expect(body.charCodeAt(0)).toBe(0xfeff);
      expect(body).toContain('"review_id","date","platform","rating","review_text","sentiment"');
      expect(body).not.toMatch(/\r\n"=/); // formula-leading cells neutralised
      expect(body).toMatch(/[\u0B80-\u0BFF]/); // Tamil text survives (UTF-8 with BOM for Excel)
    }

    const items = testInfo.project.name === "mobile" ? page.locator("main ul > li") : page.locator("tbody tr");
    const rowsBefore = await items.count();
    await page.getByRole("button", { name: /^Delete / }).first().click();
    const confirm = page.getByRole("alertdialog");
    await expect(confirm.getByRole("button", { name: "Cancel" })).toBeFocused();
    await confirm.getByRole("button", { name: "Delete" }).click();
    await expect(page.getByText("Batch deleted")).toBeVisible();
    await expect(items).toHaveCount(rowsBefore - 1);
  });
});

test.describe("AC-3 workspace isolation and localization", () => {
  test("a different browser session cannot see another workspace's batches", async ({ page, browser }) => {
    await startDemo(page);
    const other = await browser.newContext();
    const p2 = await other.newPage();
    await p2.goto("/history");
    await expect(p2.getByText("No batches yet.")).toBeVisible();
    await other.close();
  });

  test("Tamil toggle switches the interface and persists", async ({ page }, testInfo) => {
    await startDemo(page);
    await page.getByRole("group", { name: "Language" }).getByRole("button", { name: "தமிழ்" }).click();
    await expect(page.locator("html")).toHaveAttribute("lang", "ta");
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("lang", "ta");
    await shot(page, testInfo, "dashboard-ta");
    await expectAccessible(page, testInfo, "dashboard-ta");
    await page.getByRole("group", { name: /Language|மொழி/ }).getByRole("button", { name: "EN" }).click();
  });
});

test.describe("PR3 drawer focus in a real browser", () => {
  test("resolving in the urgent inbox removes the row; closing moves focus to the next review", async ({ page }, testInfo) => {
    await startDemo(page);
    await page.goto("/urgent");
    const rows = testInfo.project.name === "mobile" ? page.locator("main ul li button") : page.locator("tbody tr td button");
    await expect(rows.first()).toBeVisible();
    const before = await rows.count();
    expect(before).toBeGreaterThan(1);
    const opener = rows.first();
    const openedKey = await opener.getAttribute("data-focus-key");
    await opener.focus();
    await page.keyboard.press("Enter");
    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible();
    await drawer.getByRole("button", { name: "Mark resolved" }).click();
    await expect(drawer.getByRole("button", { name: "Reopen" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    // The resolved review leaves the open-only inbox, so focus must land on another review control, not <body>.
    await expect(page.locator(`[data-focus-key="${openedKey}"]:visible`)).toHaveCount(0);
    await expect
      .poll(() => page.evaluate(() => document.activeElement?.closest("[data-review-list]") !== null && document.activeElement?.hasAttribute("data-focus-key")))
      .toBe(true);
  });
});

test.describe("PR3 asynchronous weekly report", () => {
  test("insights move from queued to ready without a manual refresh, and the API never blocks", async ({ page }) => {
    await startDemo(page);
    const id = await page.evaluate(() => window.localStorage.getItem("unar.analysis"));
    const seen = new Set<string>();
    page.on("response", async (r) => {
      if (/\/report(\?|$)|\/report\/insights/.test(r.url()) && r.ok()) {
        try {
          seen.add((await r.json()).status);
        } catch {
          /* not JSON */
        }
      }
    });
    await page.goto("/reports");
    await expect(page.getByRole("heading", { name: "Verified numbers" })).toBeVisible(); // numbers render before AI prose
    const actions = page.locator("section[aria-labelledby='actions-heading'] ol > li");
    await expect(actions).toHaveCount(3, { timeout: 60_000 });
    expect(seen.has("ready")).toBe(true);
    expect([...seen].every((s) => ["not_started", "pending", "processing", "ready"].includes(s))).toBe(true);
    // GET is read-only and returns the cached job; repeating the request does not start another generation.
    const again = await (await page.request.post(`/api/v1/analyses/${id}/report/insights`)).json();
    expect(again.status).toBe("ready");
  });
});

test.describe("PR8 weekly report completeness", () => {
  test("lists the critical complaints the themes leave out, drills down, follows resolve, and reads in Tamil", async ({ page }, testInfo) => {
    await page.goto("/");
    await page.getByRole("combobox", { name: "Demo scenarios" }).selectOption("two_weeks");
    await page.getByRole("button", { name: "Load scenario" }).click();
    await expect(page).toHaveURL(/\/(dashboard|compare)$/); // the two-week scenario opens the comparison
    const id = (await page.evaluate(() => window.localStorage.getItem("unar.analysis"))) as string;
    expect(id).toBeTruthy();
    await expect
      .poll(async () => (await (await page.request.get(`/api/v1/analyses/${id}/status`)).json()).status, { timeout: 60_000 })
      .toBe("completed");

    await page.goto("/reports");
    await expect(page.locator("section[aria-labelledby='actions-heading'] ol > li")).toHaveCount(3, { timeout: 60_000 });
    const report = await (await page.request.get(`/api/v1/analyses/${id}/report`)).json();
    const cited = new Set<string>(report.complaints.flatMap((c: { review_ids: string[] }) => c.review_ids));
    expect(report.coverage.critical.length).toBeGreaterThan(0); // this demo week's themes omit HIGH complaints
    expect(report.coverage.high_in_themes + report.coverage.high_uncited_open + report.coverage.high_uncited_resolved)
      .toBe(report.verified.high_urgency);

    const section = page.getByTestId("report-coverage");
    await expect(section.getByRole("heading", { name: "Additional critical complaints requiring attention" })).toBeVisible();
    const first = report.coverage.critical[0];
    for (const rid of first.open_review_ids.slice(0, 8)) {
      expect(cited.has(rid)).toBe(false);
      await expect(section.getByRole("link", { name: rid, exact: true })).toBeVisible();
    }
    await shot(page, testInfo, "report-coverage");
    await expectAccessible(page, testInfo, "report-coverage");

    // Drill-down: the filtered list holds every listed complaint.
    await section.getByRole("link", { name: "View open high-urgency reviews about this topic" }).first().click();
    await expect(page).toHaveURL(/\/reviews\?.*urgency=high/);
    const query = new URL(page.url()).searchParams;
    const drilled = await (await page.request.get(`/api/v1/analyses/${id}/reviews?${query.toString()}&page_size=100`)).json();
    const drilledIds = new Set<string>(drilled.items.map((r: { review_id: string }) => r.review_id));
    for (const rid of first.open_review_ids) expect(drilledIds.has(rid)).toBe(true);
    await expect(page.getByRole("status").filter({ hasText: `${drilled.total} review` })).toBeVisible();

    // Resolving a listed complaint removes it from the section without regenerating the report.
    const target = first.open_review_ids[0];
    const list = await (await page.request.get(`/api/v1/analyses/${id}/reviews`, { params: { q: target } })).json();
    expect((await page.request.patch(`/api/v1/reviews/${list.items[0].id}`, { data: { status: "resolved" } })).ok()).toBe(true);
    await page.goto("/reports");
    await expect(page.locator("section[aria-labelledby='actions-heading'] ol > li")).toHaveCount(3);
    const after = await (await page.request.get(`/api/v1/analyses/${id}/report`)).json();
    expect(after.generated_at).toBe(report.generated_at);
    await expect(page.getByTestId("report-coverage").getByRole("link", { name: target, exact: true })).toHaveCount(0);

    await page.evaluate(() => window.localStorage.setItem("unar.locale", "ta"));
    await page.reload();
    await expect(page.getByRole("heading", { name: "கவனிக்க வேண்டிய கூடுதல் முக்கிய புகார்கள்" })).toBeVisible({ timeout: 30_000 });
    await expectAccessible(page, testInfo, "report-coverage-ta");
  });
});
