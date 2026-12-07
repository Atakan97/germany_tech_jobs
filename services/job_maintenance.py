"""Remove expired postings and refresh source-link checks."""

from datetime import datetime, timezone

from services.job_dates import published_within_days
from services.source_links import SourceLinkChecker


def maintain_jobs(repository, link_limit=20, dry_run=False, checker=None, now=None):
    current_time = datetime.now(timezone.utc) if now is None else now
    summary = repository.delete_expired_jobs(dry_run=dry_run, now=current_time)
    summary.update(checked=0, unavailable=0, check_failed=0, changed_links=0)
    if dry_run or link_limit == 0:
        return summary
    link_checker = SourceLinkChecker() if checker is None else checker
    for item in repository.get_all_jobs():
        if summary["checked"] >= link_limit:
            break
        if not published_within_days(item.get("published_at"), now=current_time):
            continue
        previous = item.get("source_link_check")
        if (previous is not None and previous["url"] == item["job_link"]
                and previous["next_check_at"] > current_time.timestamp()):
            continue
        result = link_checker.check(item["job_link"], now=current_time)
        if not repository.save_source_link_check(item, result):
            summary["changed_links"] += 1
        summary["checked"] += 1
        if result["status"] in ("unavailable", "check_failed"):
            summary[result["status"]] += 1
    return summary
