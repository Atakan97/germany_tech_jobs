import { expect, test, type Page } from "@playwright/test";
import {
  completedAnalysis,
  confirmedProfileRecord,
  draftProfileRecord,
  emptyAnalysis,
  firstJob,
  firstPage,
  jobMatchPage,
  pendingAnalysis,
  secondJob,
  testProfileId,
} from "../src/test/fixtures";

async function serveExampleJobs(page: Page) {
  const publicationPeriods: string[] = [];
  const requests = {
    analysisPosts: 0,
    profileUploads: 0,
    profileSaves: 0,
    profileDeletes: 0,
    failListReads: false,
    sourceUnavailable: false,
  };
  let analysis = emptyAnalysis("first");
  let savedProfile = draftProfileRecord;
  await page.route(
    (url) => url.pathname.startsWith("/api/"),
    async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (path === "/api/jobs/search") {
        const period = new URL(request.url()).searchParams.get(
          "posted_within_days",
        );
        if (period !== null) publicationPeriods.push(period);
        if (requests.failListReads) {
          await route.fulfill({
            status: 503,
            json: { detail: "Job storage is unavailable." },
          });
        } else {
          await route.fulfill({
            json:
              period === "1"
                ? { items: [secondJob], total_count: 1, next_offset: null }
                : firstPage,
          });
        }
      } else if (path === "/api/jobs/first") {
        await route.fulfill({
          json: requests.sourceUnavailable
            ? { ...firstJob, source_link_status: "unavailable" }
            : firstJob,
        });
      } else if (path === "/api/jobs/second") {
        await route.fulfill({ json: secondJob });
      } else if (path === "/api/jobs/first/analysis") {
        if (request.method() === "POST") {
          requests.analysisPosts += 1;
          analysis = pendingAnalysis("first");
        }
        await route.fulfill({
          status:
            request.method() === "POST" && analysis.status === "pending"
              ? 202
              : 200,
          json: analysis,
        });
      } else if (path === "/api/jobs/second/analysis") {
        await route.fulfill({ json: completedAnalysis("second") });
      } else if (path === "/api/profiles" && request.method() === "POST") {
        requests.profileUploads += 1;
        savedProfile = draftProfileRecord;
        await route.fulfill({ status: 201, json: savedProfile });
      } else if (path === `/api/profiles/${testProfileId}`) {
        if (request.method() === "PUT") {
          requests.profileSaves += 1;
          savedProfile = confirmedProfileRecord;
          await route.fulfill({ json: savedProfile });
        } else if (request.method() === "DELETE") {
          requests.profileDeletes += 1;
          await route.fulfill({ status: 204 });
        } else {
          await route.fulfill({ json: savedProfile });
        }
      } else if (path === `/api/profiles/${testProfileId}/matches`) {
        await route.fulfill({ json: jobMatchPage });
      } else {
        throw new Error(
          `Unexpected browser test request: ${request.method()} ${path}`,
        );
      }
    },
  );
  return {
    requests,
    publicationPeriods,
    completeAnalysis() {
      analysis = completedAnalysis("first");
    },
  };
}

test("desktop user requests one analysis and opens the source evidence", async ({
  page,
}, testInfo) => {
  const api = await serveExampleJobs(page);
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { level: 2, name: firstJob.title }),
  ).toBeVisible();
  expect(api.requests.analysisPosts).toBe(0);
  await page.screenshot({
    path: testInfo.outputPath("desktop-overview.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Analyze this role" }).click();
  await expect(page.getByText("Your analysis is in the queue.")).toBeVisible();
  expect(api.requests.analysisPosts).toBe(1);
  api.completeAnalysis();
  await expect(
    page.getByRole("heading", { name: "Required skills" }),
  ).toBeVisible({ timeout: 10000 });
  await page.locator("summary").filter({ hasText: "Python" }).click();
  await expect(page.locator("details[open] blockquote")).toHaveText(
    "Python and PostgreSQL are required.",
  );
  await page.screenshot({
    path: testInfo.outputPath("desktop-analysis.png"),
    fullPage: true,
  });
  expect(api.requests.analysisPosts).toBe(1);
  expect(pageErrors).toEqual([]);
});

test("mobile user opens a role, reads analysis, and returns to the list", async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const api = await serveExampleJobs(page);
  await page.goto("/");
  const opportunities = page.getByRole("complementary", {
    name: "Job opportunities",
  });
  await expect(opportunities).toBeVisible();
  await page.getByRole("heading", { level: 3, name: secondJob.title }).click();
  await expect(opportunities).not.toBeVisible();
  await expect(
    page.getByRole("heading", { level: 2, name: secondJob.title }),
  ).toBeVisible();
  await page.getByRole("tab", { name: "AI analysis" }).click();
  await expect(
    page.getByRole("heading", { name: "Required skills" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: testInfo.outputPath("mobile-analysis.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 320, height: 720 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("button", { name: "All roles", exact: true }).click();
  await expect(opportunities).toBeVisible();
  // No fixture role has a failed analysis, so this filter hides every loaded role.
  await page.getByRole("combobox", { name: "Analysis" }).selectOption("failed");
  await expect(
    page.getByRole("heading", { name: "No loaded roles match" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).first().click();
  await expect(
    page.getByRole("heading", { level: 3, name: firstJob.title }),
  ).toBeVisible();
  expect(api.requests.analysisPosts).toBe(0);
});

test("a storage error is visible and can be retried", async ({ page }) => {
  const api = await serveExampleJobs(page);
  api.requests.failListReads = true;
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText(
    "Job storage is unavailable.",
  );
  await expect(page.getByText("No roles match your search")).toHaveCount(0);
  api.requests.failListReads = false;
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(
    page.getByRole("heading", { level: 2, name: firstJob.title }),
  ).toBeVisible();
});

test("publication periods refresh the list and missing source links are not opened", async ({
  page,
}, testInfo) => {
  const api = await serveExampleJobs(page);
  api.requests.sourceUnavailable = true;
  await page.goto("/");
  await expect(
    page.getByText("Kaynak bağlantısı kullanılamıyor"),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "View source posting" }),
  ).toHaveCount(0);
  await page.screenshot({
    path: testInfo.outputPath("source-unavailable.png"),
    fullPage: true,
  });
  const period = page.getByRole("combobox", { name: "Published" });
  const searchButton = page.getByRole("button", {
    name: "Search",
    exact: true,
  });
  await expect(period).toHaveValue("7");
  await period.selectOption("1");
  await searchButton.click();
  await expect(
    page.getByRole("heading", { level: 2, name: secondJob.title }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "View source posting" }),
  ).toHaveAttribute("href", secondJob.job_link);
  await period.selectOption("3");
  await searchButton.click();
  await expect(
    page.getByRole("heading", { level: 2, name: firstJob.title }),
  ).toBeVisible();
  await period.selectOption("7");
  await searchButton.click();
  await expect.poll(() => api.publicationPeriods.at(-1)).toBe("7");
  expect(api.publicationPeriods).toContain("1");
  expect(api.publicationPeriods).toContain("3");
  expect(api.requests.analysisPosts).toBe(0);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: testInfo.outputPath("publication-period-mobile.png"),
    fullPage: true,
  });
});

test("candidate uploads a CV, confirms the profile, views ranked matches, and deletes the profile", async ({
  page,
}, testInfo) => {
  const api = await serveExampleJobs(page);
  await page.goto("/");

  await page.getByRole("tab", { name: "CV match" }).click();
  await expect(
    page.getByRole("heading", { name: "Start with your CV." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "What happens to your CV" }),
  ).toBeVisible();

  const analyzeCvButton = page.getByRole("button", { name: "Analyze my CV" });
  await expect(analyzeCvButton).toBeDisabled();

  await page.getByLabel("CV file (PDF or DOCX, up to 5 MB)").setInputFiles({
    name: "cv.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4 sample cv"),
  });
  await page
    .getByLabel(
      "I agree to send the masked text of my CV to Cloudflare Workers AI.",
    )
    .check();
  await expect(analyzeCvButton).toBeEnabled();
  await analyzeCvButton.click();

  await expect(
    page.getByRole("heading", { name: "Check what the AI found." }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "Replaced with placeholders before the analysis: 1 e-mail address, 1 phone number.",
    ),
  ).toBeVisible();
  expect(api.requests.profileUploads).toBe(1);

  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(
    page.getByRole("heading", { name: "Matching roles" }),
  ).toBeVisible();
  await expect(page.getByText("92%")).toBeVisible();
  await expect(page.getByText("Strong", { exact: true })).toBeVisible();
  await expect(page.getByText("~57%")).toBeVisible();
  await expect(page.getByText("Medium (estimated)")).toBeVisible();
  expect(api.requests.profileSaves).toBe(1);

  await page.screenshot({
    path: testInfo.outputPath("cv-matches.png"),
    fullPage: true,
  });

  await page.getByRole("button", { name: "Delete my CV data" }).click();
  await page.getByRole("button", { name: "Yes, delete" }).click();
  await expect(
    page.getByRole("heading", { name: "Start with your CV." }),
  ).toBeVisible();
  expect(api.requests.profileDeletes).toBe(1);
});
