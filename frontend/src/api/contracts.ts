import { z } from "zod";

// These schemas check API data before the page uses it.
export const analysisStatusSchema = z.enum([
  "not_requested",
  "pending",
  "running",
  "completed",
  "failed",
  "outdated",
]);

export const jobSummarySchema = z.object({
  dedupe_key: z.string().min(1),
  job_id: z.string(),
  source: z.string(),
  title: z.string(),
  company: z.string(),
  location: z.string(),
  remote_guess: z.boolean(),
  job_link: z.string(),
  source_link_status: z
    .enum(["unchecked", "available", "unavailable", "check_failed"])
    .default("unchecked"),
  source_link_checked_at: z.string().nullable().default(null),
  published_at: z.string().nullable(),
  analysis_status: analysisStatusSchema,
});

export const jobSearchPageSchema = z.object({
  items: z.array(jobSummarySchema),
  // The number of all matching jobs, not only the jobs on this page.
  total_count: z.number().int().min(0),
  // The offset of the next page. null means this is the last page.
  next_offset: z.number().int().min(1).nullable(),
});

export const jobDetailSchema = jobSummarySchema.extend({
  description: z.string(),
  salary_min: z.number().nullable(),
  salary_max: z.number().nullable(),
  salary_currency: z.string().nullable(),
  contract_time: z.string().nullable(),
  category: z.string().nullable(),
  first_seen_at: z.string().nullable(),
});

const skillSchema = z.object({ name: z.string(), evidence: z.string() });
const skillGroupSchema = z
  .object({
    kind: z.enum(["examples", "alternatives"]),
    requirement: z.enum(["required", "preferred"]),
    skills: z.array(z.string().trim().min(1)).min(1),
    evidence: z.string().min(1),
  })
  .refine(
    (group) => group.kind !== "alternatives" || group.skills.length >= 2,
    { message: "Alternatives need at least two technologies." },
  );
const languageSchema = z.object({
  language: z.string(),
  requirement: z.enum(["required", "preferred", "not_required", "mentioned"]),
  level: z.string().nullable(),
  evidence: z.string(),
});

const jobAnalysisSchema = z.object({
  required_skills: z.array(skillSchema),
  preferred_skills: z.array(skillSchema),
  skill_groups: z.array(skillGroupSchema),
  languages: z.array(languageSchema),
  experience: z
    .object({
      min_years: z.number().int().min(0).max(60).nullable(),
      max_years: z.number().int().min(0).max(60).nullable(),
      evidence: z.string(),
    })
    .refine(
      (experience) => {
        if (experience.min_years === null && experience.max_years === null)
          return false;
        if (experience.min_years !== null && experience.max_years !== null) {
          return experience.min_years <= experience.max_years;
        }
        return true;
      },
      { message: "The experience range must have valid bounds." },
    )
    .nullable(),
  remote: z.object({
    mode: z.enum(["remote", "hybrid", "onsite", "unspecified"]),
    locations: z.array(z.string()),
    evidence: z.string().nullable(),
  }),
  seniority: z.object({
    level: z.enum([
      "intern",
      "working_student",
      "junior",
      "mid",
      "senior",
      "lead",
      "unspecified",
    ]),
    evidence: z.string().nullable(),
  }),
});

const analysisResultSchema = z.object({
  status: z.enum(["completed", "failed"]),
  model: z.string(),
  prompt_version: z.string(),
  source_hash: z.string(),
  attempts: z.number().int(),
  elapsed_seconds: z.number(),
  prompt_tokens: z.number().int().nullable(),
  output_tokens: z.number().int().nullable(),
  analysis: jobAnalysisSchema.nullable(),
  errors: z.array(z.string()),
});

export const analysisResponseSchema = z
  .object({
    job_key: z.string(),
    status: analysisStatusSchema,
    requested_at: z.iso.datetime({ offset: true }).nullable(),
    updated_at: z.iso.datetime({ offset: true }).nullable(),
    retry_at: z.iso.datetime({ offset: true }).nullable(),
    message: z.string().nullable(),
    result: analysisResultSchema.nullable(),
  })
  .refine(
    (response) => {
      if (response.status === "completed") {
        return (
          response.result?.status === "completed" &&
          response.result.analysis !== null &&
          response.result.errors.length === 0
        );
      }
      if (response.status === "failed") {
        return (
          response.result?.status === "failed" &&
          response.result.analysis === null &&
          response.result.errors.length > 0
        );
      }
      return response.result === null;
    },
    { message: "The analysis state does not match its result." },
  );

const profileSkillSchema = z.object({
  name: z.string().min(1),
  // A skill that the user added by hand has no quote from the CV.
  evidence: z.string().nullable(),
});
const profileLanguageSchema = z.object({
  language: z.string().min(1),
  level: z.string().nullable(),
  evidence: z.string().nullable(),
});

export const candidateProfileSchema = z.object({
  skills: z.array(profileSkillSchema),
  languages: z.array(profileLanguageSchema),
  years_of_experience: z.number().int().min(0).max(60).nullable(),
  seniority: z.enum(["junior", "mid", "senior"]),
  preferred_locations: z.array(z.string()),
  remote_only: z.boolean(),
});

export const profileRecordSchema = z.object({
  profile_id: z.string().regex(/^[0-9a-f]{32}$/),
  status: z.enum(["draft", "confirmed"]),
  created_at: z.string(),
  updated_at: z.string(),
  expires_at: z.string(),
  profile: candidateProfileSchema,
  // How many items were replaced before the CV text was sent to the AI.
  masking: z.object({
    emails: z.number().int().min(0),
    phone_numbers: z.number().int().min(0),
    links: z.number().int().min(0),
  }),
});

export const matchLabelSchema = z.enum(["strong", "medium", "weak"]);

const scoreComponentSchema = z.object({
  name: z.enum([
    "skills",
    "required_skills",
    "preferred_skills",
    "experience",
    "seniority",
    "workplace",
    "languages",
  ]),
  points_earned: z.number().min(0),
  // 0 means this part could not be rated for this job.
  points_possible: z.number().min(0),
  explanation: z.string(),
});

export const jobMatchSchema = z.object({
  // A percentage from 0 to 100.
  score: z.number().int().min(0).max(100),
  label: matchLabelSchema,
  // "estimated" uses only the job text. "analyzed" uses the AI analysis of the job.
  score_kind: z.enum(["estimated", "analyzed"]),
  components: z.array(scoreComponentSchema),
  matched_skills: z.array(z.string()),
  missing_skills: z.array(z.string()),
  warnings: z.array(z.string()),
});

export const jobMatchPageSchema = z.object({
  items: z.array(z.object({ job: jobSummarySchema, match: jobMatchSchema })),
  // The number of all jobs in the publication period, not only the jobs on this page.
  total_count: z.number().int().min(0),
  next_offset: z.number().int().min(1).nullable(),
});

export const jobMatchAnalyzePageSchema = jobMatchPageSchema.extend({
  queued_count: z.number().int().min(0),
  pending_count: z.number().int().min(0),
});

export type AnalysisStatus = z.infer<typeof analysisStatusSchema>;
export type MatchLabel = z.infer<typeof matchLabelSchema>;
export type JobMatch = z.infer<typeof jobMatchSchema>;
export type JobMatchPage = z.infer<typeof jobMatchPageSchema>;
export type JobMatchAnalyzePage = z.infer<typeof jobMatchAnalyzePageSchema>;
export type MatchedJob = JobMatchPage["items"][number];
export type CandidateProfile = z.infer<typeof candidateProfileSchema>;
export type ProfileRecord = z.infer<typeof profileRecordSchema>;
export type JobSummary = z.infer<typeof jobSummarySchema>;
export type JobDetail = z.infer<typeof jobDetailSchema>;
export type JobAnalysis = z.infer<typeof jobAnalysisSchema>;
export type Skill = z.infer<typeof skillSchema>;
export type SkillGroup = z.infer<typeof skillGroupSchema>;
export type AnalysisResponse = z.infer<typeof analysisResponseSchema>;
export type JobSearchPage = z.infer<typeof jobSearchPageSchema>;
