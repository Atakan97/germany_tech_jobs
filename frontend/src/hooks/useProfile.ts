import { useEffect, useState } from "react";
import {
  ApiError,
  createProfile,
  deleteProfile,
  getProfile,
  saveProfile,
} from "../api/client";
import type { CandidateProfile, ProfileRecord } from "../api/contracts";
import {
  clearStoredProfileId,
  readStoredProfileId,
  storeProfileId,
} from "../profileStorage";

export type ProfileAction = "upload" | "save" | "delete";

export function useProfile() {
  const [profile, setProfile] = useState<ProfileRecord | null>(null);
  // The saved profile is read once. Without a stored id there is nothing to read.
  const [isLoading, setIsLoading] = useState(
    () => readStoredProfileId() !== null,
  );
  const [loadError, setLoadError] = useState<Error | null>(null);
  const [loadVersion, setLoadVersion] = useState(0);
  const [runningAction, setRunningAction] = useState<ProfileAction | null>(
    null,
  );
  const [actionError, setActionError] = useState<Error | null>(null);

  useEffect(() => {
    const storedProfileId = readStoredProfileId();
    if (storedProfileId === null) return;
    const controller = new AbortController();

    async function loadProfile(profileId: string) {
      setIsLoading(true);
      setLoadError(null);
      try {
        const record = await getProfile(profileId, controller.signal);
        if (controller.signal.aborted) return;
        setProfile(record);
      } catch (error) {
        if (controller.signal.aborted) return;
        if (!(error instanceof Error)) throw error;
        // The profile was deleted or has expired. The user can upload a new CV.
        if (error instanceof ApiError && error.status === 404) {
          clearStoredProfileId();
        } else {
          setLoadError(error);
        }
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    }

    void loadProfile(storedProfileId);
    return () => controller.abort();
  }, [loadVersion]);

  async function runAction(action: ProfileAction, work: () => Promise<void>) {
    setRunningAction(action);
    setActionError(null);
    try {
      await work();
    } catch (error) {
      if (!(error instanceof Error)) throw error;
      setActionError(error);
    } finally {
      setRunningAction(null);
    }
  }

  function uploadCv(cvFile: File, consentToCloudflare: boolean) {
    return runAction("upload", async () => {
      const record = await createProfile(cvFile, consentToCloudflare);
      // The id is stored first. If the user left this page while waiting,
      // the profile is still found the next time.
      storeProfileId(record.profile_id);
      setProfile(record);
    });
  }

  function saveReviewedProfile(reviewedProfile: CandidateProfile) {
    return runAction("save", async () => {
      if (profile === null) throw new Error("There is no profile to save.");
      setProfile(await saveProfile(profile.profile_id, reviewedProfile));
    });
  }

  function deleteSavedProfile() {
    return runAction("delete", async () => {
      if (profile === null) throw new Error("There is no profile to delete.");
      await deleteProfile(profile.profile_id);
      clearStoredProfileId();
      setProfile(null);
    });
  }

  function retryLoading() {
    setLoadVersion((currentVersion) => currentVersion + 1);
  }

  return {
    profile,
    isLoading,
    loadError,
    runningAction,
    actionError,
    uploadCv,
    saveReviewedProfile,
    deleteSavedProfile,
    retryLoading,
  };
}
