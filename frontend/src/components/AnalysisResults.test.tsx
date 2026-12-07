import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AnalysisResults } from "./AnalysisResults";
import { completedAnalysis } from "../test/fixtures";

describe("requirement groups", () => {
  it("shows examples and alternatives separately from individual requirements", async () => {
    const response = completedAnalysis("first");
    const analysis = response.result?.analysis;
    if (analysis == null)
      throw new Error("This test needs a completed analysis.");
    analysis.skill_groups = [
      {
        kind: "examples",
        requirement: "required",
        skills: [".NET MAUI", "Android", "iOS"],
        evidence:
          "Mobile experience (e.g. .NET MAUI, Android, iOS) is required.",
      },
      {
        kind: "alternatives",
        requirement: "preferred",
        skills: ["React", "Vue.js"],
        evidence: "React or Vue.js experience is a plus.",
      },
    ];
    const user = userEvent.setup();
    render(<AnalysisResults response={response} />);
    const requiredSection = screen.getByRole("heading", {
      name: "Required skills",
    }).parentElement;
    if (requiredSection === null)
      throw new Error("The required section is missing.");
    expect(
      within(requiredSection).queryByText(/Android/),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Technology examples" }),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", { name: "Alternative technologies" }),
    ).toBeVisible();
    await user.click(screen.getByText("React or Vue.js"));
    expect(
      screen.getByText("React or Vue.js experience is a plus."),
    ).toBeVisible();
    expect(
      screen.getByText("At least one technology in each group is enough."),
    ).toBeVisible();
  });

  it("does not show group sections when the posting has no groups", () => {
    render(<AnalysisResults response={completedAnalysis("first")} />);
    expect(
      screen.queryByRole("heading", { name: "Technology examples" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Alternative technologies" }),
    ).not.toBeInTheDocument();
  });
});
