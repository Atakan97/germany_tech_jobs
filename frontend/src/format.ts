import type { JobDetail, JobAnalysis } from "./api/contracts";

export function formatSalary(job: JobDetail) {
  if (job.salary_min === null && job.salary_max === null) return "Not listed";
  const currency =
    job.salary_currency === null ? "" : job.salary_currency + " ";
  const numbers = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 0 });
  if (job.salary_min !== null && job.salary_max !== null) {
    return `${currency}${numbers.format(job.salary_min)} – ${numbers.format(
      job.salary_max,
    )}`;
  }
  if (job.salary_min !== null)
    return `From ${currency}${numbers.format(job.salary_min)}`;
  if (job.salary_max !== null)
    return `Up to ${currency}${numbers.format(job.salary_max)}`;
  throw new Error("A listed salary must contain at least one bound.");
}

export function formatExperience(experience: JobAnalysis["experience"]) {
  if (experience === null) return "Not specified";
  if (experience.min_years !== null && experience.max_years !== null) {
    return `${experience.min_years}–${experience.max_years} years`;
  }
  if (experience.min_years !== null) return `${experience.min_years}+ years`;
  if (experience.max_years !== null)
    return `Up to ${experience.max_years} years`;
  throw new Error("An experience range must contain at least one bound.");
}

export function formatDate(value: string) {
  const date = new Date(value);
  // Some sources use a date label. Keep its wording if it is not an ISO date.
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

export function formatRetryTime(value: string) {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(new Date(value));
}
