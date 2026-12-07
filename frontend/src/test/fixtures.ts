import type {
  AnalysisResponse,
  JobDetail,
  JobMatchPage,
  JobSearchPage,
  ProfileRecord,
} from "../api/contracts";

export const firstJob: JobDetail = {
  dedupe_key: "first",
  job_id: "test:first",
  source: "Arbeitnow",
  title: "Junior Software Engineer",
  company: "Nordlicht Labs",
  location: "Berlin, Germany",
  remote_guess: true,
  job_link: "https://example.com/first",
  source_link_status: "unchecked",
  source_link_checked_at: null,
  published_at: "2026-10-20T10:00:00+00:00",
  analysis_status: "not_requested",
  description:
    "Build thoughtful software with a small, collaborative team.\n\nRequirements\nPython and PostgreSQL are required. Docker is a plus.\nEnglish B2 is required. At least 1 year of professional experience.\nWe work in a hybrid setup in Berlin.",
  salary_min: 48000,
  salary_max: 62000,
  salary_currency: "EUR",
  contract_time: "full_time",
  category: "Software development",
  first_seen_at: "2026-10-21T08:00:00+00:00",
};

export const secondJob: JobDetail = {
  ...firstJob,
  dedupe_key: "second",
  job_id: "test:second",
  title: "Frontend Developer",
  company: "Studio Morgen",
  location: "Hamburg, Germany",
  job_link: "https://example.com/second",
  analysis_status: "completed",
};

export const firstPage: JobSearchPage = {
  items: [firstJob, secondJob],
  total_count: 2,
  next_offset: null,
};

export function emptyAnalysis(jobKey: string): AnalysisResponse {
  return {
    job_key: jobKey,
    status: "not_requested",
    requested_at: null,
    updated_at: null,
    retry_at: null,
    message: null,
    result: null,
  };
}

export function pendingAnalysis(jobKey: string): AnalysisResponse {
  return {
    ...emptyAnalysis(jobKey),
    status: "pending",
    requested_at: "2026-10-21T10:00:00+00:00",
    updated_at: "2026-10-21T10:00:00+00:00",
    message: "Waiting for the analysis worker.",
  };
}

export function completedAnalysis(jobKey: string): AnalysisResponse {
  return {
    ...emptyAnalysis(jobKey),
    status: "completed",
    requested_at: "2026-10-21T10:00:00+00:00",
    updated_at: "2026-10-21T10:00:03+00:00",
    result: {
      status: "completed",
      model: "@cf/openai/gpt-oss-120b",
      prompt_version: "test",
      source_hash: "a".repeat(64),
      attempts: 1,
      elapsed_seconds: 3.2,
      prompt_tokens: 500,
      output_tokens: 150,
      errors: [],
      analysis: {
        required_skills: [
          { name: "Python", evidence: "Python and PostgreSQL are required." },
          {
            name: "PostgreSQL",
            evidence: "Python and PostgreSQL are required.",
          },
        ],
        preferred_skills: [{ name: "Docker", evidence: "Docker is a plus." }],
        skill_groups: [],
        languages: [
          {
            language: "English",
            requirement: "required",
            level: "B2",
            evidence: "English B2 is required.",
          },
        ],
        experience: {
          min_years: 1,
          max_years: null,
          evidence: "At least 1 year of professional experience.",
        },
        remote: {
          mode: "hybrid",
          locations: [],
          evidence: "We work in a hybrid setup in Berlin.",
        },
        seniority: { level: "junior", evidence: "Junior Software Engineer" },
      },
    },
  };
}

export const testProfileId = "a".repeat(32);

export const draftProfileRecord: ProfileRecord = {
  profile_id: testProfileId,
  status: "draft",
  created_at: "2026-10-21T10:00:00+00:00",
  updated_at: "2026-10-21T10:00:00+00:00",
  expires_at: "2026-11-20T10:00:00+00:00",
  masking: {
    emails: 1,
    phone_numbers: 1,
    links: 0,
  },
  profile: {
    skills: [
      { name: "Python", evidence: "Built backend services with Python." },
      { name: "PostgreSQL", evidence: "Designed PostgreSQL schemas." },
    ],
    languages: [{ language: "English", level: "C1", evidence: "English C1" }],
    years_of_experience: 2,
    seniority: "junior",
    preferred_locations: ["Berlin"],
    remote_only: false,
  },
};

export const confirmedProfileRecord: ProfileRecord = {
  ...draftProfileRecord,
  status: "confirmed",
};

// The second job has an AI analysis, so its score is exact. The first job only has an estimate.
export const jobMatchPage: JobMatchPage = {
  items: [
    {
      job: secondJob,
      match: {
        score: 92,
        label: "strong",
        score_kind: "analyzed",
        components: [
          {
            name: "required_skills",
            points_earned: 45,
            points_possible: 45,
            explanation: "Your profile covers 2 of 2.",
          },
          {
            name: "experience",
            points_earned: 0,
            points_possible: 0,
            explanation: "The posting states no minimum experience.",
          },
        ],
        matched_skills: ["Python", "PostgreSQL"],
        missing_skills: [],
        warnings: [],
      },
    },
    {
      job: firstJob,
      match: {
        score: 57,
        label: "medium",
        score_kind: "estimated",
        components: [
          {
            name: "skills",
            points_earned: 30,
            points_possible: 60,
            explanation: "Your profile covers 1 of 2.",
          },
        ],
        matched_skills: ["Python"],
        missing_skills: ["Kubernetes"],
        warnings: [
          "You only want remote roles, but this role does not say it is remote.",
        ],
      },
    },
  ],
  total_count: 2,
  next_offset: null,
};

export function failedAnalysis(jobKey: string): AnalysisResponse {
  const response = completedAnalysis(jobKey);
  if (response.result === null)
    throw new Error("The completed fixture needs a result.");
  return {
    ...response,
    status: "failed",
    result: {
      ...response.result,
      status: "failed",
      analysis: null,
      errors: [
        "Cloudflare connection failed. Check the connection before retrying.",
      ],
    },
  };
}
