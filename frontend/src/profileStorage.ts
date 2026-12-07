// The browser remembers the id of the saved CV profile. This app has no user accounts,
// so this id is the only link between this browser and its profile on the server.
const PROFILE_ID_KEY = "germany-tech-jobs.profile-id";

export function readStoredProfileId(): string | null {
  return window.localStorage.getItem(PROFILE_ID_KEY);
}

export function storeProfileId(profileId: string) {
  window.localStorage.setItem(PROFILE_ID_KEY, profileId);
}

export function clearStoredProfileId() {
  window.localStorage.removeItem(PROFILE_ID_KEY);
}
