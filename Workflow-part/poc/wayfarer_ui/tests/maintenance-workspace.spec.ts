import { test, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";

test("engineer completes the isolated maintenance journey with original evidence and persisted release", async ({
  page,
}) => {
  test.setTimeout(90_000);
  page.setDefaultTimeout(12_000);
  const server = spawn(
    "python",
    [fileURLToPath(new URL("./poc_fixture_server.py", import.meta.url))],
    { stdio: ["ignore", "pipe", "pipe"] },
  );
  let stderr = "";
  server.stderr.on("data", (data) => {
    stderr += String(data);
  });
  try {
    const fixture = await new Promise<{ url: string; bootstrap_path: string }>(
      (resolve, reject) => {
        let output = "";
        const timer = setTimeout(
          () =>
            reject(
              new Error(`Disposable fixture startup timed out: ${stderr}`),
            ),
          15_000,
        );
        server.once("error", (error) => {
          clearTimeout(timer);
          reject(error);
        });
        server.once("exit", (code) => {
          clearTimeout(timer);
          reject(new Error(`Disposable fixture exited ${code}: ${stderr}`));
        });
        server.stdout.on("data", (data) => {
          output += String(data);
          if (output.includes("\n")) {
            clearTimeout(timer);
            resolve(JSON.parse(output.split("\n")[0]));
          }
        });
      },
    );
    const session = await (
      await page.request.get(fixture.url + "api/poc/session")
    ).json();
    const headers = {
      Origin: new URL(fixture.url).origin,
      "X-CSRF-Token": session.csrf_token,
    };
    const engineer = {
      username: "maintenance-engineer",
      display_name: "Maintenance Engineer",
      password: "fictional-engineer-password",
    };
    expect(
      (
        await page.request.post(fixture.url + "api/poc/setup", {
          headers,
          data: {
            setup_token: (
              await readFile(fixture.bootstrap_path, "utf8")
            ).trim(),
            finance: {
              username: "fixture-finance",
              display_name: "Fixture Finance",
              password: "fictional-finance-password",
            },
            engineer,
          },
        })
      ).ok(),
    ).toBeTruthy();
    expect(
      (
        await page.request.post(fixture.url + "api/poc/login", {
          headers,
          data: { username: engineer.username, password: engineer.password },
        })
      ).ok(),
    ).toBeTruthy();
    await mkdir(
      fileURLToPath(new URL("../../output/poc-checks", import.meta.url)),
      { recursive: true },
    );
    const oneScreen = async () => {
      for (const viewport of [{ width: 1440, height: 900 }, { width: 1366, height: 768 }]) {
        await page.setViewportSize(viewport);
        const layout = await page.locator(".maintenance-workspace").evaluate(element => {
          const stage = element.querySelector<HTMLElement>(".maintenance-stage-content")!;
          const reader = element.querySelector<HTMLElement>(".maintenance-source-scroll");
          return { outerHeight: element.clientHeight, outerScroll: element.scrollHeight,
            stageHeight: stage.clientHeight, stageScroll: stage.scrollHeight,
            reader: reader ? { height: reader.clientHeight, bottom: reader.getBoundingClientRect().bottom } : null };
        });
        expect(layout.outerScroll, JSON.stringify(layout)).toBeLessThanOrEqual(layout.outerHeight + 1);
        expect(layout.stageScroll, JSON.stringify(layout)).toBeLessThanOrEqual(layout.stageHeight + 1);
        if (layout.reader) {
          expect(layout.reader.height, JSON.stringify(layout)).toBeGreaterThan(150);
          expect(layout.reader.bottom, JSON.stringify(layout)).toBeLessThanOrEqual(viewport.height);
        }
      }
      await page.setViewportSize({ width: 1440, height: 900 });
    };
    const capture = (name: string) =>
      page.screenshot({
        path: fileURLToPath(
          new URL(
            `../../output/poc-checks/maintenance-${name}.png`,
            import.meta.url,
          ),
        ),
        fullPage: true,
      });
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(fixture.url);
    await expect(
      page.getByRole("heading", { name: "AI maintenance", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("Training demo · 20 cases", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Seed 3 demo reports" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Seed 3 demo reports" }).click();
    await expect(page.locator(".maintenance-report")).toHaveCount(3);
    for (const id of ["C-0911", "C-0916", "C-0927"])
      await expect(
        page.locator(".maintenance-report").filter({ hasText: id }),
      ).toBeVisible();
    const comparison = page.getByRole("region", {
      name: "Source comparison for C-0911",
    });
    await expect(comparison).toBeVisible();
    await expect(
      comparison.locator(".maintenance-field-comparison"),
    ).toHaveCount(6);
    await expect(
      comparison.locator('.source-original-page[data-rendered="true"]').first(),
    ).toBeVisible();
    const original = await page.request.get(
      fixture.url + "api/poc/maintenance-case?claim_id=C-0911",
    );
    const sourceCase = await original.json();
    const pdfResponse = await page.request.get(
      fixture.url +
        "api/poc/maintenance-document?" +
        new URLSearchParams({
          claim_id: "C-0911",
          document_id: sourceCase.documents[0].document_id,
        }),
    );
    expect(pdfResponse.ok()).toBeTruthy();
    expect(pdfResponse.headers()["content-type"]).toContain("application/pdf");
    expect((await pdfResponse.body()).subarray(0, 5).toString()).toBe("%PDF-");
    await oneScreen();
    await capture("flags");
    await comparison.scrollIntoViewIfNeeded();
    await capture("source");
    await page
      .getByRole("button", { name: "Start investigating", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: "Mark fix in progress" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Mark fix in progress" }).click();
    await expect(
      page.getByRole("button", { name: "Mark report verified" }),
    ).toBeDisabled();
    await page.getByRole("button", { name: "Continue to Improve" }).click();
    await oneScreen();
    await page
      .getByLabel("Candidate label", { exact: true })
      .fill("Evidence reviewed v3");
    // A valid note longer than the private-preference string limit must still publish.
    await page
      .getByLabel("Change note", { exact: true })
      .fill("Reviewed source evidence and prepared instructions. ".repeat(14));
    await expect(
      page.getByLabel("Additional extraction instructions", { exact: false }),
    ).toHaveValue("");
    await page
      .getByRole("button", { name: "Publish candidate", exact: true })
      .click();
    await expect(
      page.getByRole("radio", { name: /Recorded replay/ }),
    ).toBeChecked();
    await expect(
      page.getByRole("radio", { name: /Live evaluation/ }),
    ).toBeDisabled();
    await page
      .getByRole("button", { name: "Run recorded replay", exact: true })
      .click();
    await expect(
      page.getByRole("heading", {
        name: "The candidate passed this training check",
      }),
    ).toBeVisible();
    const measurements = page.getByRole("region", {
      name: "Baseline and candidate measurements",
    });
    await expect(
      measurements.getByText("17 / 20", { exact: true }),
    ).toBeVisible();
    await expect(
      measurements.getByText("20 / 20", { exact: true }),
    ).toBeVisible();
    await expect(
      measurements.getByText("85.0%", { exact: true }),
    ).toBeVisible();
    await expect(
      measurements.getByText("84.4%", { exact: true }),
    ).toBeVisible();
    await page.getByText("Usage and cost · recorded execution", { exact: true }).click();
    await expect(page.locator(".maintenance-measurement-note")).toContainText(
      "0 new model calls",
    );
    await expect(page.locator(".maintenance-measurement-note")).toContainText(
      "16906",
    );
    await expect(page.locator(".maintenance-measurement-note")).toContainText(
      "Estimated cost: Unavailable",
    );
    await page
      .getByText("How these measurements are judged", { exact: true })
      .click();
    await expect(
      page.locator(".maintenance-reference-details").first(),
    ).toContainText("developer-reviewed");
    await expect(
      page.locator(".maintenance-reference-details").first(),
    ).toContainText("do not establish accuracy on unseen claims");
    await page.getByText("How these measurements are judged", { exact: true }).click();
    await page.getByText("Usage and cost · recorded execution", { exact: true }).click();
    const checked = page.getByRole("region", {
      name: "Source comparison for C-0911",
    });
    await expect(checked.locator(".maintenance-field-comparison")).toHaveCount(
      6,
    );
    await expect(
      checked.locator('.source-original-page[data-rendered="true"]').first(),
    ).toBeVisible();
    await checked.locator(".maintenance-citation").first().click();
    await expect(checked.locator(".maintenance-citation-quote")).toContainText(
      "Cited source · page",
    );
    await checked
      .getByRole("button", { name: "Extracted text", exact: true })
      .click();
    await expect(checked.locator(".maintenance-source-text")).not.toBeEmpty();
    await page
      .getByLabel("Training case", { exact: true })
      .selectOption("C-0916");
    await expect(
      page.getByRole("region", { name: "Source comparison for C-0916" }),
    ).toBeVisible();
    const a11y = await new AxeBuilder({ page })
      .include(".maintenance-workspace")
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(a11y.violations).toEqual([]);
    await page.locator(".maintenance-metrics").scrollIntoViewIfNeeded();
    await oneScreen();
    await capture("evaluate");
    await page
      .getByRole("button", { name: "Review release", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Activate in demo", exact: true })
      .click();
    await expect(page.locator(".maintenance-active-card h2")).toHaveText(
      "Evidence reviewed v3",
    );
    await oneScreen();
    await capture("releases");
    await expect(
      page.getByRole("button", { name: "Active in demo", exact: true }),
    ).toBeDisabled();
    await page.reload();
    await expect(page.locator(".maintenance-active-card h2")).toHaveText(
      "Evidence reviewed v3",
    );
    await expect(
      page.getByRole("button", {
        name: "Restore previous version",
        exact: true,
      }),
    ).toBeEnabled();
    await page
      .getByRole("navigation", { name: "Maintenance stages" })
      .getByRole("button", { name: /Flags/ })
      .click();
    await page
      .locator(".maintenance-report")
      .filter({ hasText: "C-0911" })
      .click();
    const activeComparison = page.getByRole("region", {
      name: "Source comparison for C-0911",
    });
    await expect(
      activeComparison.locator(".maintenance-comparison-title"),
    ).toContainText("Active in demo: Evidence reviewed v3");
    await expect(
      activeComparison.locator(".maintenance-amounts > div").nth(1),
    ).toContainText("S$780.00");
    await page
      .getByRole("navigation", { name: "Maintenance stages" })
      .getByRole("button", { name: /Releases/ })
      .click();
    await page
      .getByRole("button", { name: "Restore previous version", exact: true })
      .click();
    await expect(page.locator(".maintenance-active-card h2")).toHaveText(
      "Historical v1",
    );
    await page
      .getByRole("navigation", { name: "Maintenance stages" })
      .getByRole("button", { name: /Flags/ })
      .click();
    await page
      .locator(".maintenance-report")
      .filter({ hasText: "C-0911" })
      .click();
    const restoredComparison = page.getByRole("region", {
      name: "Source comparison for C-0911",
    });
    await expect(
      restoredComparison.locator(".maintenance-comparison-title"),
    ).toContainText("Active in demo: Historical v1");
    await expect(
      restoredComparison.locator(".maintenance-amounts > div").nth(1),
    ).toContainText("Not evaluated");
    await expect(
      restoredComparison.locator(".maintenance-fields"),
    ).toContainText("Not established");
    await expect(
      page.getByRole("button", { name: "Mark report verified" }),
    ).toBeEnabled();
    await page.getByRole("button", { name: "Mark report verified" }).click();
    await expect(page.locator(".maintenance-report.is-selected")).toContainText(
      "Verified",
    );
    await page
      .getByRole("button", { name: "Advanced tools", exact: true })
      .click();
    await expect(page.locator(".engineering-tile")).toHaveCount(10);
    await page
      .getByRole("navigation", { name: "Workspace", exact: true })
      .getByRole("button", { name: "Maintenance", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "AI maintenance", exact: true }),
    ).toBeVisible();
    await page
      .getByRole("navigation", { name: "Maintenance stages" })
      .getByRole("button", { name: /Improve/ })
      .click();
    await page
      .getByLabel("Candidate label", { exact: true })
      .fill("Edited instructions");
    await page.getByText("Additional extraction instructions · live evaluation", { exact: true }).click();
    await page
      .getByLabel("Additional extraction instructions", { exact: false })
      .fill("Use an additional source reading instruction.");
    await page
      .getByRole("button", { name: "Publish candidate", exact: true })
      .click();
    await expect(
      page.getByRole("radio", { name: /Recorded replay/ }),
    ).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Run recorded replay", exact: true }),
    ).toBeDisabled();
    await expect(page.locator(".maintenance-evaluation-result")).toHaveCount(0);
    await page.getByRole("button", { name: "Switch to dark mode" }).click();
    await page.setViewportSize({ width: 375, height: 812 });
    for (const name of [/Flags/, /Improve/, /Evaluate/, /Releases/]) {
      await page
        .getByRole("navigation", { name: "Maintenance stages" })
        .getByRole("button", { name })
        .click();
      const layout = await page
        .locator(".maintenance-workspace")
        .evaluate((element) => {
          const bounds = element.getBoundingClientRect();
          return {
            client: element.clientWidth,
            scroll: element.scrollWidth,
            overflow: Array.from(element.querySelectorAll("*"))
              .map((child) => ({
                cls: child.className,
                right: child.getBoundingClientRect().right,
                width: child.getBoundingClientRect().width,
              }))
              .filter(
                (child) => child.right > bounds.left + element.clientWidth + 1,
              )
              .slice(0, 12),
          };
        });
      expect(layout.scroll, JSON.stringify(layout)).toBeLessThanOrEqual(
        layout.client,
      );
    }
    const mobile = await new AxeBuilder({ page })
      .include(".maintenance-workspace")
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(mobile.violations).toEqual([]);
    await page.getByRole("button", { name: "Reset demo", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "Seed 3 demo reports" }),
    ).toBeVisible();
    const after = await (
      await page.request.get(fixture.url + "api/poc/maintenance")
    ).json();
    expect(after.release.active_version).toBe("historical-azure-v1");
    expect(after.flags).toEqual([]);
    expect(after.candidates).toHaveLength(2);
    expect(after.evaluations).toHaveLength(1);
    expect(errors).toEqual([]);
  } finally {
    if (server.exitCode === null && server.signalCode === null) {
      const exited = once(server, "exit");
      server.kill("SIGTERM");
      await exited;
    }
  }
});
