import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowDown,
  ArrowUpRight,
  BriefcaseBusiness,
  MapPin,
  Moon,
  RefreshCw,
  Search,
  Sparkles,
  Sun,
} from "lucide-react";
import { CompanyMark } from "./components/CompanyMark";
import { ErrorMessage } from "./components/ErrorMessage";
import { JobWorkspace } from "./components/JobWorkspace";
import { CvMatchPanel } from "./components/CvMatchPanel";
import { Button } from "./components/ui/button";
import {
  SearchModeTabs,
  getSearchModeTabId,
  searchModePanelId,
  type SearchMode,
} from "./components/SearchModeTabs";
import { StatusBadge, statusLabels } from "./components/StatusBadge";
import { useJobs } from "./hooks/useJobs";
import {
  defaultJobSearchFilters,
  type JobSearchFilters,
  type SenioritySelection,
} from "./searchFilters";

export default function App() {
  const board = useJobs();
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const savedTheme = window.localStorage.getItem("germany-tech-jobs-theme");
    return savedTheme === "dark" ? "dark" : "light";
  });
  const [isHowItWorksPage, setIsHowItWorksPage] = useState(
    () => window.location.hash === "#how-it-works",
  );
  // The manual search state stays in this component, so it is kept when the user changes the mode.
  const [searchMode, setSearchMode] = useState<SearchMode>("manual");
  // The form values change while the user types. They are sent to the server on "Search".
  const [draftFilters, setDraftFilters] = useState(defaultJobSearchFilters);
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedJobKey, setSelectedJobKey] = useState<string | null>(null);
  // The analysis status is not saved with the job, so only the loaded roles can be filtered by it.
  const visibleJobs = board.jobs.filter(
    (job) => statusFilter === "all" || job.analysis_status === statusFilter,
  );
  const selectedJob =
    board.jobs.find((job) => job.dedupe_key === selectedJobKey) ??
    visibleJobs[0];

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("germany-tech-jobs-theme", theme);
  }, [theme]);

  useEffect(() => {
    const syncPage = () =>
      setIsHowItWorksPage(window.location.hash === "#how-it-works");
    window.addEventListener("hashchange", syncPage);
    return () => window.removeEventListener("hashchange", syncPage);
  }, []);

  function changeDraftFilter<Name extends keyof JobSearchFilters>(
    name: Name,
    value: JobSearchFilters[Name],
  ) {
    setDraftFilters({ ...draftFilters, [name]: value });
  }

  function handleSearchSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    board.applyFilters(draftFilters);
    setSelectedJobKey(null);
  }

  function clearFilters() {
    setDraftFilters(defaultJobSearchFilters);
    setStatusFilter("all");
    board.applyFilters(defaultJobSearchFilters);
    setSelectedJobKey(null);
  }

  return (
    <>
      <a className="skip-link" href="#roles">
        Skip to opportunities
      </a>
      <header className="site-header">
        <div className="header-inner">
          <a
            className="brand"
            href="#roles"
            aria-label="Germany Tech Jobs home"
          >
            <img
              className="brand-logo"
              src={
                theme === "dark"
                  ? "/germany-tech-jobs-logo-dark.png"
                  : "/germany-tech-jobs-logo.png"
              }
              alt="Germany Tech Jobs"
            />
          </a>
          <nav aria-label="Main navigation">
            <a href="#roles" className="nav-link" aria-current={!isHowItWorksPage ? "page" : undefined}>
              Job Search
            </a>
            <a href="#how-it-works" className="nav-link" aria-current={isHowItWorksPage ? "page" : undefined}>
              How it works
            </a>
          </nav>
          <Button
            variant="outline"
            size="icon"
            className="theme-toggle"
            aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
            title={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
            onClick={() =>
              setTheme((currentTheme) =>
                currentTheme === "light" ? "dark" : "light",
              )
            }
          >
            {theme === "light" ? (
              <Moon size={17} aria-hidden="true" />
            ) : (
              <Sun size={17} aria-hidden="true" />
            )}
          </Button>
        </div>
      </header>
      <main className="page-shell">
        {isHowItWorksPage ? (
          <div className="how-page">
            <section className="how-page-intro">
              <p className="eyebrow">A CLEARER WAY TO FIND YOUR NEXT ROLE</p>
              <h1>How Germany Tech Jobs works</h1>
              <p className="intro-description">Find relevant technology roles, understand what each one asks for, and decide where to focus your time.</p>
            </section>
            <section className="how-steps" aria-label="How to use the site">
              <article className="how-step"><span className="eyebrow">01 · FIND ROLES</span><h2>Search your way</h2><p>Search opportunities by title, skills, company, or location. Narrow the list by seniority, publication date, remote work, and analysis status.</p></article>
              <article className="how-step"><span className="eyebrow">02 · REVIEW THE POSTING</span><h2>Start with the source</h2><p>Open a role to read its available description, location, and source link. The employer’s original posting remains the definitive source for role details.</p></article>
              <article className="how-step"><span className="eyebrow">03 · UNDERSTAND REQUIREMENTS</span><h2>Use AI as a reading aid</h2><p>Request an analysis to see extracted requirements and the posting excerpts that support them. Review the evidence yourself; generated analysis can miss context.</p></article>
              <article className="how-step"><span className="eyebrow">04 · CHECK YOUR FIT</span><h2>Compare roles with your CV</h2><p>Add a CV profile in the matching view to compare your skills and experience with available roles, then inspect the match details to guide your next step.</p></article>
            </section>
            <section className="how-page-note"><h2>A little context goes a long way.</h2><p>Job descriptions and AI summaries are there to help you explore. Confirm requirements, availability, and application details with the employer before applying.</p><Button asChild variant="gold" rightIcon={<ArrowUpRight size={15} aria-hidden="true" />} rightIconMotion="arrow"><a href="#roles">Browse opportunities</a></Button></section>
          </div>
        ) : (
          <>
            <section className="page-intro">
              <div>
                <p className="eyebrow">SOFTWARE CAREERS · GERMANY</p>
                <h1>
                  <em>Find your next role in Germany.</em>
                </h1>
                <p className="intro-description">
                  Explore opportunities, understand the requirements. Find a role that is best for you.
                </p>
              </div>
              <Button
                variant="gold"
                onClick={board.refresh}
                loading={board.isLoading}
                leftIcon={<RefreshCw size={15} aria-hidden="true" />}
              >
                Refresh roles
              </Button>
            </section>
            <SearchModeTabs mode={searchMode} onChange={setSearchMode} />
            <div
              role="tabpanel"
              id={searchModePanelId}
              className="mode-panel"
              aria-labelledby={getSearchModeTabId(searchMode)}
            >
              {searchMode === "cv" ? (
                <CvMatchPanel />
              ) : (
                <div className="board" data-has-selection={selectedJobKey !== null}>
                  <aside className="jobs-sidebar" aria-label="Job opportunities">
                    <div className="list-heading">
                      <h2>
                        Opportunities
                        <span className="count-label" aria-hidden="true">
                          {board.totalCount}
                        </span>
                      </h2>
                      <span className="list-heading-note">YOUR SEARCH SPACE</span>
                    </div>
                    <form
                      className="list-controls"
                      aria-label="Search filters"
                      onSubmit={handleSearchSubmit}
                    >
                      <label className="search-field">
                        <Search size={17} aria-hidden="true" />
                        <span className="sr-only">Keywords</span>
                        <input
                          value={draftFilters.keywords}
                          onChange={(event) =>
                            changeDraftFilter("keywords", event.target.value)
                          }
                          placeholder="Keywords, e.g. python, docker"
                        />
                      </label>
                      <label className="search-field">
                        <MapPin size={17} aria-hidden="true" />
                        <span className="sr-only">Location</span>
                        <input
                          value={draftFilters.location}
                          onChange={(event) =>
                            changeDraftFilter("location", event.target.value)
                          }
                          placeholder="City or region"
                        />
                      </label>
                      <div className="filter-row">
                        <label htmlFor="seniority-filter">Level</label>
                        <select
                          id="seniority-filter"
                          value={draftFilters.seniority}
                          onChange={(event) =>
                            changeDraftFilter(
                              "seniority",
                              event.target.value as SenioritySelection,
                            )
                          }
                        >
                          <option value="any">Any level</option>
                          <option value="junior">Junior</option>
                          <option value="mid">Mid-level</option>
                        </select>
                      </div>
                      <div className="filter-row">
                        <label htmlFor="publication-period">Published</label>
                        <select
                          id="publication-period"
                          value={draftFilters.postedWithinDays}
                          onChange={(event) =>
                            changeDraftFilter(
                              "postedWithinDays",
                              Number(event.target.value),
                            )
                          }
                        >
                          <option value="1">Last 24 hours</option>
                          <option value="3">Last 3 days</option>
                          <option value="7">Last 7 days</option>
                        </select>
                      </div>
                      <label className="checkbox-row">
                        <input
                          type="checkbox"
                          checked={draftFilters.remoteOnly}
                          onChange={(event) =>
                            changeDraftFilter("remoteOnly", event.target.checked)
                          }
                        />
                        Remote only
                      </label>
                      <div className="form-actions">
                        <Button
                          type="submit"
                          variant="gold"
                          leftIcon={<Search size={15} aria-hidden="true" />}
                        >
                          Search
                        </Button>
                        <Button
                          variant="link"
                          size="sm"
                          onClick={clearFilters}
                        >
                          Clear filters
                        </Button>
                      </div>
                      <div className="filter-row">
                        <label htmlFor="analysis-filter">Analysis</label>
                        <select
                          id="analysis-filter"
                          value={statusFilter}
                          onChange={(event) => setStatusFilter(event.target.value)}
                        >
                          <option value="all">All statuses</option>
                          {Object.entries(statusLabels).map(([status, label]) => (
                            <option value={status} key={status}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <p className="search-scope">
                        The search covers all saved roles. The analysis filter
                        covers only the {board.jobs.length} loaded roles.
                      </p>
                    </form>
                    {board.error !== null && (
                      <ErrorMessage
                        title="Your roles couldn't load"
                        error={board.error}
                        onRetry={board.retry}
                      />
                    )}
                    <div className="job-list" aria-busy={board.isLoading}>
                      {board.isLoading && !board.hasLoaded && (
                        <div
                          className="list-skeleton"
                          role="status"
                          aria-label="Loading opportunities"
                        >
                          {[1, 2, 3].map((item) => (
                            <div className="skeleton-card" key={item}>
                              <span className="skeleton skeleton-short" />
                              <span className="skeleton skeleton-line" />
                              <span className="skeleton skeleton-short" />
                            </div>
                          ))}
                        </div>
                      )}
                      {visibleJobs.map((job) => (
                        <button
                          type="button"
                          className="job-card"
                          key={job.dedupe_key}
                          data-selected={selectedJob?.dedupe_key === job.dedupe_key}
                          aria-pressed={selectedJob?.dedupe_key === job.dedupe_key}
                          onClick={() => setSelectedJobKey(job.dedupe_key)}
                        >
                          <div className="job-card-company">
                            <CompanyMark company={job.company} />
                            <span>{job.company || "Company not specified"}</span>
                            <ArrowUpRight size={15} aria-hidden="true" />
                          </div>
                          <h3>{job.title}</h3>
                          <p className="job-card-location">
                            <MapPin size={13} aria-hidden="true" />
                            {job.location || "Location not specified"}
                          </p>
                          <div className="job-card-bottom">
                            <StatusBadge status={job.analysis_status} />
                          </div>
                        </button>
                      ))}
                      {board.hasLoaded && visibleJobs.length === 0 && (
                        <div className="list-empty">
                          <h3>
                            {board.jobs.length === 0
                              ? "No roles match your search"
                              : "No loaded roles match"}
                          </h3>
                          <p>
                            {board.jobs.length === 0
                              ? "Please try different keywords or a longer period. Only the last seven days are kept."
                              : "Please change the analysis filter or load more roles to expand the list."}
                          </p>
                          <Button
                            variant="link"
                            size="sm"
                            onClick={clearFilters}
                          >
                            Clear filters
                          </Button>
                        </div>
                      )}
                      {board.nextOffset !== null && (
                        <Button
                          variant="secondary"
                          className="load-more"
                          onClick={board.loadMore}
                          loading={board.isLoading}
                          disabled={board.isLoading || board.error !== null}
                          rightIcon={<ArrowDown size={16} aria-hidden="true" />}
                          rightIconMotion="download"
                        >
                          {board.isLoading
                            ? "Loading more roles…"
                            : "Load more roles"}
                        </Button>
                      )}
                    </div>
                    <p className="list-footer">
                      {visibleJobs.length} shown · {board.jobs.length} of{" "}
                      {board.totalCount} loaded
                      {board.nextOffset === null && board.hasLoaded
                        ? " · All pages loaded"
                        : ""}
                    </p>
                  </aside>
                  {selectedJob !== undefined ? (
                    <JobWorkspace
                      key={selectedJob.dedupe_key}
                      jobKey={selectedJob.dedupe_key}
                      onBack={() => setSelectedJobKey(null)}
                      onActivate={() => setSelectedJobKey(selectedJob.dedupe_key)}
                      onStatusChange={board.updateAnalysisStatus}
                    />
                  ) : (
                    <section className="workspace-placeholder">
                      <p className="workspace-placeholder-message">
                        Select an opportunity to read the posting and explore its
                        requirements.
                      </p>
                    </section>
                  )}
                </div>
              )}
            </div>
            {/* Old inline help content moved to the dedicated How it works page. */}
            <section className="how-it-works" id="how-it-works" hidden>
              <div>
                <Sparkles size={19} aria-hidden="true" />
                <h2>A little context goes a long way.</h2>
              </div>
              <p>
                Browse a role, request an analysis, and check the excerpts behind
                each requirement. AI is a reading aid — the original posting is your
                source of truth.
              </p>
            </section>
          </>
        )}
      </main>
      <footer className="site-footer">
        <span>© 2026 Germany Tech Jobs</span>
      </footer>
    </>
  );
}
