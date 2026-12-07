// The values of the search form. The server receives these values as query parameters.
export type SenioritySelection = "any" | "junior" | "mid";

export type JobSearchFilters = {
  keywords: string;
  location: string;
  remoteOnly: boolean;
  seniority: SenioritySelection;
  postedWithinDays: number;
};

export const defaultJobSearchFilters: JobSearchFilters = {
  keywords: "",
  location: "",
  remoteOnly: false,
  seniority: "any",
  postedWithinDays: 7,
};
