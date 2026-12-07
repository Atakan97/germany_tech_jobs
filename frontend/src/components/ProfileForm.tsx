import { useState, type FormEvent, type KeyboardEvent } from "react";
import { Plus, Trash2, X } from "lucide-react";
import type { CandidateProfile, ProfileRecord } from "../api/contracts";
import { formatDate } from "../format";
import type { ProfileAction } from "../hooks/useProfile";
import { Button } from "./ui/button";

const MAX_YEARS_OF_EXPERIENCE = 60;

interface ProfileFormProps {
  record: ProfileRecord;
  runningAction: ProfileAction | null;
  error: Error | null;
  onSave: (profile: CandidateProfile) => void;
  onDelete: () => void;
}

function describeMasking(masking: ProfileRecord["masking"]) {
  const replacedItems = [
    [masking.emails, "e-mail address", "e-mail addresses"],
    [masking.phone_numbers, "phone number", "phone numbers"],
    [masking.links, "link", "links"],
  ].flatMap(([count, singular, plural]) =>
    count === 0 ? [] : [`${count} ${count === 1 ? singular : plural}`],
  );
  if (replacedItems.length === 0)
    return "No e-mail addresses, phone numbers or links were found in your CV.";
  return `Replaced with placeholders before the analysis: ${replacedItems.join(
    ", ",
  )}.`;
}

function isSameName(first: string, second: string) {
  return first.trim().toLocaleLowerCase() === second.trim().toLocaleLowerCase();
}

export function ProfileForm({
  record,
  runningAction,
  error,
  onSave,
  onDelete,
}: ProfileFormProps) {
  const [skills, setSkills] = useState(record.profile.skills);
  const [languages, setLanguages] = useState(record.profile.languages);
  const [yearsText, setYearsText] = useState(
    record.profile.years_of_experience === null
      ? ""
      : String(record.profile.years_of_experience),
  );
  const [seniority, setSeniority] = useState(record.profile.seniority);
  const [locationsText, setLocationsText] = useState(
    record.profile.preferred_locations.join(", "),
  );
  const [remoteOnly, setRemoteOnly] = useState(record.profile.remote_only);
  const [newSkillName, setNewSkillName] = useState("");
  const [newLanguageName, setNewLanguageName] = useState("");
  const [newLanguageLevel, setNewLanguageLevel] = useState("");
  const [formProblem, setFormProblem] = useState<string | null>(null);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);
  const isBusy = runningAction !== null;
  const isDraft = record.status === "draft";

  function addSkill() {
    const name = newSkillName.trim();
    if (name === "") return;
    if (skills.some((skill) => isSameName(skill.name, name))) {
      setFormProblem(`${name} is already in your skills.`);
      return;
    }
    setSkills([...skills, { name, evidence: null }]);
    setNewSkillName("");
    setFormProblem(null);
  }

  function addLanguage() {
    const language = newLanguageName.trim();
    if (language === "") return;
    if (languages.some((item) => isSameName(item.language, language))) {
      setFormProblem(`${language} is already in your languages.`);
      return;
    }
    const level = newLanguageLevel.trim();
    setLanguages([
      ...languages,
      { language, level: level === "" ? null : level, evidence: null },
    ]);
    setNewLanguageName("");
    setNewLanguageLevel("");
    setFormProblem(null);
  }

  // Enter in an "add" field adds the item. It does not save the whole form.
  function addOnEnter(event: KeyboardEvent<HTMLInputElement>, add: () => void) {
    if (event.key !== "Enter") return;
    event.preventDefault();
    add();
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedYears = yearsText.trim();
    const years = trimmedYears === "" ? null : Number(trimmedYears);
    if (
      years !== null &&
      (!Number.isInteger(years) || years < 0 || years > MAX_YEARS_OF_EXPERIENCE)
    ) {
      setFormProblem(
        `Years of experience must be a whole number from 0 to ${MAX_YEARS_OF_EXPERIENCE}.`,
      );
      return;
    }
    setFormProblem(null);
    onSave({
      skills,
      languages,
      years_of_experience: years,
      seniority,
      preferred_locations: locationsText
        .split(",")
        .map((location) => location.trim())
        .filter((location) => location !== ""),
      remote_only: remoteOnly,
    });
  }

  return (
    <form className="cv-profile" onSubmit={handleSubmit}>
      <div className="cv-panel-heading">
        <span className="eyebrow">
          {isDraft ? "REVIEW YOUR PROFILE" : "YOUR PROFILE"}
        </span>
        <h2>{isDraft ? "Check what the AI found." : "Your CV profile."}</h2>
        <p>
          {isDraft
            ? "Remove wrong skills, add missing ones and set your preferences. The profile is only saved when you press the save button."
            : `Saved on ${formatDate(
                record.updated_at,
              )}. It is deleted automatically after ${formatDate(
                record.expires_at,
              )}.`}
        </p>
        <p className="cv-fineprint">{describeMasking(record.masking)}</p>
      </div>

      <section className="cv-section" aria-labelledby="skills-heading">
        <h3 id="skills-heading">Skills ({skills.length})</h3>
        {skills.length === 0 && (
          <p className="cv-fineprint">No skills yet. Add your skills below.</p>
        )}
        <ul className="chip-list">
          {skills.map((skill) => (
            <li
              className="chip"
              key={skill.name}
              title={
                skill.evidence === null
                  ? "Added by you"
                  : `From your CV: ${skill.evidence}`
              }
            >
              {skill.name}
              <button
                type="button"
                aria-label={`Remove ${skill.name}`}
                onClick={() =>
                  setSkills(skills.filter((item) => item !== skill))
                }
              >
                <X size={13} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
        <div className="add-row">
          <input
            className="text-input"
            aria-label="Add a skill"
            placeholder="Add a skill, e.g. Docker"
            value={newSkillName}
            maxLength={100}
            onChange={(event) => setNewSkillName(event.target.value)}
            onKeyDown={(event) => addOnEnter(event, addSkill)}
          />
          <Button
            variant="outline"
            onClick={addSkill}
            leftIcon={<Plus size={15} aria-hidden="true" />}
          >
            Add skill
          </Button>
        </div>
      </section>

      <section className="cv-section" aria-labelledby="languages-heading">
        <h3 id="languages-heading">Languages ({languages.length})</h3>
        <ul className="chip-list">
          {languages.map((item) => (
            <li
              className="chip"
              key={item.language}
              title={
                item.evidence === null
                  ? "Added by you"
                  : `From your CV: ${item.evidence}`
              }
            >
              {item.language}
              {item.level !== null && ` · ${item.level}`}
              <button
                type="button"
                aria-label={`Remove ${item.language}`}
                onClick={() =>
                  setLanguages(languages.filter((other) => other !== item))
                }
              >
                <X size={13} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
        <div className="add-row">
          <input
            className="text-input"
            aria-label="Language"
            placeholder="Language, e.g. German"
            value={newLanguageName}
            maxLength={100}
            onChange={(event) => setNewLanguageName(event.target.value)}
            onKeyDown={(event) => addOnEnter(event, addLanguage)}
          />
          <input
            className="text-input"
            aria-label="Language level (optional)"
            placeholder="Level, e.g. B2"
            value={newLanguageLevel}
            maxLength={100}
            onChange={(event) => setNewLanguageLevel(event.target.value)}
            onKeyDown={(event) => addOnEnter(event, addLanguage)}
          />
          <Button
            variant="outline"
            onClick={addLanguage}
            leftIcon={<Plus size={15} aria-hidden="true" />}
          >
            Add language
          </Button>
        </div>
      </section>

      <section className="cv-section" aria-labelledby="preferences-heading">
        <h3 id="preferences-heading">Experience and preferences</h3>
        <div className="cv-grid">
          <label className="cv-field">
            Years of professional experience
            <input
              className="text-input"
              type="number"
              inputMode="numeric"
              min={0}
              max={MAX_YEARS_OF_EXPERIENCE}
              placeholder="Not sure"
              value={yearsText}
              onChange={(event) => setYearsText(event.target.value)}
            />
          </label>
          <label className="cv-field">
            Experience level
            <select
              className="text-input"
              value={seniority}
              onChange={(event) =>
                setSeniority(event.target.value as typeof seniority)
              }
            >
              <option value="junior">Junior</option>
              <option value="mid">Mid-level</option>
              <option value="senior">Senior</option>
            </select>
          </label>
          <label className="cv-field cv-grid-wide">
            Preferred locations (separated by commas)
            <input
              className="text-input"
              placeholder="e.g. Berlin, Hamburg"
              value={locationsText}
              onChange={(event) => setLocationsText(event.target.value)}
            />
          </label>
        </div>
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={remoteOnly}
            onChange={(event) => setRemoteOnly(event.target.checked)}
          />
          I only want remote roles
        </label>
      </section>

      {formProblem !== null && (
        <p className="cv-problem" role="alert">
          {formProblem}
        </p>
      )}
      {error !== null && (
        <p className="cv-problem" role="alert">
          {error.message}
        </p>
      )}

      <p className="cv-fineprint">
        {isDraft
          ? "Save your profile to see the roles that match it."
          : "The matching roles are listed below. They update when you save changes."}
      </p>

      <div className="cv-actions">
        <Button
          type="submit"
          variant="default"
          loading={runningAction === "save"}
          disabled={isBusy}
        >
          {runningAction === "save"
            ? "Saving…"
            : isDraft
            ? "Save profile"
            : "Update profile"}
        </Button>
        {isConfirmingDelete ? (
          <span
            className="cv-delete-confirm"
            role="group"
            aria-label="Confirm delete"
          >
            Delete this profile for good?
            <Button
              variant="destructive"
              size="sm"
              onClick={onDelete}
              loading={runningAction === "delete"}
              disabled={isBusy}
              leftIcon={<Trash2 size={15} aria-hidden="true" />}
              leftIconMotion="trash"
            >
              Yes, delete
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setIsConfirmingDelete(false)}
              disabled={isBusy}
            >
              Cancel
            </Button>
          </span>
        ) : (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setIsConfirmingDelete(true)}
            disabled={isBusy}
            leftIcon={<Trash2 size={14} aria-hidden="true" />}
            leftIconMotion="trash"
          >
            Delete my CV data
          </Button>
        )}
      </div>
    </form>
  );
}
