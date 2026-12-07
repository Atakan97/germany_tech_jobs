import { useCallback, useEffect, useState } from "react";
import { searchJobs } from "../api/client";
import type { AnalysisStatus, JobSummary } from "../api/contracts";
import {
  defaultJobSearchFilters,
  type JobSearchFilters,
} from "../searchFilters";

export function useJobs() {
  const [filters, setFilters] = useState(defaultJobSearchFilters);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [requestedOffset, setRequestedOffset] = useState(0);
  const [requestVersion, setRequestVersion] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function loadPage() {
      setIsLoading(true);
      setError(null);
      try {
        const page = await searchJobs(
          filters,
          requestedOffset,
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setJobs((currentJobs) => {
          // The first page replaces the list. Later pages are added at the end.
          if (requestedOffset === 0) return page.items;
          const combinedJobs = [...currentJobs];
          for (const nextJob of page.items) {
            const isAlreadyLoaded = combinedJobs.some(
              (job) => job.dedupe_key === nextJob.dedupe_key,
            );
            if (!isAlreadyLoaded) combinedJobs.push(nextJob);
          }
          return combinedJobs;
        });
        setTotalCount(page.total_count);
        setNextOffset(page.next_offset);
        setHasLoaded(true);
      } catch (requestError) {
        // A changed search cancels its old request. It must not replace the new data.
        if (controller.signal.aborted) return;
        if (!(requestError instanceof Error)) throw requestError;
        setError(requestError);
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    }

    void loadPage();
    return () => controller.abort();
  }, [filters, requestedOffset, requestVersion]);

  // Starts a new search from the first page with the given filters.
  function applyFilters(newFilters: JobSearchFilters) {
    if (![1, 3, 7].includes(newFilters.postedWithinDays))
      throw new Error("Choose a publication period of 1, 3 or 7 days.");
    // A copy is a new object, so React starts a new request even when the values did not change.
    // Without the copy, the list would be cleared but never loaded again.
    setFilters({ ...newFilters });
    setRequestedOffset(0);
    setNextOffset(null);
    setTotalCount(0);
    setJobs([]);
    setHasLoaded(false);
  }

  function loadMore() {
    if (!isLoading && nextOffset !== null) setRequestedOffset(nextOffset);
  }

  function retry() {
    setRequestVersion((currentVersion) => currentVersion + 1);
  }

  function refresh() {
    setRequestedOffset(0);
    setRequestVersion((currentVersion) => currentVersion + 1);
  }

  const updateAnalysisStatus = useCallback(
    (jobKey: string, status: AnalysisStatus) => {
      setJobs((currentJobs) =>
        currentJobs.map((job) =>
          job.dedupe_key === jobKey ? { ...job, analysis_status: status } : job,
        ),
      );
    },
    [],
  );

  return {
    filters,
    applyFilters,
    jobs,
    totalCount,
    nextOffset,
    isLoading,
    hasLoaded,
    error,
    loadMore,
    retry,
    refresh,
    updateAnalysisStatus,
  };
}
