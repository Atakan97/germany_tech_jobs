"""Read labeled jobs and measure the analyzer without using its result cache."""

import hashlib
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .examples import EXAMPLES, compare_analysis
from .preparation import prepare_job
from .request_budget import RequestBudget, RequestLimitReached
from .schemas import AnalysisResult, JobInput, StrictModel
from .seniority import validate_title_seniority
from .settings import analysis_settings
from .workflow import analyze_job


class ExpectedSkillGroup(StrictModel):
    kind: Literal["examples", "alternatives"]
    requirement: Literal["required", "preferred"]
    skills: list[str] = Field(min_length=1)


class ExpectedAnalysis(StrictModel):
    required_skills: list[str]
    preferred_skills: list[str]
    skill_groups: list[ExpectedSkillGroup] = Field(default_factory=list)
    languages: dict[str, Literal["required", "preferred", "not_required", "mentioned"]]
    language_levels: dict[str, str | None] = Field(default_factory=dict)
    experience: list[int | None] | None
    remote_mode: Literal["remote", "hybrid", "onsite", "unspecified"]
    remote_locations: list[str]
    seniority: Literal["intern", "working_student", "junior", "mid", "senior", "lead", "unspecified"]

    @model_validator(mode="after")
    def check_labels(self):
        if self.experience is not None:
            if len(self.experience) != 2:
                raise ValueError("Experience labels need exactly two bounds.")
            minimum, maximum = self.experience
            if minimum is None and maximum is None:
                raise ValueError("Use null when no numeric experience is stated.")
            if minimum is not None and minimum < 0:
                raise ValueError("Minimum experience cannot be negative.")
            if maximum is not None and maximum < 0:
                raise ValueError("Maximum experience cannot be negative.")
            if minimum is not None and maximum is not None and minimum > maximum:
                raise ValueError("Minimum experience cannot exceed maximum experience.")
        if not set(self.language_levels).issubset(self.languages):
            raise ValueError("A language level needs a matching language label.")
        return self


class EvaluationCase(StrictModel):
    name: str = Field(min_length=1)
    job: JobInput
    expected: ExpectedAnalysis
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source: dict = Field(default_factory=dict)
    label_notes: str = ""

    @model_validator(mode="after")
    def check_source_hash(self):
        actual_hash = hashlib.sha256(self.job.model_dump_json().encode("utf-8")).hexdigest()
        if self.source_hash != actual_hash:
            raise ValueError("Job text changed. Review its labels before evaluation.")
        return self


class EvaluationDataset(StrictModel):
    dataset_id: str = Field(min_length=1)
    fixture_type: Literal["hand_authored_synthetic", "public_employer_postings"]
    label_status: str = Field(min_length=1)
    cases: list[EvaluationCase] = Field(min_length=1)

    @model_validator(mode="after")
    def check_unique_cases(self):
        names = [case.name for case in self.cases]
        if len(names) != len(set(names)):
            raise ValueError("Each evaluation case needs a unique name.")
        return self


def load_evaluation_dataset(path: Path) -> EvaluationDataset:
    return EvaluationDataset.model_validate_json(path.read_text(encoding="utf-8-sig"))


def synthetic_evaluation_dataset() -> EvaluationDataset:
    cases = []
    for example in EXAMPLES:
        source_hash = hashlib.sha256(example.job.model_dump_json().encode("utf-8")).hexdigest()
        cases.append(EvaluationCase(
            name=example.name,
            job=example.job,
            expected=ExpectedAnalysis.model_validate(example.expected),
            source_hash=source_hash,
        ))
    return EvaluationDataset(
        dataset_id="synthetic-jobs-v1",
        fixture_type="hand_authored_synthetic",
        label_status="hand_authored_development_examples",
        cases=cases,
    )


def create_evaluation_report(client, dataset, selected_cases, results,
                             pause_seconds=0, resumed_cases=0):
    durations = [row["result"]["elapsed_seconds"] for row in results]
    completed_count = sum(row["result"]["status"] == "completed" for row in results)
    passed_count = sum(row["passed"] for row in results)
    field_totals = {}
    for row in results:
        for field, passed in row["checks"].items():
            if field not in field_totals:
                field_totals[field] = {"passed": 0, "total": 0}
            field_totals[field]["total"] += 1
            field_totals[field]["passed"] += int(passed)
    return {
        "dataset_id": dataset.dataset_id,
        "dataset_hash": hashlib.sha256(dataset.model_dump_json().encode("utf-8")).hexdigest(),
        "fixture_type": dataset.fixture_type,
        "label_status": dataset.label_status,
        "grading_version": "requirement-groups-and-language-levels-v3",
        **analysis_settings(client),
        "pause_seconds": pause_seconds,
        "resumed_cases": resumed_cases,
        "requested": len(selected_cases),
        "finished": len(results) == len(selected_cases),
        "pending": len(selected_cases) - len(results),
        "pending_reason": None,
        "total": len(results),
        "completed": completed_count,
        "failed": len(results) - completed_count,
        "semantic_mismatches": completed_count - passed_count,
        "passed": passed_count,
        "checks_passed": sum(sum(row["checks"].values()) for row in results),
        "checks_total": sum(len(row["checks"]) for row in results),
        "mean_seconds": round(statistics.mean(durations), 3) if durations else None,
        "median_seconds": round(statistics.median(durations), 3) if durations else None,
        "fields": field_totals,
        "cases": results,
    }


def write_evaluation_report(report, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary_path.replace(path)


def grade_result(result, expected):
    if result.status == "completed":
        return compare_analysis(result.analysis, expected)
    # A failed analysis cannot pass a field check.
    checks = {field: False for field in (
        "required_skills", "preferred_skills", "skill_groups", "languages", "experience",
        "remote_mode", "remote_locations", "seniority",
    )}
    for language in expected["languages"]:
        checks[f"level_{language}"] = False
    return checks


def read_saved_results(report_path, current_report, selected_cases):
    saved_report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    for setting in (
        "dataset_hash", "provider", "model", "prompt_version", "system_prompt_hash",
        "analysis_schema_hash", "grading_version", "max_output_tokens",
        "request_timeout_seconds", "requested", "preparation_version", "processing_source_hash",
        "extraction_schema_hash", "temperature", "structured_output", "token_estimation",
    ):
        if setting not in saved_report:
            raise ValueError(f"Cannot resume: the saved report has no {setting}. Use a new output file.")
        if saved_report[setting] != current_report[setting]:
            raise ValueError(f"Cannot resume: {setting} changed. Use a new output file.")
    results = saved_report["cases"]
    if saved_report["total"] != len(results) or len(results) > len(selected_cases):
        raise ValueError("The saved report has an invalid case count.")
    for index, row in enumerate(results):
        case = selected_cases[index]
        if (row["example"] != case.name or row["input"] != case.job.model_dump()
                or row["expected"] != case.expected.model_dump()):
            raise ValueError("A saved case differs from the labeled input. Use a new output file.")
        result = AnalysisResult.model_validate(row["result"])
        if (result.source_hash != case.source_hash or result.model != current_report["model"]
                or result.prompt_version != current_report["prompt_version"]):
            raise ValueError("A saved result has different source or model settings.")
        if result.status == "completed":
            if result.analysis is None:
                raise ValueError("A completed saved result has no analysis.")
            prepared_job = prepare_job(case.job)
            result.analysis.validate_evidence(prepared_job.job)
            validate_title_seniority(prepared_job.job.title, result.analysis.seniority.level)
        row["checks"] = grade_result(result, row["expected"])
        row["passed"] = result.status == "completed" and all(row["checks"].values())
    return results


def evaluate_dataset(client, dataset, limit=None, report_path=None, resume=False, pause_seconds=0,
                     max_requests=10):
    selected_cases = dataset.cases if limit is None else dataset.cases[:limit]
    if limit is not None and not 1 <= limit <= len(dataset.cases):
        raise ValueError(f"Limit must be between 1 and {len(dataset.cases)}.")
    if not 0 <= pause_seconds <= 60:
        raise ValueError("Pause must be between 0 and 60 seconds.")
    if resume and report_path is None:
        raise ValueError("Resume needs an output file.")
    budget = RequestBudget(max_requests)
    results = []
    report = create_evaluation_report(client, dataset, selected_cases, results, pause_seconds)
    if resume:
        results = read_saved_results(report_path, report, selected_cases)
        print(f"Keeping {len(results)} saved results, including failed cases.", file=sys.stderr, flush=True)
    resumed_cases = len(results)
    report = create_evaluation_report(client, dataset, selected_cases, results,
                                      pause_seconds, resumed_cases)
    if report_path is not None:
        write_evaluation_report(report, report_path)

    for case in selected_cases[resumed_cases:]:
        pause_before_seconds = pause_seconds if results else 0
        if pause_before_seconds:
            print(f"Waiting {pause_before_seconds}s before the next job...", file=sys.stderr, flush=True)
            time.sleep(pause_before_seconds)
        print(f"Analyzing {case.name}...", file=sys.stderr, flush=True)
        try:
            result = analyze_job(case.job, client, request_budget=budget)
        except RequestLimitReached as error:
            # A quota stop is unfinished work, not an incorrect model answer.
            report["pending_reason"] = str(error)
            if report_path is not None:
                write_evaluation_report(report, report_path)
            break
        expected = case.expected.model_dump()
        checks = grade_result(result, expected)

        passed = result.status == "completed" and all(checks.values())
        results.append({
            "example": case.name,
            "input": case.job.model_dump(),
            "source": case.source,
            "source_hash": case.source_hash,
            "label_notes": case.label_notes,
            "pause_before_seconds": pause_before_seconds,
            "expected": expected,
            "passed": passed,
            "checks": checks,
            "result": result.model_dump(),
        })
        report = create_evaluation_report(client, dataset, selected_cases, results,
                                          pause_seconds, resumed_cases)
        if report_path is not None:
            write_evaluation_report(report, report_path)
        outcome = "PASS" if passed else "FAIL"
        print(f"  {outcome} ({result.elapsed_seconds:.2f}s)", file=sys.stderr, flush=True)
    return report
