import { useEffect, useRef, useState } from "react";
import { getJobAnalysis, requestJobAnalysis } from "../api/client";
import type { AnalysisResponse, AnalysisStatus } from "../api/contracts";

export function pollingDelay(response: AnalysisResponse) {
  if (response.retry_at === null) return 5000;
  return Math.min(
    60000,
    Math.max(5000, Date.parse(response.retry_at) - Date.now()),
  );
}

export function useJobAnalysis(
  jobKey: string,
  isActive: boolean,
  onStatusChange: (jobKey: string, status: AnalysisStatus) => void,
) {
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [readError, setReadError] = useState<Error | null>(null);
  const [requestError, setRequestError] = useState<Error | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRequesting, setIsRequesting] = useState(false);
  const [requestVersion, setRequestVersion] = useState(0);
  const readController = useRef<AbortController | null>(null);
  const requestController = useRef<AbortController | null>(null);

  useEffect(() => () => requestController.current?.abort(), []);

  useEffect(() => {
    if (isRequesting) return;
    const controller = new AbortController();
    readController.current = controller;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function loadAnalysis() {
      setReadError(null);
      try {
        const response = await getJobAnalysis(jobKey, controller.signal);
        if (controller.signal.aborted) return;
        setAnalysis(response);
        onStatusChange(jobKey, response.status);
        if (
          isActive &&
          (response.status === "pending" || response.status === "running")
        ) {
          // Wait for the current response before scheduling another read.
          timer = setTimeout(() => void loadAnalysis(), pollingDelay(response));
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (!(error instanceof Error)) throw error;
        // Stop polling after an error. The user can retry this status read.
        setReadError(error);
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    }

    void loadAnalysis();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [jobKey, isActive, isRequesting, requestVersion, onStatusChange]);

  function refresh() {
    setRequestError(null);
    setRequestVersion((currentVersion) => currentVersion + 1);
  }

  async function requestAnalysis(retryFailed: boolean) {
    if (requestController.current !== null) return;
    const controller = new AbortController();
    requestController.current = controller;
    readController.current?.abort();
    setIsRequesting(true);
    setRequestError(null);
    try {
      const response = await requestJobAnalysis(
        jobKey,
        retryFailed,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setAnalysis(response);
      onStatusChange(jobKey, response.status);
      refresh();
    } catch (error) {
      if (controller.signal.aborted) return;
      if (!(error instanceof Error)) throw error;
      // A lost POST response may still be saved. Offer a status read before another POST.
      setRequestError(error);
    } finally {
      if (!controller.signal.aborted) {
        requestController.current = null;
        setIsRequesting(false);
      }
    }
  }

  return {
    analysis,
    readError,
    requestError,
    isLoading,
    isRequesting,
    refresh,
    requestAnalysis,
  };
}
