"""Analyze a JSON list of jobs with a local cache and a request limit."""

import argparse
import json
import sys
from pathlib import Path

from job_analysis.batch import analyze_jobs
from job_analysis.cli_options import add_cloudflare_options, create_cloudflare_client
from job_analysis.schemas import JobInput


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True, help="UTF-8 JSON list of job inputs")
    parser.add_argument("--output", type=Path, required=True, help="Saved progress and results")
    parser.add_argument("--cache-directory", type=Path, default=Path("artifacts/analysis-cache"))
    parser.add_argument("--max-requests", type=int, default=10, help="Generation requests in this run, including retries")
    parser.add_argument("--resume", action="store_true", help="Continue pending jobs in the saved report")
    parser.add_argument("--pause-seconds", type=int, default=0)
    add_cloudflare_options(parser)
    arguments = parser.parse_args(argv)
    if arguments.file.resolve() == arguments.output.resolve():
        parser.error("--output must be different from the input file")
    if arguments.usage_file.resolve() in {arguments.file.resolve(), arguments.output.resolve()}:
        parser.error("Input and output files must be different from --usage-file")

    job_data = json.loads(arguments.file.read_text(encoding="utf-8-sig"))
    if not isinstance(job_data, list):
        raise ValueError("The input file must contain a JSON list of job inputs.")
    jobs = [JobInput.model_validate(item) for item in job_data]
    client = create_cloudflare_client(arguments)
    report = analyze_jobs(
        jobs, client, arguments.cache_directory, arguments.output,
        max_requests=arguments.max_requests, resume=arguments.resume,
        pause_seconds=arguments.pause_seconds,
    )
    print(json.dumps(report.model_dump(), ensure_ascii=False, indent=2))
    if report.pending:
        return 3
    return 1 if report.failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
