import { expect, test } from "@playwright/test";
import { expectAccessible, shot, startDemo } from "./helpers";

/* Responsive and accessibility sweep: every main page at five widths (small Android, iPhone, tablet portrait,
 * small laptop, desktop). Each page must not scroll horizontally, must have one visible h1 and must pass the
 * WCAG 2.2 AA axe rules, which include target-size. Runs once, in the desktop project; viewports are set here. */
const WIDTHS = [
  { name: "360", width: 360, height: 740 },
  { name: "390", width: 390, height: 844 },
  { name: "768", width: 768, height: 1024 },
  { name: "1024", width: 1024, height: 768 },
  { name: "1440", width: 1440, height: 900 },
];
const PAGES = ["/dashboard", "/reviews", "/urgent", "/reports", "/upload", "/history", "/"];

test.describe("Responsive layout and accessibility at 360/390/768/1024/1440", () => {
  test.skip(({ isMobile }) => isMobile, "viewports are set explicitly; one project is enough");

  test("every page fits, has one h1 and passes axe at every width", async ({ page }, testInfo) => {
    test.setTimeout(300_000);
    await startDemo(page);
    for (const vp of WIDTHS) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      for (const path of PAGES) {
        await page.goto(path);
        await expect(page.locator("h1:visible")).toHaveCount(1);
        if (path === "/reports") await expect(page.getByRole("heading", { name: "Verified numbers" })).toBeVisible();
        const label = `w${vp.name}${path === "/" ? "-entry" : path.replace("/", "-")}`;
        await shot(page, testInfo, label); // asserts no horizontal scrolling
        await expectAccessible(page, testInfo, label);
      }
    }
  });

  test("Tamil interface fits at the narrowest width", async ({ page }, testInfo) => {
    await startDemo(page);
    await page.setViewportSize({ width: 360, height: 740 });
    await page.evaluate(() => window.localStorage.setItem("unar.locale", "ta"));
    for (const path of ["/dashboard", "/reviews", "/reports"]) {
      await page.goto(path);
      await expect(page.locator("html")).toHaveAttribute("lang", "ta");
      await shot(page, testInfo, `w360-ta${path.replace("/", "-")}`);
      await expectAccessible(page, testInfo, `w360-ta${path}`);
    }
  });
});
