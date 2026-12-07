import type { MatchLabel } from "./api/contracts";

// The labels that the user sees. The API sends "strong", "medium" or "weak".
export const matchLabelText: Record<MatchLabel, string> = {
  strong: "Strong",
  medium: "Medium",
  weak: "Weak",
};
