import { ArrowDown, Sparkles } from "lucide-react";
import { useJobMatches } from "../hooks/useJobMatches";
import { ErrorMessage } from "./ErrorMessage";
import { MatchedJobCard } from "./MatchedJobCard";
import { Button } from "./ui/button";

// The profile must be confirmed. The server answers with an error for a draft profile.
export function JobMatchList({ profileId }: { profileId: string }) {
  const matchState = useJobMatches(profileId);

  return (
    <section className="cv-panel match-panel" aria-label="Matching roles">
      <div className="match-panel-heading">
        <div>
          <span className="eyebrow">BEST MATCHES FIRST</span>
          <h2>
            Matching roles
            <span className="count-label" aria-hidden="true">
              {matchState.totalCount}
            </span>
          </h2>
          <p className="cv-fineprint">
            A score with ~ is estimated from the job text. Analyze a role to get
            an exact score.
          </p>
        </div>
        <div className="match-panel-controls">
          <div className="filter-row">
            <label htmlFor="match-period">Published</label>
            <select
              id="match-period"
              value={matchState.postedWithinDays}
              onChange={(event) =>
                matchState.changePeriod(Number(event.target.value))
              }
            >
              <option value="1">Last 24 hours</option>
              <option value="3">Last 3 days</option>
              <option value="7">Last 7 days</option>
            </select>
          </div>
          {matchState.unanalyzedTopCount > 0 && (
            <Button
              variant="default"
              loading={matchState.isQueueing}
              disabled={matchState.isQueueing || matchState.isLoading}
              onClick={() => void matchState.queueTopMatches()}
              leftIcon={<Sparkles size={15} aria-hidden="true" />}
            >
              {`Analyze top ${matchState.unanalyzedTopCount} ${
                matchState.unanalyzedTopCount === 1 ? "match" : "matches"
              }`}
            </Button>
          )}
        </div>
      </div>

      {matchState.queueMessage !== null && (
        <p className="match-queue-note" role="status">
          {matchState.queueMessage}
        </p>
      )}
      {matchState.queueMessage === null && matchState.pendingCount > 0 && (
        <p className="match-queue-note" role="status">
          {`${matchState.pendingCount} ${
            matchState.pendingCount === 1 ? "role is" : "roles are"
          } in the analysis queue. Scores update automatically when the worker finishes.`}
        </p>
      )}
      {matchState.queueError !== null && (
        <p className="cv-problem" role="alert">
          {matchState.queueError.message}
        </p>
      )}

      {matchState.error !== null && (
        <ErrorMessage
          title="Your matching roles couldn't load"
          error={matchState.error}
          onRetry={matchState.retry}
        />
      )}
      {matchState.isLoading && !matchState.hasLoaded && (
        <div
          className="detail-skeleton"
          role="status"
          aria-label="Loading matching roles"
        >
          <span className="skeleton skeleton-title" />
          <span className="skeleton skeleton-line" />
          <span className="skeleton skeleton-paragraph" />
        </div>
      )}
      {matchState.hasLoaded && matchState.matches.length === 0 && (
        <p className="muted">
          No roles were published in this period. Try a longer period.
        </p>
      )}

      <ul className="match-list">
        {matchState.matches.map((matchedJob) => (
          <MatchedJobCard
            key={matchedJob.job.dedupe_key}
            matchedJob={matchedJob}
            isQueueing={matchState.isQueueing}
            onAnalyzeJob={(jobKey, retryFailed) =>
              void matchState.queueSingleJob(jobKey, retryFailed)
            }
          />
        ))}
      </ul>

      {matchState.nextOffset !== null && (
        <Button
          variant="outline"
          className="load-more-matches"
          onClick={matchState.loadMore}
          loading={matchState.isLoading}
          disabled={matchState.isLoading || matchState.error !== null}
          rightIcon={<ArrowDown size={16} aria-hidden="true" />}
          rightIconMotion="download"
        >
          {matchState.isLoading ? "Loading more roles…" : "Load more roles"}
        </Button>
      )}
    </section>
  );
}
