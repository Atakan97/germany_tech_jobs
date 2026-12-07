import { useProfile } from "../hooks/useProfile";
import { CvUploadForm } from "./CvUploadForm";
import { ErrorMessage } from "./ErrorMessage";
import { JobMatchList } from "./JobMatchList";
import { ProfileForm } from "./ProfileForm";

// This panel is only shown in the CV match mode, so the profile is only read when the user opens it.
export function CvMatchPanel() {
  const profileState = useProfile();
  const { profile } = profileState;

  return (
    <>
      <section className="cv-panel" aria-label="CV match">
        {profileState.isLoading && (
          <div
            className="detail-skeleton"
            role="status"
            aria-label="Loading your profile"
          >
            <span className="skeleton skeleton-title" />
            <span className="skeleton skeleton-line" />
            <span className="skeleton skeleton-paragraph" />
          </div>
        )}
        {!profileState.isLoading && profileState.loadError !== null && (
          <ErrorMessage
            title="Your profile couldn't load"
            error={profileState.loadError}
            onRetry={profileState.retryLoading}
          />
        )}
        {!profileState.isLoading &&
          profileState.loadError === null &&
          profile === null && (
            <CvUploadForm
              isUploading={profileState.runningAction === "upload"}
              error={profileState.actionError}
              onUpload={(cvFile, consent) =>
                void profileState.uploadCv(cvFile, consent)
              }
            />
          )}
        {profile !== null && (
          <ProfileForm
            // A new key starts the form again from the saved values.
            key={`${profile.profile_id}-${profile.updated_at}`}
            record={profile}
            runningAction={profileState.runningAction}
            error={profileState.actionError}
            onSave={(reviewedProfile) =>
              void profileState.saveReviewedProfile(reviewedProfile)
            }
            onDelete={() => void profileState.deleteSavedProfile()}
          />
        )}
      </section>
      {profile !== null && profile.status === "confirmed" && (
        <JobMatchList
          // The matches are read again when the saved profile changes.
          key={`${profile.profile_id}-${profile.updated_at}`}
          profileId={profile.profile_id}
        />
      )}
    </>
  );
}
