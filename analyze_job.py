"""Analyze a job with Cloudflare without job board or AWS requests."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from job_analysis import JobInput, analyze_job
from job_analysis.batch import write_json_file
from job_analysis.cli_options import add_cloudflare_options, create_cloudflare_client
from job_analysis.examples import EXAMPLES
from job_analysis.evaluation import evaluate_dataset, load_evaluation_dataset, synthetic_evaluation_dataset
from job_analysis.cloudflare_client import CloudflareError
from job_analysis.request_budget import RequestBudget, RequestLimitReached


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--example", choices=[item.name for item in EXAMPLES])
    inputs.add_argument("--file", type=Path, help="UTF-8 text or HTML job description")
    inputs.add_argument("--text", help="Job description")
    inputs.add_argument("--evaluate", action="store_true", help="Run the ten labeled examples")
    inputs.add_argument("--evaluate-file", type=Path, help="Run a labeled JSON dataset")
    inputs.add_argument("--list-examples", action="store_true")
    inputs.add_argument("--check", action="store_true", help="Check Cloudflare model access without generating text")
    parser.add_argument("--title", default="Job posting")
    parser.add_argument("--location", default="")
    add_cloudflare_options(parser)
    parser.add_argument("--max-requests", type=int, default=10,
                        help="Generation requests in this run, including validation retries")
    parser.add_argument("--limit", type=int, help="Maximum number of evaluation cases")
    parser.add_argument("--resume", action="store_true", help="Keep saved evaluation results and continue")
    parser.add_argument("--pause-seconds", type=int, default=0,
                        help="Wait between evaluated jobs (0 to 60 seconds)")
    parser.add_argument("--output", type=Path, help="Also write the JSON result to this file")
    args = parser.parse_args(argv)
    if args.limit is not None and not (args.evaluate or args.evaluate_file):
        parser.error("--limit needs --evaluate or --evaluate-file")
    if (args.resume or args.pause_seconds) and not (args.evaluate or args.evaluate_file):
        parser.error("--resume and --pause-seconds need an evaluation input")
    if args.resume and args.output is None:
        parser.error("--resume needs --output")
    for data_path in (args.file, args.evaluate_file, args.output):
        if data_path is not None and data_path.resolve() == args.usage_file.resolve():
            parser.error("Input and output files must be different from --usage-file")
    if args.output is not None and any(
        path is not None and path.resolve() == args.output.resolve()
        for path in (args.file, args.evaluate_file)
    ):
        parser.error("--output must be different from the input file")
    try:
        if args.list_examples:
            payload = [{"name": item.name, "job": item.job.model_dump()} for item in EXAMPLES]
            exit_code = 0
        else:
            client = create_cloudflare_client(args)
            if args.check:
                payload = client.diagnose()
                exit_code = 0
            elif args.evaluate or args.evaluate_file:
                dataset = (load_evaluation_dataset(args.evaluate_file) if args.evaluate_file
                           else synthetic_evaluation_dataset())
                payload = evaluate_dataset(client, dataset, args.limit, args.output,
                                           args.resume, args.pause_seconds, args.max_requests)
                if not payload["finished"]:
                    exit_code = 3
                else:
                    exit_code = 0 if payload["passed"] == payload["total"] else 1
            else:
                if args.example:
                    job = next(item.job for item in EXAMPLES if item.name == args.example)
                else:
                    description = args.file.read_text(encoding="utf-8-sig") if args.file else args.text
                    job = JobInput(title=args.title, description=description, location=args.location)
                print("Analyzing the job with Cloudflare...", file=sys.stderr, flush=True)
                result = analyze_job(job, client, RequestBudget(args.max_requests))
                payload = result.model_dump()
                exit_code = 0 if result.status == "completed" else 1
    except RequestLimitReached as error:
        payload = {"status": "pending", "pending_reason": str(error)}
        exit_code = 3
    except (CloudflareError, ValidationError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.output:
        write_json_file(args.output, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
