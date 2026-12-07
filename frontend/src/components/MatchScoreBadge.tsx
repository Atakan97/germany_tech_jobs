import type { JobMatch } from "../api/contracts";
import { matchLabelText } from "../matchLabels";

export function MatchScoreBadge({ match }: { match: JobMatch }) {
  const isEstimated = match.score_kind === "estimated";
  return (
    <span
      className="match-badge"
      data-label={match.label}
      title={
        isEstimated
          ? "Estimated from the job text. Analyze the role for an exact score."
          : "Calculated from the AI analysis of the role."
      }
    >
      <strong>
        {isEstimated ? "~" : ""}
        {match.score}%
      </strong>
      <span>
        {matchLabelText[match.label]}
        {isEstimated ? " (estimated)" : ""}
      </span>
    </span>
  );
}
