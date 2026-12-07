import { z } from "zod";
import type { JobSearchFilters } from "../searchFilters";
import {
  analysisResponseSchema,
  jobDetailSchema,
  jobMatchAnalyzePageSchema,
  jobMatchPageSchema,
  jobSearchPageSchema,
  profileRecordSchema,
  type AnalysisResponse,
  type CandidateProfile,
  type JobDetail,
  type JobMatchAnalyzePage,
  type JobMatchPage,
  type JobSearchPage,
  type ProfileRecord,
} from "./contracts";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(
  /\/$/,
  "",
);
const errorResponseSchema = z.object({
  detail: z.union([
    z.string().trim().min(1),
    z.array(z.object({ msg: z.string().trim().min(1) })).min(1),
  ]),
});

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson(
  path: string,
  options: RequestInit,
): Promise<unknown> {
  const response = await fetch(API_BASE_URL + path, options);
  // "204 No Content" is a successful answer without a body, for example after a delete.
  if (response.status === 204) return null;
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new ApiError(
      "The job service returned an unreadable response. Please try again.",
      response.status,
    );
  }
  const payload: unknown = await response.json();
  if (!response.ok) {
    const parsedError = errorResponseSchema.safeParse(payload);
    if (!parsedError.success) {
      throw new ApiError(
        `The job service could not complete the request (HTTP ${response.status}).`,
        response.status,
      );
    }
    const detail = parsedError.data.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail.map((item) => item.msg).join("; ");
    throw new ApiError(message, response.status);
  }
  return payload;
}

export async function searchJobs(
  filters: JobSearchFilters,
  offset: number,
  signal: AbortSignal,
): Promise<JobSearchPage> {
  const parameters = new URLSearchParams({
    limit: "20",
    offset: String(offset),
    posted_within_days: String(filters.postedWithinDays),
  });
  // Empty filters are not sent, so the server only sees the filters the user chose.
  const keywords = filters.keywords.trim();
  const location = filters.location.trim();
  if (keywords !== "") parameters.set("keywords", keywords);
  if (location !== "") parameters.set("location", location);
  if (filters.remoteOnly) parameters.set("remote_only", "true");
  if (filters.seniority !== "any")
    parameters.set("seniority", filters.seniority);

  const payload = await requestJson(`/jobs/search?${parameters}`, { signal });
  const parsed = jobSearchPageSchema.safeParse(payload);
  if (!parsed.success)
    throw new ApiError(
      "The job list could not be read. Please refresh the roles.",
      200,
    );
  return parsed.data;
}

export async function getJobDetail(
  jobKey: string,
  signal: AbortSignal,
): Promise<JobDetail> {
  const payload = await requestJson(`/jobs/${encodeURIComponent(jobKey)}`, {
    signal,
  });
  const parsed = jobDetailSchema.safeParse(payload);
  if (!parsed.success || parsed.data.dedupe_key !== jobKey) {
    throw new ApiError(
      "The role details could not be read. Please refresh this role.",
      200,
    );
  }
  return parsed.data;
}

export async function getJobAnalysis(
  jobKey: string,
  signal: AbortSignal,
): Promise<AnalysisResponse> {
  const payload = await requestJson(
    `/jobs/${encodeURIComponent(jobKey)}/analysis`,
    { signal },
  );
  const parsed = analysisResponseSchema.safeParse(payload);
  if (!parsed.success || parsed.data.job_key !== jobKey) {
    throw new ApiError(
      "The analysis could not be read. Please refresh its status.",
      200,
    );
  }
  return parsed.data;
}

export async function requestJobAnalysis(
  jobKey: string,
  retryFailed: boolean,
  signal: AbortSignal,
): Promise<AnalysisResponse> {
  const parameters = retryFailed ? "?retry_failed=true" : "";
  const payload = await requestJson(
    `/jobs/${encodeURIComponent(jobKey)}/analysis${parameters}`,
    {
      method: "POST",
      signal,
    },
  );
  const parsed = analysisResponseSchema.safeParse(payload);
  if (!parsed.success || parsed.data.job_key !== jobKey) {
    throw new ApiError(
      "The request could not be confirmed. Refresh the analysis status before trying again.",
      200,
    );
  }
  return parsed.data;
}

function readProfileRecord(
  payload: unknown,
  expectedProfileId?: string,
): ProfileRecord {
  const parsed = profileRecordSchema.safeParse(payload);
  if (
    !parsed.success ||
    (expectedProfileId !== undefined &&
      parsed.data.profile_id !== expectedProfileId)
  ) {
    throw new ApiError("The profile could not be read. Please try again.", 200);
  }
  return parsed.data;
}

// The server reads the CV, hides personal data and asks the AI for a draft profile.
// This can take about a minute.
export async function createProfile(
  cvFile: File,
  consentToCloudflare: boolean,
): Promise<ProfileRecord> {
  const form = new FormData();
  form.set("cv_file", cvFile);
  form.set("consent_to_cloudflare", String(consentToCloudflare));
  const payload = await requestJson("/profiles", {
    method: "POST",
    body: form,
  });
  return readProfileRecord(payload);
}

export async function getProfile(
  profileId: string,
  signal: AbortSignal,
): Promise<ProfileRecord> {
  const payload = await requestJson(
    `/profiles/${encodeURIComponent(profileId)}`,
    { signal },
  );
  return readProfileRecord(payload, profileId);
}

export async function saveProfile(
  profileId: string,
  profile: CandidateProfile,
): Promise<ProfileRecord> {
  const payload = await requestJson(
    `/profiles/${encodeURIComponent(profileId)}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
    },
  );
  return readProfileRecord(payload, profileId);
}

export async function deleteProfile(profileId: string): Promise<void> {
  await requestJson(`/profiles/${encodeURIComponent(profileId)}`, {
    method: "DELETE",
  });
}

// The server scores the saved jobs for the confirmed profile. The best match comes first.
export async function getJobMatches(
  profileId: string,
  postedWithinDays: number,
  offset: number,
  signal: AbortSignal,
  limit = 20,
): Promise<JobMatchPage> {
  const parameters = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
    posted_within_days: String(postedWithinDays),
  });
  const payload = await requestJson(
    `/profiles/${encodeURIComponent(profileId)}/matches?${parameters}`,
    { signal },
  );
  const parsed = jobMatchPageSchema.safeParse(payload);
  if (!parsed.success)
    throw new ApiError(
      "The matching roles could not be read. Please try again.",
      200,
    );
  return parsed.data;
}

// Queues the top unanalyzed matches for AI analysis and returns the updated match list.
export async function analyzeTopMatches(
  profileId: string,
  postedWithinDays: number,
  limit = 20,
): Promise<JobMatchAnalyzePage> {
  const parameters = new URLSearchParams({
    limit: String(limit),
    offset: "0",
    posted_within_days: String(postedWithinDays),
  });
  const payload = await requestJson(
    `/profiles/${encodeURIComponent(profileId)}/matches/analyze?${parameters}`,
    { method: "POST" },
  );
  const parsed = jobMatchAnalyzePageSchema.safeParse(payload);
  if (!parsed.success)
    throw new ApiError(
      "The analysis queue could not be updated. Please try again.",
      200,
    );
  return parsed.data;
}
