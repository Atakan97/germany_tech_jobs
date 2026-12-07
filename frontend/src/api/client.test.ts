import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  analyzeTopMatches,
  createProfile,
  deleteProfile,
  getJobAnalysis,
  getJobDetail,
  getJobMatches,
  getProfile,
  requestJobAnalysis,
  saveProfile,
  searchJobs,
} from "./client";
import {
  completedAnalysis,
  draftProfileRecord,
  firstJob,
  firstPage,
  jobMatchPage,
  pendingAnalysis,
  testProfileId,
} from "../test/fixtures";
import { defaultJobSearchFilters } from "../searchFilters";

const signal = () => new AbortController().signal;

function requestedUrl(fetchMock: { mock: { calls: unknown[][] } }) {
  return new URL(String(fetchMock.mock.calls[0][0]), "http://localhost");
}

describe("API client", () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("sends only the default publication period and offset when no filter is chosen", async () => {
    fetchMock.mockResolvedValue(Response.json(firstPage));
    await searchJobs(defaultJobSearchFilters, 0, signal());
    const url = requestedUrl(fetchMock);
    expect(url.pathname).toBe("/api/jobs/search");
    expect(url.searchParams.get("posted_within_days")).toBe("7");
    expect(url.searchParams.get("offset")).toBe("0");
    expect(url.searchParams.has("keywords")).toBe(false);
    expect(url.searchParams.has("location")).toBe(false);
    expect(url.searchParams.has("remote_only")).toBe(false);
    expect(url.searchParams.has("seniority")).toBe(false);
  });

  it("sends every chosen filter and the page offset", async () => {
    fetchMock.mockResolvedValue(Response.json(firstPage));
    await searchJobs(
      {
        keywords: "  python, docker ",
        location: "Berlin",
        remoteOnly: true,
        seniority: "junior",
        postedWithinDays: 3,
      },
      20,
      signal(),
    );
    const url = requestedUrl(fetchMock);
    expect(url.searchParams.get("keywords")).toBe("python, docker");
    expect(url.searchParams.get("location")).toBe("Berlin");
    expect(url.searchParams.get("remote_only")).toBe("true");
    expect(url.searchParams.get("seniority")).toBe("junior");
    expect(url.searchParams.get("posted_within_days")).toBe("3");
    expect(url.searchParams.get("offset")).toBe("20");
  });

  it("rejects malformed data instead of returning an empty successful list", async () => {
    fetchMock.mockResolvedValue(Response.json({ jobs: [] }));
    await expect(
      searchJobs(defaultJobSearchFilters, 0, signal()),
    ).rejects.toThrow("The job list could not be read");
  });

  it("keeps an actual empty page valid", async () => {
    const emptyPage = { items: [], total_count: 0, next_offset: null };
    fetchMock.mockResolvedValue(Response.json(emptyPage));
    await expect(
      searchJobs(defaultJobSearchFilters, 0, signal()),
    ).resolves.toEqual(emptyPage);
  });

  it("surfaces the server error instead of hiding a 503 as an empty page", async () => {
    fetchMock.mockResolvedValue(
      Response.json({ detail: "DynamoDB is unavailable." }, { status: 503 }),
    );
    await expect(
      searchJobs(defaultJobSearchFilters, 0, signal()),
    ).rejects.toThrow("DynamoDB is unavailable.");
  });

  it("rejects HTML from a missing or incorrect API proxy", async () => {
    fetchMock.mockResolvedValue(
      new Response("<html>Wrong server</html>", {
        headers: { "content-type": "text/html" },
      }),
    );
    await expect(
      searchJobs(defaultJobSearchFilters, 0, signal()),
    ).rejects.toThrow("unreadable response");
  });

  it("rejects details belonging to another role", async () => {
    fetchMock.mockResolvedValue(Response.json(firstJob));
    await expect(getJobDetail("different-role", signal())).rejects.toThrow(
      "role details could not be read",
    );
  });

  it("rejects a completed state without its actual analysis", async () => {
    const response = completedAnalysis("first");
    response.result = null;
    fetchMock.mockResolvedValue(Response.json(response));
    await expect(getJobAnalysis("first", signal())).rejects.toThrow(
      "analysis could not be read",
    );
  });

  it("only requests an explicit failed retry when asked", async () => {
    fetchMock.mockImplementation(async () =>
      Response.json(pendingAnalysis("first"), { status: 202 }),
    );
    await requestJobAnalysis("first", false, signal());
    await requestJobAnalysis("first", true, signal());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/jobs/first/analysis");
    expect(fetchMock.mock.calls[1][0]).toBe(
      "/api/jobs/first/analysis?retry_failed=true",
    );
    expect(fetchMock.mock.calls[0][1]?.method).toBe("POST");
  });

  it("rejects an invalid experience range before it reaches the result view", async () => {
    const response = completedAnalysis("first");
    if (response.result?.analysis === null || response.result === null) {
      throw new Error("The completed fixture needs an analysis.");
    }
    response.result.analysis.experience = {
      min_years: null,
      max_years: null,
      evidence: "No experience required.",
    };
    fetchMock.mockResolvedValue(Response.json(response));
    await expect(getJobAnalysis("first", signal())).rejects.toThrow(
      "analysis could not be read",
    );
  });

  it("keeps an error readable even when the server sends an empty detail", async () => {
    fetchMock.mockResolvedValue(Response.json({ detail: [] }, { status: 503 }));
    await expect(
      searchJobs(defaultJobSearchFilters, 0, signal()),
    ).rejects.toThrow("HTTP 503");
  });

  it("uploads a CV file with consent and validates the returned profile record", async () => {
    fetchMock.mockResolvedValue(
      Response.json(draftProfileRecord, { status: 201 }),
    );
    const cvFile = new File(["%PDF-1.4"], "cv.pdf", {
      type: "application/pdf",
    });
    const record = await createProfile(cvFile, true);
    expect(record.profile_id).toBe(testProfileId);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/profiles");
    expect(fetchMock.mock.calls[0][1]?.method).toBe("POST");
    const body = fetchMock.mock.calls[0][1]?.body as FormData;
    expect(body.get("consent_to_cloudflare")).toBe("true");
    expect(body.get("cv_file")).toBeInstanceOf(File);
  });

  it("loads, saves and deletes a profile while checking the profile ID", async () => {
    fetchMock.mockResolvedValueOnce(Response.json(draftProfileRecord));
    const loaded = await getProfile(testProfileId, signal());
    expect(loaded.status).toBe("draft");

    fetchMock.mockResolvedValueOnce(
      Response.json({ ...draftProfileRecord, status: "confirmed" }),
    );
    const saved = await saveProfile(testProfileId, draftProfileRecord.profile);
    expect(saved.status).toBe("confirmed");

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(deleteProfile(testProfileId)).resolves.toBeUndefined();
  });

  it("asks for the matching roles of a profile with the period and the page offset", async () => {
    fetchMock.mockResolvedValue(Response.json(jobMatchPage));
    const page = await getJobMatches(testProfileId, 3, 20, signal());
    expect(page.items[0].match.score).toBe(92);
    const url = requestedUrl(fetchMock);
    expect(url.pathname).toBe(`/api/profiles/${testProfileId}/matches`);
    expect(url.searchParams.get("posted_within_days")).toBe("3");
    expect(url.searchParams.get("offset")).toBe("20");
  });

  it("rejects a match with a score above 100", async () => {
    const brokenPage = structuredClone(jobMatchPage);
    brokenPage.items[0].match.score = 101;
    fetchMock.mockResolvedValue(Response.json(brokenPage));
    await expect(getJobMatches(testProfileId, 7, 0, signal())).rejects.toThrow(
      "matching roles could not be read",
    );
  });

  it("shows the server message when the profile is not confirmed yet", async () => {
    fetchMock.mockResolvedValue(
      Response.json(
        { detail: "Review and save your profile before matching roles." },
        { status: 409 },
      ),
    );
    await expect(getJobMatches(testProfileId, 7, 0, signal())).rejects.toThrow(
      "Review and save your profile",
    );
  });

  it("queues top unanalyzed matches for AI analysis and validates the response", async () => {
    fetchMock.mockResolvedValue(
      Response.json(
        { ...jobMatchPage, queued_count: 1, pending_count: 1 },
        { status: 202 },
      ),
    );
    const response = await analyzeTopMatches(testProfileId, 7, 20);
    expect(response.queued_count).toBe(1);
    expect(response.pending_count).toBe(1);
    const url = requestedUrl(fetchMock);
    expect(url.pathname).toBe(`/api/profiles/${testProfileId}/matches/analyze`);
    expect(fetchMock.mock.calls[0][1]?.method).toBe("POST");
  });
});
