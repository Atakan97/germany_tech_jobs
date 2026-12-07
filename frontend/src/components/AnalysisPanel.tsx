import {
  CircleCheck,
  Clock3,
  FileSearch,
  LoaderCircle,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import type { AnalysisResponse } from "../api/contracts";
import { formatRetryTime } from "../format";
import { AnalysisResults } from "./AnalysisResults";
import { ErrorMessage } from "./ErrorMessage";
import { Button } from "./ui/button";

interface AnalysisPanelProps {
  response: AnalysisResponse | null;
  isLoading: boolean;
  isRequesting: boolean;
  readError: Error | null;
  requestError: Error | null;
  onRefresh: () => void;
  onRequest: () => void;
}

export function AnalysisPanel(props: AnalysisPanelProps) {
  const {
    response,
    isLoading,
    isRequesting,
    readError,
    requestError,
    onRefresh,
    onRequest,
  } = props;
  return (
    <div className="analysis-panel">
      {readError !== null && (
        <ErrorMessage
          title="The analysis status couldn't load"
          error={readError}
          onRetry={onRefresh}
          retryLabel="Refresh status"
        />
      )}
      {requestError !== null && (
        <ErrorMessage
          title="We couldn't confirm the request"
          error={requestError}
          onRetry={onRefresh}
          retryLabel="Check current status"
        />
      )}
      {isLoading && response === null && readError === null && (
        <p className="loading-line" role="status">
          <LoaderCircle className="spin" size={18} aria-hidden="true" />
          Loading analysis status…
        </p>
      )}
      {response?.status === "completed" && (
        <AnalysisResults response={response} />
      )}
      {(response?.status === "not_requested" ||
        response?.status === "outdated") && (
        <div className="analysis-empty">
          <span className="large-icon">
            <FileSearch size={30} strokeWidth={1.4} aria-hidden="true" />
          </span>
          <span className="eyebrow">A LITTLE MORE CLARITY</span>
          <h3>
            {response.status === "outdated"
              ? "This role has changed."
              : "Read between the lines."}
          </h3>
          <p>
            {response.status === "outdated"
              ? "The posting or analysis settings have changed. Request a fresh reading of the current role."
              : "Get a structured view of the skills, languages, experience and work arrangement mentioned in this posting."}
          </p>
          <Button
            variant="default"
            onClick={onRequest}
            loading={isRequesting}
            disabled={isRequesting || readError !== null}
            leftIcon={<Sparkles size={16} aria-hidden="true" />}
          >
            {isRequesting
              ? "Requesting analysis…"
              : response.status === "outdated"
              ? "Analyze updated role"
              : "Analyze this role"}
          </Button>
          <small>Requirements come with excerpts from the original text.</small>
        </div>
      )}
      {(response?.status === "pending" || response?.status === "running") && (
        <div className="analysis-progress" aria-live="polite">
          <span className="large-icon">
            {response.status === "running" ? (
              <LoaderCircle className="spin" size={30} aria-hidden="true" />
            ) : (
              <Clock3 size={30} strokeWidth={1.4} aria-hidden="true" />
            )}
          </span>
          <span className="eyebrow">YOUR REQUEST IS SAVED</span>
          <h3>
            {response.status === "running"
              ? "Taking a closer look…"
              : response.retry_at !== null
              ? "Waiting for available capacity."
              : "Your analysis is in the queue."}
          </h3>
          <p>
            {response.status === "running"
              ? "The requirements are being read and checked against the posting. Results will appear here."
              : response.retry_at !== null
              ? "Your request is saved. You can keep browsing while the usage limit resets."
              : "Results will appear here when processing starts. You can keep browsing in the meantime."}
          </p>
          {response.retry_at !== null && (
            <p className="retry-time">
              Earliest retry: {formatRetryTime(response.retry_at)}
            </p>
          )}
          <ol className="progress-steps">
            <li className="is-done">
              <CircleCheck size={17} aria-hidden="true" />
              Request saved
            </li>
            <li className={response.status === "running" ? "is-current" : ""}>
              <span className="step-dot" />
              Reading requirements
            </li>
            <li>
              <span className="step-dot" />
              Results ready
            </li>
          </ol>
          <Button
            variant="link"
            size="sm"
            onClick={onRefresh}
            leftIcon={<RotateCcw size={14} aria-hidden="true" />}
          >
            Refresh status
          </Button>
        </div>
      )}
      {response?.status === "failed" && response.result !== null && (
        <div className="analysis-failed" role="alert">
          <span className="eyebrow">ANALYSIS NEEDS ATTENTION</span>
          <h3>This reading couldn't be completed.</h3>
          <ul>
            {response.result.errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
          <p>
            Your posting is still available. You can request another attempt.
          </p>
          <Button
            variant="default"
            onClick={onRequest}
            loading={isRequesting}
            disabled={isRequesting || readError !== null}
            leftIcon={<RotateCcw size={16} aria-hidden="true" />}
          >
            {isRequesting ? "Requesting retry…" : "Retry analysis"}
          </Button>
        </div>
      )}
    </div>
  );
}
