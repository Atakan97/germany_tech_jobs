import { useEffect, useState } from "react";
import { getJobDetail } from "../api/client";
import type { JobDetail } from "../api/contracts";

export function useJobDetail(jobKey: string) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [requestVersion, setRequestVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function loadDetails() {
      setIsLoading(true);
      setError(null);
      try {
        const details = await getJobDetail(jobKey, controller.signal);
        if (!controller.signal.aborted) setJob(details);
      } catch (requestError) {
        if (controller.signal.aborted) return;
        if (!(requestError instanceof Error)) throw requestError;
        setError(requestError);
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    }

    void loadDetails();
    return () => controller.abort();
  }, [jobKey, requestVersion]);

  function refresh() {
    setRequestVersion((currentVersion) => currentVersion + 1);
  }

  return { job, error, isLoading, refresh };
}
