import { useEffect, useState } from "react";
import {
  analyzeTopMatches,
  getJobMatches,
  requestJobAnalysis,
} from "../api/client";
import type { MatchedJob } from "../api/contracts";

const DEFAULT_POSTED_WITHIN_DAYS = 7;
const MATCH_POLL_INTERVAL_MS = 5000;
export const TOP_MATCH_ANALYZE_LIMIT = 5;

function isWaitingForWorker(item: MatchedJob) {
  return (
    item.job.analysis_status === "pending" ||
    item.job.analysis_status === "running"
  );
}

function canQueueTopMatch(item: MatchedJob) {
  return (
    item.job.analysis_status === "not_requested" ||
    item.job.analysis_status === "outdated"
  );
}

// Reads the roles that match one saved profile, queues top roles for AI analysis,
// and polls while queued roles are processed by the worker.
export function useJobMatches(profileId: string) {
  const [postedWithinDays, setPostedWithinDays] = useState(
    DEFAULT_POSTED_WITHIN_DAYS,
  );
  const [matches, setMatches] = useState<MatchedJob[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [requestedOffset, setRequestedOffset] = useState(0);
  const [requestVersion, setRequestVersion] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [isQueueing, setIsQueueing] = useState(false);
  const [queueError, setQueueError] = useState<Error | null>(null);
  const [queueMessage, setQueueMessage] = useState<string | null>(null);

  const pendingCount = matches.filter(isWaitingForWorker).length;
  const unanalyzedTopCount = matches
    .slice(0, TOP_MATCH_ANALYZE_LIMIT)
    .filter(canQueueTopMatch).length;

  useEffect(() => {
    const controller = new AbortController();

    async function loadPage() {
      setIsLoading(true);
      setError(null);
      try {
        const page = await getJobMatches(
          profileId,
          postedWithinDays,
          requestedOffset,
          controller.signal,
        );
        if (controller.signal.aborted) return;
        // The first page replaces the list. Later pages are added at the end.
        setMatches((currentMatches) =>
          requestedOffset === 0
            ? page.items
            : [...currentMatches, ...page.items],
        );
        setTotalCount(page.total_count);
        setNextOffset(page.next_offset);
        setHasLoaded(true);
      } catch (requestError) {
        // A changed period cancels its old request. It must not replace the new data.
        if (controller.signal.aborted) return;
        if (!(requestError instanceof Error)) throw requestError;
        setError(requestError);
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    }

    void loadPage();
    return () => controller.abort();
  }, [profileId, postedWithinDays, requestedOffset, requestVersion]);

  // Poll every 5 seconds while at least one match is queued or running in the worker.
  useEffect(() => {
    if (pendingCount === 0 || isLoading || isQueueing) return;
    const controller = new AbortController();
    const loadedLimit = Math.min(100, Math.max(20, matches.length));

    const timer = setTimeout(async () => {
      try {
        const page = await getJobMatches(
          profileId,
          postedWithinDays,
          0,
          controller.signal,
          loadedLimit,
        );
        if (controller.signal.aborted) return;
        setMatches(page.items);
        setTotalCount(page.total_count);
        setNextOffset(page.next_offset);
        if (!page.items.some(isWaitingForWorker)) {
          setQueueMessage(null);
        }
      } catch (pollError) {
        if (controller.signal.aborted) return;
        if (!(pollError instanceof Error)) throw pollError;
        setQueueError(pollError);
      }
    }, MATCH_POLL_INTERVAL_MS);

    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [
    profileId,
    postedWithinDays,
    pendingCount,
    isLoading,
    isQueueing,
    matches.length,
  ]);

  function changePeriod(newPostedWithinDays: number) {
    if (![1, 3, 7].includes(newPostedWithinDays))
      throw new Error("Choose a publication period of 1, 3 or 7 days.");
    setPostedWithinDays(newPostedWithinDays);
    setRequestedOffset(0);
    setNextOffset(null);
    setTotalCount(0);
    setMatches([]);
    setHasLoaded(false);
    setQueueError(null);
    setQueueMessage(null);
  }

  function loadMore() {
    if (!isLoading && nextOffset !== null) setRequestedOffset(nextOffset);
  }

  function retry() {
    setRequestVersion((currentVersion) => currentVersion + 1);
  }

  async function queueTopMatches() {
    if (isQueueing) return;
    setIsQueueing(true);
    setQueueError(null);
    const loadedLimit = Math.min(100, Math.max(20, matches.length));
    try {
      const page = await analyzeTopMatches(
        profileId,
        postedWithinDays,
        loadedLimit,
      );
      setMatches(page.items);
      setTotalCount(page.total_count);
      setNextOffset(page.next_offset);
      if (page.queued_count > 0) {
        const roleWord = page.queued_count === 1 ? "role" : "roles";
        setQueueMessage(
          `Queued ${page.queued_count} top ${roleWord} for AI analysis. Scores update automatically as the worker completes them.`,
        );
      } else if (page.pending_count > 0) {
        setQueueMessage("The top matches are already in the analysis queue.");
      } else {
        setQueueMessage("The top matches are already analyzed.");
      }
    } catch (actionError) {
      if (!(actionError instanceof Error)) throw actionError;
      setQueueError(actionError);
    } finally {
      setIsQueueing(false);
    }
  }

  async function queueSingleJob(jobKey: string, retryFailed: boolean) {
    if (isQueueing) return;
    setIsQueueing(true);
    setQueueError(null);
    const controller = new AbortController();
    try {
      const response = await requestJobAnalysis(
        jobKey,
        retryFailed,
        controller.signal,
      );
      setMatches((currentMatches) =>
        currentMatches.map((item) =>
          item.job.dedupe_key === jobKey
            ? {
                ...item,
                job: { ...item.job, analysis_status: response.status },
              }
            : item,
        ),
      );
      if (response.status === "completed") {
        setRequestVersion((currentVersion) => currentVersion + 1);
      }
    } catch (actionError) {
      if (!(actionError instanceof Error)) throw actionError;
      setQueueError(actionError);
    } finally {
      setIsQueueing(false);
    }
  }

  return {
    postedWithinDays,
    matches,
    totalCount,
    nextOffset,
    isLoading,
    hasLoaded,
    error,
    isQueueing,
    queueError,
    queueMessage,
    pendingCount,
    unanalyzedTopCount,
    changePeriod,
    loadMore,
    retry,
    queueTopMatches,
    queueSingleJob,
  };
}
