import { ArrowUpRight, Check, Quote, Sparkles } from "lucide-react";
import type {
  AnalysisResponse,
  JobAnalysis,
  Skill,
  SkillGroup,
} from "../api/contracts";
import { formatExperience } from "../format";

function SkillList({ title, skills }: { title: string; skills: Skill[] }) {
  return (
    <section className="analysis-section">
      <h3>
        {title}
        <span className="count-label" aria-hidden="true">
          {skills.length}
        </span>
      </h3>
      {skills.length === 0 ? (
        <p className="muted">None explicitly identified.</p>
      ) : (
        <div className="skill-list">
          {skills.map((skill) => (
            <details className="evidence-item" key={skill.name}>
              <summary>
                <span>
                  <Check size={14} aria-hidden="true" />
                  {skill.name}
                </span>
                <Quote size={14} aria-hidden="true" />
              </summary>
              <blockquote>{skill.evidence}</blockquote>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}

function SkillGroups({
  kind,
  groups,
}: {
  kind: SkillGroup["kind"];
  groups: SkillGroup[];
}) {
  const matchingGroups = groups.filter((group) => group.kind === kind);
  if (matchingGroups.length === 0) return null;

  return (
    <section className="analysis-section">
      <h3>
        {kind === "examples"
          ? "Technology examples"
          : "Alternative technologies"}
      </h3>
      <p className="muted">
        {kind === "examples"
          ? "These illustrate broader experience. Each technology is not a separate requirement."
          : "At least one technology in each group is enough."}
      </p>
      <div className="skill-list">
        {matchingGroups.map((group) => (
          <details
            className="evidence-item"
            key={group.skills.join(",") + group.evidence}
          >
            <summary>
              <span>
                {group.skills.join(kind === "alternatives" ? " or " : ", ")}
              </span>
              <span className="language-requirement">
                {group.requirement === "required"
                  ? "Required experience"
                  : "Preferred experience"}
              </span>
            </summary>
            <blockquote>{group.evidence}</blockquote>
          </details>
        ))}
      </div>
    </section>
  );
}

const workModeLabels: Record<JobAnalysis["remote"]["mode"], string> = {
  remote: "Remote",
  hybrid: "Hybrid",
  onsite: "On-site",
  unspecified: "Not specified",
};
const seniorityLabels: Record<JobAnalysis["seniority"]["level"], string> = {
  intern: "Internship",
  working_student: "Working student",
  junior: "Junior",
  mid: "Mid-level",
  senior: "Senior",
  lead: "Lead",
  unspecified: "Not specified",
};
const languageLabels = {
  required: "Required",
  preferred: "Preferred",
  not_required: "Not required",
  mentioned: "Mentioned",
};

export function AnalysisResults({ response }: { response: AnalysisResponse }) {
  const result = response.result;
  if (response.status !== "completed" || result?.analysis == null) {
    throw new Error("AnalysisResults needs a completed analysis.");
  }
  const analysis = result.analysis;
  const modelName = result.model.replace("@cf/openai/", "").toUpperCase();

  return (
    <div className="analysis-results">
      <div className="analysis-intro">
        <span className="section-icon">
          <Sparkles size={18} aria-hidden="true" />
        </span>
        <div>
          <h3>A closer look at this role</h3>
          <p>Open any requirement to see the supporting excerpt.</p>
        </div>
      </div>
      <div className="analysis-facts">
        <div>
          <span>Experience</span>
          <strong>{formatExperience(analysis.experience)}</strong>
        </div>
        <div>
          <span>Work arrangement</span>
          <strong>{workModeLabels[analysis.remote.mode]}</strong>
        </div>
        <div>
          <span>Seniority</span>
          <strong>{seniorityLabels[analysis.seniority.level]}</strong>
        </div>
      </div>
      <SkillList title="Required skills" skills={analysis.required_skills} />
      <SkillList title="Nice to have" skills={analysis.preferred_skills} />
      <SkillGroups kind="examples" groups={analysis.skill_groups} />
      <SkillGroups kind="alternatives" groups={analysis.skill_groups} />
      <section className="analysis-section">
        <h3>Languages</h3>
        {analysis.languages.length === 0 ? (
          <p className="muted">No languages explicitly identified.</p>
        ) : (
          <div className="skill-list">
            {analysis.languages.map((language) => (
              <details className="evidence-item" key={language.language}>
                <summary>
                  <span>
                    {language.language}
                    {language.level !== null && <small>{language.level}</small>}
                  </span>
                  <span className="language-requirement">
                    {languageLabels[language.requirement]}
                  </span>
                </summary>
                <blockquote>{language.evidence}</blockquote>
              </details>
            ))}
          </div>
        )}
      </section>
      {(analysis.experience !== null ||
        analysis.remote.evidence !== null ||
        analysis.seniority.evidence !== null) && (
        <section className="analysis-section">
          <h3>More source context</h3>
          {analysis.experience !== null && (
            <details className="evidence-item">
              <summary>
                Experience requirement
                <Quote size={14} aria-hidden="true" />
              </summary>
              <blockquote>{analysis.experience.evidence}</blockquote>
            </details>
          )}
          {analysis.remote.evidence !== null && (
            <details className="evidence-item">
              <summary>
                Work arrangement
                <Quote size={14} aria-hidden="true" />
              </summary>
              <blockquote>{analysis.remote.evidence}</blockquote>
            </details>
          )}
          {analysis.remote.locations.length > 0 && (
            <p className="remote-regions">
              Remote regions: {analysis.remote.locations.join(", ")}
            </p>
          )}
          {analysis.seniority.evidence !== null && (
            <details className="evidence-item">
              <summary>
                Seniority from the title
                <Quote size={14} aria-hidden="true" />
              </summary>
              <blockquote>{analysis.seniority.evidence}</blockquote>
            </details>
          )}
        </section>
      )}
      <p className="analysis-footnote">
        <Sparkles size={13} aria-hidden="true" />
        {modelName} via Cloudflare <span>·</span> AI-assisted reading; check the
        original posting.
        <ArrowUpRight size={13} aria-hidden="true" />
      </p>
    </div>
  );
}
