import { useRef, useState, type KeyboardEvent } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  BriefcaseBusiness,
  MapPin,
  RotateCcw,
  Sparkles,
  Wallet,
} from "lucide-react";
import type { AnalysisStatus } from "../api/contracts";
import { formatDate, formatSalary } from "../format";
import { useJobAnalysis } from "../hooks/useJobAnalysis";
import { useJobDetail } from "../hooks/useJobDetail";
import { AnalysisPanel } from "./AnalysisPanel";
import { CompanyMark } from "./CompanyMark";
import { ErrorMessage } from "./ErrorMessage";
import { StatusBadge } from "./StatusBadge";
import { Button } from "./ui/button";

interface JobWorkspaceProps {
  jobKey: string;
  onBack: () => void;
  onActivate: () => void;
  onStatusChange: (jobKey: string, status: AnalysisStatus) => void;
}

export function JobWorkspace({
  jobKey,
  onBack,
  onActivate,
  onStatusChange,
}: JobWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<"overview" | "analysis">(
    "overview",
  );
  const overviewTab = useRef<HTMLButtonElement>(null);
  const analysisTab = useRef<HTMLButtonElement>(null);
  const details = useJobDetail(jobKey);
  const analysis = useJobAnalysis(
    jobKey,
    activeTab === "analysis",
    onStatusChange,
  );
  const job = details.job;

  function changeTab(tab: "overview" | "analysis") {
    onActivate();
    setActiveTab(tab);
  }

  function handleTabKey(event: KeyboardEvent<HTMLButtonElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const nextTab =
      event.key === "Home"
        ? "overview"
        : event.key === "End"
        ? "analysis"
        : activeTab === "overview"
        ? "analysis"
        : "overview";
    changeTab(nextTab);
    if (nextTab === "overview") overviewTab.current?.focus();
    else analysisTab.current?.focus();
  }

  function startAnalysis() {
    changeTab("analysis");
    details.refresh();
    void analysis.requestAnalysis(analysis.analysis?.status === "failed");
  }

  function refreshRole() {
    details.refresh();
    analysis.refresh();
  }

  return (
    <section className="job-workspace" aria-label="Selected role">
      <div className="workspace-topline">
        <Button
          variant="ghost"
          size="sm"
          className="mobile-back"
          onClick={onBack}
          leftIcon={<ArrowLeft size={15} aria-hidden="true" />}
        >
          All roles
        </Button>
        <span className="eyebrow">THE OPPORTUNITY</span>
        <Button
          variant="ghost"
          size="icon"
          onClick={refreshRole}
          aria-label="Refresh selected role"
          title="Refresh this role"
        >
          <RotateCcw size={16} aria-hidden="true" />
        </Button>
      </div>
      {details.error !== null && (
        <ErrorMessage
          title="The role couldn't load"
          error={details.error}
          onRetry={details.refresh}
        />
      )}
      {details.isLoading && job === null && (
        <div
          className="detail-skeleton"
          role="status"
          aria-label="Loading role details"
        >
          <span className="skeleton skeleton-square" />
          <span className="skeleton skeleton-title" />
          <span className="skeleton skeleton-line" />
          <span className="skeleton skeleton-paragraph" />
        </div>
      )}
      {job !== null && (
        <>
          <div className="role-heading">
            <CompanyMark company={job.company} />
            <div>
              <p className="employer">
                {job.company || "Company not specified"}
              </p>
              <p className="source-label">Via {job.source}</p>
            </div>
          </div>
          <h2 className="role-title">{job.title}</h2>
          <div className="role-location">
            <MapPin size={16} aria-hidden="true" />
            {job.location || "Location not specified"}
            {job.remote_guess && (
              <span className="remote-label">Remote mentioned</span>
            )}
          </div>
          <div className="role-actions">
            {job.source_link_status === "unavailable" ? (
              <span className="source-link-unavailable" role="status">
                Kaynak bağlantısı kullanılamıyor
              </span>
            ) : /^https?:\/\//i.test(job.job_link.trim()) ? (
              <Button
                asChild
                variant="default"
                rightIcon={<ArrowUpRight size={16} aria-hidden="true" />}
                rightIconMotion="arrow"
              >
                <a
                  href={job.job_link.trim()}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  View source posting
                </a>
              </Button>
            ) : (
              <span className="muted">Source link not available</span>
            )}
            {analysis.analysis !== null && (
              <StatusBadge status={analysis.analysis.status} />
            )}
          </div>
          <div
            className="role-tabs"
            role="tablist"
            aria-label="Role information"
          >
            <button
              type="button"
              role="tab"
              id="overview-tab"
              ref={overviewTab}
              aria-controls="overview-panel"
              aria-selected={activeTab === "overview"}
              tabIndex={activeTab === "overview" ? 0 : -1}
              onClick={() => changeTab("overview")}
              onKeyDown={handleTabKey}
            >
              Overview
            </button>
            <button
              type="button"
              role="tab"
              id="analysis-tab"
              ref={analysisTab}
              aria-controls="analysis-panel"
              aria-selected={activeTab === "analysis"}
              tabIndex={activeTab === "analysis" ? 0 : -1}
              onClick={() => changeTab("analysis")}
              onKeyDown={handleTabKey}
            >
              <Sparkles size={15} aria-hidden="true" />
              AI analysis
              {analysis.analysis?.status === "completed" && (
                <span className="tab-dot" />
              )}
            </button>
          </div>
          <div
            role="tabpanel"
            id="overview-panel"
            aria-labelledby="overview-tab"
            hidden={activeTab !== "overview"}
          >
            <div className="role-facts">
              <div>
                <Wallet size={17} aria-hidden="true" />
                <span>
                  Listed salary<strong>{formatSalary(job)}</strong>
                </span>
              </div>
              <div>
                <BriefcaseBusiness size={17} aria-hidden="true" />
                <span>
                  Contract
                  <strong>
                    {job.contract_time === null
                      ? "Not listed"
                      : job.contract_time.replace(/_/g, " ")}
                  </strong>
                </span>
              </div>
            </div>
            <section className="description-section">
              <div className="section-heading">
                <h3>About this role</h3>
                {job.published_at !== null && (
                  <span>Posted {formatDate(job.published_at)}</span>
                )}
              </div>
              <p className="job-description">{job.description}</p>
            </section>
            <section className="analysis-callout">
              <span className="callout-icon">
                <Sparkles size={22} aria-hidden="true" />
              </span>
              <div>
                <span className="eyebrow">GO BEYOND THE JOB TITLE</span>
                <h3>What does this role really ask for?</h3>
                <p>
                  See the requirements, with the source text behind each one.
                </p>
                {analysis.analysis?.status === "completed" ||
                analysis.analysis?.status === "pending" ||
                analysis.analysis?.status === "running" ? (
                  <Button
                    variant="white"
                    size="sm"
                    onClick={() => changeTab("analysis")}
                    rightIcon={<ArrowUpRight size={15} aria-hidden="true" />}
                    rightIconMotion="arrow"
                  >
                    View analysis
                  </Button>
                ) : (
                  <Button
                    variant="white"
                    size="sm"
                    onClick={startAnalysis}
                    loading={analysis.isRequesting}
                    disabled={
                      analysis.isLoading ||
                      analysis.isRequesting ||
                      analysis.readError !== null
                    }
                    leftIcon={<Sparkles size={15} aria-hidden="true" />}
                  >
                    {analysis.analysis?.status === "failed"
                      ? "Retry analysis"
                      : analysis.analysis?.status === "outdated"
                      ? "Analyze updated role"
                      : "Analyze this role"}
                  </Button>
                )}
                {analysis.readError !== null && (
                  <Button
                    variant="link"
                    size="sm"
                    onClick={() => {
                      changeTab("analysis");
                      analysis.refresh();
                    }}
                  >
                    Check analysis status
                  </Button>
                )}
              </div>
            </section>
          </div>
          <div
            role="tabpanel"
            id="analysis-panel"
            aria-labelledby="analysis-tab"
            hidden={activeTab !== "analysis"}
          >
            <AnalysisPanel
              response={analysis.analysis}
              isLoading={analysis.isLoading}
              isRequesting={analysis.isRequesting}
              readError={analysis.readError}
              requestError={analysis.requestError}
              onRefresh={analysis.refresh}
              onRequest={startAnalysis}
            />
          </div>
        </>
      )}
    </section>
  );
}
