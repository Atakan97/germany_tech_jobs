import type { KeyboardEvent } from "react";

export type SearchMode = "manual" | "cv";

const searchModes: { mode: SearchMode; label: string }[] = [
  { mode: "manual", label: "Manual search" },
  { mode: "cv", label: "CV match" },
];

// The page panel below the tabs uses this id for aria-controls.
export const searchModePanelId = "roles";

export function getSearchModeTabId(mode: SearchMode) {
  return `${mode}-search-mode-tab`;
}

interface SearchModeTabsProps {
  mode: SearchMode;
  onChange: (mode: SearchMode) => void;
}

export function SearchModeTabs({ mode, onChange }: SearchModeTabsProps) {
  // Arrow keys move between the two tabs, like in the role information tabs.
  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const otherMode: SearchMode = mode === "manual" ? "cv" : "manual";
    onChange(otherMode);
    document.getElementById(getSearchModeTabId(otherMode))?.focus();
  }

  return (
    <div
      className="role-tabs mode-tabs"
      role="tablist"
      aria-label="Search mode"
    >
      {searchModes.map((option) => (
        <button
          key={option.mode}
          type="button"
          role="tab"
          id={getSearchModeTabId(option.mode)}
          aria-controls={searchModePanelId}
          aria-selected={mode === option.mode}
          tabIndex={mode === option.mode ? 0 : -1}
          onClick={() => onChange(option.mode)}
          onKeyDown={handleKeyDown}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
