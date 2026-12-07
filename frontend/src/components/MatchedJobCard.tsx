import { ArrowUpRight, MapPin, Sparkles, TriangleAlert } from "lucide-react";
import type { MatchedJob } from "../api/contracts";
import { CompanyMark } from "./CompanyMark";
import { MatchScoreBadge } from "./MatchScoreBadge";
import { StatusBadge } from "./StatusBadge";
import { Button } from "./ui/button";

const componentTitles = {
  skills: "Skills in the posting text",
  required_skills: "Required skills",
  preferred_skills: "Preferred skills",
  experience: "Experience",
  seniority: "Level",
  workplace: "Location and remote work",
  languages: "Languages",
} as const;

function formatPoints(points: number) {
  return Number.isInteger(points) ? String(points) : points.toFixed(1);
}

interface MatchedJobCardProps {
  matchedJob: MatchedJob;
  isQueueing: boolean;
  onAnalyzeJob: (jobKey: string, retryFailed: boolean) => void;
}

export function MatchedJobCard({
  matchedJob,
  isQueueing,
  onAnalyzeJob,
}: MatchedJobCardProps) {
  const { job, match } = matchedJob;
  const sourceUrl = job.job_link.trim();
  const canRequestAnalysis =
    match.score_kind === "estimated" &&
    (job.analysis_status === "not_requested" ||
      job.analysis_status === "outdated");
  const canRetryFailedAnalysis =
    match.score_kind === "estimated" && job.analysis_status === "failed";

  return (
    <li className="match-card">
      <div className="match-card-top">
        <div className="job-card-company">
          <CompanyMark company={job.company} />
          <span>{job.company || "Company not specified"}</span>
        </div>
        <MatchScoreBadge match={match} />
      </div>
      <h3>{job.title}</h3>
      <p className="job-card-location">
        <MapPin size={13} aria-hidden="true" />
        {job.location || "Location not specified"}
      </p>

      {match.matched_skills.length > 0 && (
        <div className="match-skills">
          <span className="match-skills-label">You have</span>
          <ul className="chip-list">
            {match.matched_skills.map((skillName) => (
              <li className="chip" key={skillName}>
                {skillName}
              </li>
            ))}
          </ul>
        </div>
      )}
      {match.missing_skills.length > 0 && (
        <div className="match-skills">
          <span className="match-skills-label">Missing</span>
          <ul className="chip-list">
            {match.missing_skills.map((skillName) => (
              <li className="chip chip-missing" key={skillName}>
                {skillName}
              </li>
            ))}
          </ul>
        </div>
      )}

      {match.warnings.length > 0 && (
        <ul className="match-warnings">
          {match.warnings.map((warning) => (
            <li key={warning}>
              <TriangleAlert size={14} aria-hidden="true" />
              {warning}
            </li>
          ))}
        </ul>
      )}

      <details className="match-details">
        <summary>Why this score?</summary>
        <ul>
          {match.components.map((component) => (
            <li key={component.name}>
              <strong>{componentTitles[component.name]}</strong>
              <span>
                {component.points_possible === 0
                  ? "Not rated"
                  : `${formatPoints(component.points_earned)} of ${formatPoints(
                      component.points_possible,
                    )} points`}
              </span>
              <small>{component.explanation}</small>
            </li>
          ))}
        </ul>
      </details>

      <div className="match-card-actions">
        {job.source_link_status === "unavailable" ? (
          <span className="source-link-unavailable" role="status">
            Kaynak bağlantısı kullanılamıyor
          </span>
        ) : /^https?:\/\//i.test(sourceUrl) ? (
          <Button
            asChild
            variant="outline"
            size="sm"
            rightIcon={<ArrowUpRight size={15} aria-hidden="true" />}
            rightIconMotion="arrow"
          >
            <a
              href={sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              View source posting
            </a>
          </Button>
        ) : (
          <span className="muted">Source link not available</span>
        )}
        {canRequestAnalysis && (
          <Button
            variant="secondary"
            size="sm"
            disabled={isQueueing}
            onClick={() => onAnalyzeJob(job.dedupe_key, false)}
            leftIcon={<Sparkles size={15} aria-hidden="true" />}
          >
            Analyze for exact score
          </Button>
        )}
        {canRetryFailedAnalysis && (
          <Button
            variant="secondary"
            size="sm"
            disabled={isQueueing}
            onClick={() => onAnalyzeJob(job.dedupe_key, true)}
            leftIcon={<Sparkles size={15} aria-hidden="true" />}
          >
            Retry analysis
          </Button>
        )}
        <StatusBadge status={job.analysis_status} />
      </div>
    </li>
  );
}
