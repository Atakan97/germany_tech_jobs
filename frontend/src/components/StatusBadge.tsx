import type { AnalysisStatus } from "../api/contracts";

export const statusLabels: Record<AnalysisStatus, string> = {
  not_requested: "Not analyzed",
  pending: "Queued",
  running: "Analyzing",
  completed: "Analysis ready",
  failed: "Needs attention",
  outdated: "Update available",
};

export function StatusBadge({ status }: { status: AnalysisStatus }) {
  return (
    <span className="status-badge" data-status={status}>
      <span className="status-dot" />
      {statusLabels[status]}
    </span>
  );
}
