import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { AnalysisResponse } from "./api/contracts";
import { storeProfileId } from "./profileStorage";
import {
  completedAnalysis,
  confirmedProfileRecord,
  draftProfileRecord,
  emptyAnalysis,
  failedAnalysis,
  firstJob,
  firstPage,
  jobMatchPage,
  pendingAnalysis,
  secondJob,
  testProfileId,
} from "./test/fixtures";

describe("job search workspace", () => {
  const fetchMock = vi.fn<typeof fetch>();
  let firstAnalysis: AnalysisResponse;

  beforeEach(() => {
    firstAnalysis = emptyAnalysis("first");
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (input, options) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/jobs/search") return Response.json(firstPage);
      if (url.pathname === "/api/jobs/first") return Response.json(firstJob);
      if (url.pathname === "/api/jobs/second") return Response.json(secondJob);
      if (url.pathname === "/api/jobs/first/analysis") {
        if (options?.method === "POST")
          firstAnalysis = pendingAnalysis("first");
        return Response.json(firstAnalysis);
      }
      if (url.pathname === "/api/jobs/second/analysis")
        return Response.json(completedAnalysis("second"));
      throw new Error(`Unexpected test request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  it("loads roles and details without making any automatic analysis request", async () => {
    render(<App />);
    expect(
      await screen.findByRole("heading", {
        level: 2,
        name: "Junior Software Engineer",
      }),
    ).toBeVisible();
    expect(screen.getByText("EUR 48,000 – 62,000")).toBeVisible();
    expect(
      screen.getByRole("link", { name: "View source posting" }),
    ).toHaveAttribute("href", firstJob.job_link);
    expect(
      fetchMock.mock.calls.every((call) => call[1]?.method !== "POST"),
    ).toBe(true);
  });

  it("starts in manual search mode and offers a CV match mode", async () => {
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    expect(screen.getByRole("tab", { name: "Manual search" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "CV match" })).toHaveAttribute(
      "aria-selected",
      "false",
    );
  });

  it("requires a valid CV file and Cloudflare consent before uploading, then lets the user review, save and delete the profile", async () => {
    let currentProfile = { ...draftProfileRecord };
    const defaultFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, options) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/profiles" && options?.method === "POST") {
        return Response.json(currentProfile, { status: 201 });
      }
      if (url.pathname === `/api/profiles/${testProfileId}/matches`) {
        return Response.json(jobMatchPage);
      }
      if (url.pathname === `/api/profiles/${testProfileId}`) {
        if (options?.method === "PUT") {
          const updatedProfile = JSON.parse(String(options.body));
          currentProfile = {
            ...currentProfile,
            status: "confirmed",
            updated_at: "2026-10-21T10:05:00+00:00",
            profile: updatedProfile,
          };
          return Response.json(currentProfile);
        }
        if (options?.method === "DELETE") {
          return new Response(null, { status: 204 });
        }
      }
      return defaultFetch(input, options);
    });

    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    await user.click(screen.getByRole("tab", { name: "CV match" }));

    expect(
      screen.getByRole("heading", { name: "Start with your CV." }),
    ).toBeVisible();
    const analyzeButton = screen.getByRole("button", {
      name: "Analyze my CV",
    });
    expect(analyzeButton).toBeDisabled();

    const fileInput = screen.getByLabelText(
      "CV file (PDF or DOCX, up to 5 MB)",
    );
    const cvFile = new File(["%PDF-1.4 sample"], "resume.pdf", {
      type: "application/pdf",
    });
    await user.upload(fileInput, cvFile);
    expect(analyzeButton).toBeDisabled();

    await user.click(
      screen.getByRole("checkbox", {
        name: "I agree to send the masked text of my CV to Cloudflare Workers AI.",
      }),
    );
    expect(analyzeButton).toBeEnabled();

    await user.click(analyzeButton);
    expect(
      await screen.findByRole("heading", { name: "Check what the AI found." }),
    ).toBeVisible();
    expect(
      screen.getByText(
        "Replaced with placeholders before the analysis: 1 e-mail address, 1 phone number.",
      ),
    ).toBeVisible();
    // A draft profile is not matched. The roles are only listed after the user saved the profile.
    const isMatchRequest = (call: Parameters<typeof fetch>) =>
      String(call[0]).includes("/matches");
    expect(fetchMock.mock.calls.some(isMatchRequest)).toBe(false);

    await user.click(screen.getByRole("button", { name: "Remove PostgreSQL" }));
    await user.type(
      screen.getByRole("textbox", { name: "Add a skill" }),
      "Docker",
    );
    await user.click(screen.getByRole("button", { name: "Add skill" }));
    await user.click(screen.getByRole("button", { name: "Save profile" }));

    expect(
      await screen.findByRole("heading", { name: "Your CV profile." }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Remove Docker" })).toBeVisible();
    expect(
      await screen.findByRole("heading", { level: 3, name: secondJob.title }),
    ).toBeVisible();
    expect(fetchMock.mock.calls.some(isMatchRequest)).toBe(true);

    await user.click(screen.getByRole("button", { name: "Delete my CV data" }));
    await user.click(screen.getByRole("button", { name: "Yes, delete" }));
    expect(
      await screen.findByRole("heading", { name: "Start with your CV." }),
    ).toBeVisible();
  });

  it("lists the roles that match a saved profile and loads them again for another period", async () => {
    storeProfileId(testProfileId);
    const defaultFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, options) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === `/api/profiles/${testProfileId}`) {
        return Response.json(confirmedProfileRecord);
      }
      if (url.pathname === `/api/profiles/${testProfileId}/matches`) {
        const isOneDay = url.searchParams.get("posted_within_days") === "1";
        return Response.json(
          isOneDay
            ? {
                items: [jobMatchPage.items[1]],
                total_count: 1,
                next_offset: null,
              }
            : jobMatchPage,
        );
      }
      return defaultFetch(input, options);
    });

    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    await user.click(screen.getByRole("tab", { name: "CV match" }));

    const strongRole = await screen.findByRole("heading", {
      level: 3,
      name: secondJob.title,
    });
    const strongCard = strongRole.closest("li")!;
    // An analyzed score is exact: it has no "~" and no "estimated" note.
    expect(within(strongCard).getByText("92%")).toBeVisible();
    expect(within(strongCard).getByText("Strong")).toBeVisible();
    expect(within(strongCard).getByText("Python")).toBeVisible();

    const estimatedRole = screen.getByRole("heading", {
      level: 3,
      name: firstJob.title,
    });
    const estimatedCard = estimatedRole.closest("li")!;
    expect(within(estimatedCard).getByText("~57%")).toBeVisible();
    expect(within(estimatedCard).getByText("Medium (estimated)")).toBeVisible();
    expect(within(estimatedCard).getByText("Kubernetes")).toBeVisible();
    expect(
      within(estimatedCard).getByText(
        "You only want remote roles, but this role does not say it is remote.",
      ),
    ).toBeVisible();

    await user.click(within(estimatedCard).getByText("Why this score?"));
    expect(
      within(estimatedCard).getByText("Skills in the posting text"),
    ).toBeVisible();
    expect(within(estimatedCard).getByText("30 of 60 points")).toBeVisible();

    await user.selectOptions(
      screen.getByRole("combobox", { name: "Published" }),
      "1",
    );
    await waitFor(() =>
      expect(
        screen.queryByRole("heading", { level: 3, name: secondJob.title }),
      ).not.toBeInTheDocument(),
    );
    expect(
      screen.getByRole("heading", { level: 3, name: firstJob.title }),
    ).toBeVisible();
  });

  it("queues top unanalyzed matches on click, polls while pending, and updates to the exact score", async () => {
    storeProfileId(testProfileId);
    let currentMatches = structuredClone(jobMatchPage);
    const defaultFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, options) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === `/api/profiles/${testProfileId}`) {
        return Response.json(confirmedProfileRecord);
      }
      if (url.pathname === `/api/profiles/${testProfileId}/matches`) {
        return Response.json(currentMatches);
      }
      if (
        url.pathname === `/api/profiles/${testProfileId}/matches/analyze` &&
        options?.method === "POST"
      ) {
        currentMatches.items[1].job.analysis_status = "pending";
        return Response.json(
          { ...currentMatches, queued_count: 1, pending_count: 1 },
          { status: 202 },
        );
      }
      return defaultFetch(input, options);
    });

    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    await user.click(screen.getByRole("tab", { name: "CV match" }));

    const analyzeTopButton = await screen.findByRole("button", {
      name: "Analyze top 1 match",
    });
    vi.useFakeTimers();
    fireEvent.click(analyzeTopButton);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByText(/Queued 1 top role for AI analysis/)).toBeVisible();

    // Simulate the worker finishing the analysis and producing a higher exact score.
    currentMatches = {
      ...currentMatches,
      items: [
        {
          job: { ...firstJob, analysis_status: "completed" },
          match: {
            ...currentMatches.items[1].match,
            score: 96,
            label: "strong",
            score_kind: "analyzed",
          },
        },
        currentMatches.items[0],
      ],
    };

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(screen.getByText("96%")).toBeVisible();
    expect(screen.queryByText("~57%")).not.toBeInTheDocument();
  });

  it("keeps the manual search when the user returns from CV match", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    await user.type(
      screen.getByRole("textbox", { name: "Keywords" }),
      "python",
    );
    const requestsBeforeSwitching = fetchMock.mock.calls.length;
    await user.click(screen.getByRole("tab", { name: "CV match" }));
    await user.click(screen.getByRole("tab", { name: "Manual search" }));
    expect(screen.getByRole("textbox", { name: "Keywords" })).toHaveValue(
      "python",
    );
    expect(
      await screen.findByRole("heading", { level: 3, name: secondJob.title }),
    ).toBeVisible();
    // Switching the mode is not a new search, so the list is not loaded again.
    const searchRequestsAfterSwitching = fetchMock.mock.calls
      .slice(requestsBeforeSwitching)
      .filter(
        (call) =>
          new URL(String(call[0]), "http://localhost").pathname ===
          "/api/jobs/search",
      );
    expect(searchRequestsAfterSwitching).toHaveLength(0);
  });

  it("changes the mode with the arrow keys", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    screen.getByRole("tab", { name: "Manual search" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "CV match" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "CV match" })).toHaveFocus();
  });

  it("sends the filters to the server only after the user presses Search", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    const searchRequestCount = () =>
      fetchMock.mock.calls.filter(
        (call) =>
          new URL(String(call[0]), "http://localhost").pathname ===
          "/api/jobs/search",
      ).length;
    const requestsBeforeTyping = searchRequestCount();

    await user.type(
      screen.getByRole("textbox", { name: "Keywords" }),
      "python, docker",
    );
    await user.type(
      screen.getByRole("textbox", { name: "Location" }),
      "Berlin",
    );
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Level" }),
      "junior",
    );
    await user.click(screen.getByRole("checkbox", { name: "Remote only" }));
    expect(searchRequestCount()).toBe(requestsBeforeTyping);

    await user.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() =>
      expect(searchRequestCount()).toBe(requestsBeforeTyping + 1),
    );
    const lastCall = fetchMock.mock.calls
      .filter(
        (call) =>
          new URL(String(call[0]), "http://localhost").pathname ===
          "/api/jobs/search",
      )
      .at(-1)!;
    const url = new URL(String(lastCall[0]), "http://localhost");
    expect(url.searchParams.get("keywords")).toBe("python, docker");
    expect(url.searchParams.get("location")).toBe("Berlin");
    expect(url.searchParams.get("seniority")).toBe("junior");
    expect(url.searchParams.get("remote_only")).toBe("true");
    expect(url.searchParams.get("offset")).toBe("0");
  });

  it("clears the form and searches again with the default filters", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    const keywordsBox = screen.getByRole("textbox", { name: "Keywords" });
    await user.type(keywordsBox, "python");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(keywordsBox).toHaveValue("");
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    const lastCall = fetchMock.mock.calls
      .filter(
        (call) =>
          new URL(String(call[0]), "http://localhost").pathname ===
          "/api/jobs/search",
      )
      .at(-1)!;
    const url = new URL(String(lastCall[0]), "http://localhost");
    expect(url.searchParams.has("keywords")).toBe(false);
  });

  it("loads the roles again when the user clears filters that were never changed", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(
      await screen.findByRole("heading", { level: 3, name: secondJob.title }),
    ).toBeVisible();
  });

  it("filters the loaded roles by analysis status without asking the server", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    const sidebar = screen.getByRole("complementary", {
      name: "Job opportunities",
    });
    const requestsBeforeFiltering = fetchMock.mock.calls.length;
    // secondJob is the only completed analysis in the fixtures.
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Analysis" }),
      "completed",
    );
    expect(
      within(sidebar).queryByRole("heading", { name: firstJob.title }),
    ).not.toBeInTheDocument();
    expect(
      within(sidebar).getByRole("heading", { name: secondJob.title }),
    ).toBeVisible();
    expect(
      fetchMock.mock.calls.slice(requestsBeforeFiltering).every((call) => {
        const path = new URL(String(call[0]), "http://localhost").pathname;
        return path !== "/api/jobs/search";
      }),
    ).toBe(true);
  });

  it("requests a new publication period from the first page and clears the selected role", async () => {
    const defaultFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, options) => {
      const url = new URL(String(input), "http://localhost");
      if (
        url.pathname === "/api/jobs/search" &&
        url.searchParams.get("posted_within_days") === "1"
      )
        return Response.json({
          items: [secondJob],
          total_count: 1,
          next_offset: null,
        });
      return defaultFetch(input, options);
    });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    const period = screen.getByRole("combobox", { name: "Published" });
    expect(period).toHaveValue("7");
    expect(within(period).getAllByRole("option")).toHaveLength(3);
    await user.selectOptions(period, "1");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await screen.findByRole("heading", { level: 2, name: secondJob.title });
    expect(
      screen.queryByRole("heading", { level: 3, name: firstJob.title }),
    ).not.toBeInTheDocument();
    const requests = fetchMock.mock.calls.map(
      (call) => new URL(String(call[0]), "http://localhost"),
    );
    expect(
      requests.some(
        (url) =>
          url.pathname === "/api/jobs/search" &&
          url.searchParams.get("posted_within_days") === "1" &&
          url.searchParams.get("offset") === "0",
      ),
    ).toBe(true);
  });

  it("shows the unavailable source state instead of linking to a known 404", async () => {
    const defaultFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, options) => {
      if (
        new URL(String(input), "http://localhost").pathname ===
        "/api/jobs/first"
      )
        return Response.json({
          ...firstJob,
          source_link_status: "unavailable",
        });
      return defaultFetch(input, options);
    });
    render(<App />);
    expect(
      await screen.findByText("Kaynak bağlantısı kullanılamıyor"),
    ).toBeVisible();
    expect(
      screen.queryByRole("link", { name: "View source posting" }),
    ).not.toBeInTheDocument();
  });

  it("preserves loaded roles and retries when a later page fails", async () => {
    let nextPageFailed = true;
    const defaultFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, options) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/jobs/search") {
        if (url.searchParams.get("offset") === "0")
          return Response.json({
            items: [firstJob],
            total_count: 2,
            next_offset: 1,
          });
        if (nextPageFailed)
          return Response.json(
            { detail: "The next page is unavailable." },
            { status: 503 },
          );
        return Response.json({
          items: [firstJob, secondJob],
          total_count: 2,
          next_offset: null,
        });
      }
      return defaultFetch(input, options);
    });
    const user = userEvent.setup();
    render(<App />);
    await user.click(
      await screen.findByRole("button", { name: "Load more roles" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The next page is unavailable.",
    );
    expect(
      screen.getByRole("heading", { level: 2, name: firstJob.title }),
    ).toBeVisible();
    nextPageFailed = false;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByRole("heading", { level: 3, name: secondJob.title });
    expect(
      screen.getAllByRole("heading", { level: 3, name: firstJob.title }),
    ).toHaveLength(1);
  });

  it("shows a failed initial read and recovers after an explicit retry", async () => {
    fetchMock.mockResolvedValueOnce(
      Response.json({ detail: "Job storage is unavailable." }, { status: 503 }),
    );
    const user = userEvent.setup();
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Job storage is unavailable.",
    );
    expect(
      screen.queryByText("No roles match your search"),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", { level: 2, name: firstJob.title }),
    ).toBeVisible();
  });

  it("posts once on user action, polls pending work, then stops after completion", async () => {
    render(<App />);
    const analyzeButton = await screen.findByRole("button", {
      name: "Analyze this role",
    });
    await waitFor(() => expect(analyzeButton).toBeEnabled());
    vi.useFakeTimers();
    fireEvent.click(analyzeButton);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByText("Your analysis is in the queue.")).toBeVisible();
    expect(
      fetchMock.mock.calls.filter((call) => call[1]?.method === "POST"),
    ).toHaveLength(1);
    firstAnalysis = completedAnalysis("first");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(
      screen.getByRole("heading", { name: "Required skills" }),
    ).toBeVisible();
    const requestsAfterCompletion = fetchMock.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30000);
    });
    expect(fetchMock.mock.calls.length).toBe(requestsAfterCompletion);
  });

  it("shows completed results and lets the user open the original evidence", async () => {
    firstAnalysis = completedAnalysis("first");
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    await user.click(screen.getByRole("tab", { name: "AI analysis" }));
    const skills = await screen.findByRole("heading", {
      name: "Required skills",
    });
    expect(skills).toBeVisible();
    const python = screen.getByText("Python", { selector: "summary span" });
    await user.click(python);
    expect(python.closest("details")).toHaveAttribute("open");
    expect(
      screen.getAllByText("Python and PostgreSQL are required.")[0],
    ).toBeVisible();
    expect(screen.getByText("Hybrid")).toBeVisible();
    expect(screen.getByText("B2")).toBeVisible();
  });

  it("only retries a failed analysis after the user asks", async () => {
    firstAnalysis = failedAnalysis("first");
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    await user.click(screen.getByRole("tab", { name: "AI analysis" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Cloudflare connection failed.",
    );
    expect(
      fetchMock.mock.calls.every((call) => call[1]?.method !== "POST"),
    ).toBe(true);
    await user.click(screen.getByRole("button", { name: "Retry analysis" }));
    expect(
      fetchMock.mock.calls.some(
        (call) =>
          String(call[0]).endsWith("?retry_failed=true") &&
          call[1]?.method === "POST",
      ),
    ).toBe(true);
  });

  it("waits for the saved quota retry time without sending another analysis request", async () => {
    firstAnalysis = {
      ...pendingAnalysis("first"),
      retry_at: new Date(Date.now() + 60000).toISOString(),
      message: "The daily usage allowance is not available yet.",
    };
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: firstJob.title });
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("tab", { name: "AI analysis" }));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByText("Waiting for available capacity.")).toBeVisible();
    const callsBeforeWaiting = fetchMock.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30000);
    });
    expect(fetchMock.mock.calls).toHaveLength(callsBeforeWaiting);
    firstAnalysis = completedAnalysis("first");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30000);
    });
    expect(
      screen.getByRole("heading", { name: "Required skills" }),
    ).toBeVisible();
    expect(
      fetchMock.mock.calls.every((call) => call[1]?.method !== "POST"),
    ).toBe(true);
  });

  it("ignores late details from a role that is no longer selected", async () => {
    const defaultFetch = fetchMock.getMockImplementation()!;
    let finishFirstRequest: ((response: Response) => void) | undefined;
    let firstRequestSignal: AbortSignal | null | undefined;
    fetchMock.mockImplementation(async (input, options) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/jobs/first") {
        firstRequestSignal = options?.signal;
        return new Promise<Response>((resolve) => {
          finishFirstRequest = resolve;
        });
      }
      return defaultFetch(input, options);
    });
    const user = userEvent.setup();
    render(<App />);
    const secondTitle = await screen.findByRole("heading", {
      level: 3,
      name: secondJob.title,
    });
    await user.click(secondTitle);
    await screen.findByRole("heading", { level: 2, name: secondJob.title });
    expect(firstRequestSignal?.aborted).toBe(true);
    await act(async () => {
      if (finishFirstRequest === undefined)
        throw new Error("The first detail request did not start.");
      finishFirstRequest(Response.json(firstJob));
    });
    expect(
      screen.getByRole("heading", { level: 2, name: secondJob.title }),
    ).toBeVisible();
    expect(
      screen.queryByRole("heading", { level: 2, name: firstJob.title }),
    ).not.toBeInTheDocument();
  });
});
