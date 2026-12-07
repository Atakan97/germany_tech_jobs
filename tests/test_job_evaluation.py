import copy
import hashlib
import importlib.util
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

if importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from pydantic import ValidationError

from job_analysis.evaluation import (
    EvaluationDataset,
    ExpectedAnalysis,
    evaluate_dataset,
    load_evaluation_dataset,
)
from job_analysis.examples import compare_analysis
from job_analysis.schemas import AnalysisResult, JobAnalysis, JobInput
from job_analysis.prompts import PROMPT_VERSION
from job_analysis.request_budget import RequestLimitReached
from prepare_job_evaluation import prepare_evaluation_dataset


def labeled_job(name="first_job"):
    job = JobInput(title="Junior Developer", description="Python is required.")
    return {
        "name": name,
        "job": job.model_dump(),
        "source_hash": hashlib.sha256(job.model_dump_json().encode("utf-8")).hexdigest(),
        "source": {"source_url": "https://example.com/job/1", "language": "en"},
        "expected": {
            "required_skills": ["Python"], "preferred_skills": [], "languages": {},
            "experience": None, "remote_mode": "unspecified", "remote_locations": [],
            "seniority": "junior",
        },
    }


def labeled_dataset():
    return {
        "dataset_id": "test-jobs-v1",
        "fixture_type": "public_employer_postings",
        "label_status": "test_data",
        "cases": [labeled_job()],
    }


def completed_result(case):
    analysis = JobAnalysis(
        required_skills=[{"name": "Python", "evidence": "Python is required."}],
        preferred_skills=[], languages=[], experience=None,
        remote={"mode": "unspecified", "locations": [], "evidence": None},
        seniority={"level": "junior", "evidence": "Junior Developer"},
    )
    return AnalysisResult(
        status="completed", model="@cf/openai/gpt-oss-120b", prompt_version=PROMPT_VERSION,
        source_hash=case["source_hash"], attempts=1, elapsed_seconds=1.5,
        prompt_tokens=100, output_tokens=50, analysis=analysis, errors=[],
    )


class TestEvaluationDataset(unittest.TestCase):
    def test_changed_job_text_needs_label_review(self):
        data = labeled_dataset()
        data["cases"][0]["job"]["description"] = "Java is required."
        with self.assertRaisesRegex(ValidationError, "Job text changed"):
            EvaluationDataset.model_validate(data)

    def test_duplicate_case_names_are_rejected(self):
        data = labeled_dataset()
        data["cases"].append(copy.deepcopy(data["cases"][0]))
        with self.assertRaisesRegex(ValidationError, "unique name"):
            EvaluationDataset.model_validate(data)

    def test_invalid_reference_labels_are_rejected(self):
        expected = labeled_job()["expected"]
        for invalid_fields in [
            {"experience": [4, 2]},
            {"experience": [None, None]},
            {"language_levels": {"German": "B2"}},
            {"seniority": "student-ish"},
        ]:
            with self.subTest(fields=invalid_fields), self.assertRaises(ValidationError):
                ExpectedAnalysis.model_validate(expected | invalid_fields)

    def test_dataset_loads_utf8_with_a_bom(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "jobs.json"
            path.write_text(json.dumps(labeled_dataset()), encoding="utf-8-sig")
            dataset = load_evaluation_dataset(path)
        self.assertEqual(len(dataset.cases), 1)


class TestEvaluationRun(unittest.TestCase):
    def setUp(self):
        self.client = Mock(model="@cf/openai/gpt-oss-120b", max_output_tokens=2048, timeout=60)

    def test_report_preserves_sources_and_field_results(self):
        data = labeled_dataset()
        dataset = EvaluationDataset.model_validate(data)
        result = completed_result(data["cases"][0])
        with redirect_stderr(StringIO()), patch("job_analysis.evaluation.analyze_job", return_value=result):
            report = evaluate_dataset(self.client, dataset)
        self.assertTrue(report["finished"])
        self.assertEqual(report["passed"], 1)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["semantic_mismatches"], 0)
        self.assertEqual(report["fields"]["seniority"], {"passed": 1, "total": 1})
        self.assertEqual(report["cases"][0]["source"]["source_url"], "https://example.com/job/1")

    def test_interrupted_run_keeps_completed_cases(self):
        data = labeled_dataset()
        data["cases"].append(labeled_job("second_job"))
        dataset = EvaluationDataset.model_validate(data)
        result = completed_result(data["cases"][0])
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "report.json"
            with redirect_stderr(StringIO()), patch(
                "job_analysis.evaluation.analyze_job",
                side_effect=[result, RuntimeError("test interruption")],
            ):
                with self.assertRaisesRegex(RuntimeError, "test interruption"):
                    evaluate_dataset(self.client, dataset, report_path=path)
            saved_report = json.loads(path.read_text(encoding="utf-8"))
        self.assertFalse(saved_report["finished"])
        self.assertEqual(saved_report["total"], 1)
        self.assertEqual(saved_report["requested"], 2)

    def test_model_failure_is_counted_and_keeps_the_error(self):
        data = labeled_dataset()
        dataset = EvaluationDataset.model_validate(data)
        result = completed_result(data["cases"][0]).model_copy(update={
            "status": "failed", "analysis": None, "errors": ["Cloudflare timed out."],
        })
        with redirect_stderr(StringIO()), patch("job_analysis.evaluation.analyze_job", return_value=result):
            report = evaluate_dataset(self.client, dataset)
        self.assertEqual(report["completed"], 0)
        self.assertEqual(report["passed"], 0)
        self.assertEqual(report["failed"], 1)
        self.assertEqual(report["semantic_mismatches"], 0)
        self.assertFalse(any(report["cases"][0]["checks"].values()))
        self.assertEqual(report["cases"][0]["result"]["errors"], ["Cloudflare timed out."])

    def test_invalid_limit_makes_no_model_call(self):
        dataset = EvaluationDataset.model_validate(labeled_dataset())
        with patch("job_analysis.evaluation.analyze_job") as analyze:
            with self.assertRaisesRegex(ValueError, "Limit must be"):
                evaluate_dataset(self.client, dataset, limit=0)
        analyze.assert_not_called()

    def save_interrupted_run(self, path):
        data = labeled_dataset()
        data["cases"].append(labeled_job("second_job"))
        dataset = EvaluationDataset.model_validate(data)
        with redirect_stderr(StringIO()), patch(
            "job_analysis.evaluation.analyze_job",
            side_effect=[completed_result(data["cases"][0]), RuntimeError("test interruption")],
        ):
            with self.assertRaisesRegex(RuntimeError, "test interruption"):
                evaluate_dataset(self.client, dataset, report_path=path)
        return dataset

    def test_resume_only_analyzes_the_remaining_case(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "report.json"
            dataset = self.save_interrupted_run(path)
            result = completed_result(labeled_job("second_job"))
            with redirect_stderr(StringIO()), patch(
                "job_analysis.evaluation.analyze_job", return_value=result,
            ) as analyze:
                report = evaluate_dataset(self.client, dataset, report_path=path, resume=True)
            self.assertEqual(analyze.call_count, 1)
            self.assertEqual(analyze.call_args.args, (dataset.cases[1].job, self.client))
            self.assertEqual(analyze.call_args.kwargs["request_budget"].max_requests, 10)
        self.assertTrue(report["finished"])
        self.assertEqual(report["resumed_cases"], 1)
        self.assertEqual(report["passed"], 2)

    def test_resume_rejects_a_changed_model_without_overwriting_progress(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "report.json"
            dataset = self.save_interrupted_run(path)
            saved_text = path.read_text(encoding="utf-8")
            self.client.model = "@cf/openai/gpt-oss-20b"
            with patch("job_analysis.evaluation.analyze_job") as analyze:
                with self.assertRaisesRegex(ValueError, "model changed"):
                    evaluate_dataset(self.client, dataset, report_path=path, resume=True)
            analyze.assert_not_called()
            self.assertEqual(path.read_text(encoding="utf-8"), saved_text)

    def test_resume_keeps_previously_failed_cases(self):
        data = labeled_dataset()
        dataset = EvaluationDataset.model_validate(data)
        result = completed_result(data["cases"][0]).model_copy(update={
            "status": "failed", "analysis": None, "errors": ["Model output was incomplete."],
        })
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "report.json"
            with redirect_stderr(StringIO()), patch(
                "job_analysis.evaluation.analyze_job", return_value=result,
            ):
                evaluate_dataset(self.client, dataset, report_path=path)
            with redirect_stderr(StringIO()), patch("job_analysis.evaluation.analyze_job") as analyze:
                report = evaluate_dataset(self.client, dataset, report_path=path, resume=True)
            analyze.assert_not_called()
        self.assertEqual(report["failed"], 1)
        self.assertEqual(report["resumed_cases"], 1)
        self.assertEqual(report["cases"][0]["result"]["errors"], ["Model output was incomplete."])

    def test_pause_is_used_between_jobs(self):
        data = labeled_dataset()
        data["cases"].append(labeled_job("second_job"))
        dataset = EvaluationDataset.model_validate(data)
        result = completed_result(data["cases"][0])
        with redirect_stderr(StringIO()), patch(
            "job_analysis.evaluation.analyze_job", return_value=result,
        ), patch("job_analysis.evaluation.time.sleep") as wait:
            report = evaluate_dataset(self.client, dataset, pause_seconds=30)
        wait.assert_called_once_with(30)
        self.assertEqual(report["cases"][0]["pause_before_seconds"], 0)
        self.assertEqual(report["cases"][1]["pause_before_seconds"], 30)

    def test_quota_stop_is_saved_as_pending_instead_of_a_failed_answer(self):
        data = labeled_dataset()
        data["cases"].append(labeled_job("second_job"))
        dataset = EvaluationDataset.model_validate(data)
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "report.json"
            with redirect_stderr(StringIO()), patch(
                "job_analysis.evaluation.analyze_job",
                side_effect=[completed_result(data["cases"][0]), RequestLimitReached("Daily limit reached.")],
            ):
                report = evaluate_dataset(self.client, dataset, report_path=path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["pending"], 1)
        self.assertEqual(report["completed"], 1)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["pending_reason"], "Daily limit reached.")

    def test_known_technology_aliases_match_without_accepting_another_language(self):
        analysis = completed_result(labeled_job()).analysis
        analysis.required_skills[0].name = "React.js"
        expected = labeled_job()["expected"]
        expected["required_skills"] = ["React"]
        self.assertTrue(compare_analysis(analysis, expected)["required_skills"])
        expected["required_skills"] = ["JavaScript"]
        self.assertFalse(compare_analysis(analysis, expected)["required_skills"])

    def test_grader_checks_group_members_and_condition_without_using_their_order(self):
        analysis_data = completed_result(labeled_job()).analysis.model_dump()
        analysis_data["skill_groups"] = [{
            "kind": "alternatives", "requirement": "required", "skills": ["React", "Vue.js"],
            "evidence": "React or Vue.js is required.",
        }]
        analysis = JobAnalysis.model_validate(analysis_data)
        expected = labeled_job()["expected"]
        expected["skill_groups"] = [{
            "kind": "alternatives", "requirement": "required", "skills": ["Vue.js", "React.js"],
        }]
        self.assertTrue(compare_analysis(analysis, expected)["skill_groups"])
        for changed_fields in [{"requirement": "preferred"}, {"kind": "examples"}, {"skills": ["Java"]}]:
            changed_expected = copy.deepcopy(expected)
            changed_expected["skill_groups"][0].update(changed_fields)
            self.assertFalse(compare_analysis(analysis, changed_expected)["skill_groups"])

    def test_german_proficiency_word_matches_the_english_reference(self):
        analysis_data = completed_result(labeled_job()).analysis.model_dump()
        analysis_data["languages"] = [{
            "language": "German", "requirement": "required", "level": "Fließende",
            "evidence": "Fließende Deutschkenntnisse",
        }]
        analysis = JobAnalysis.model_validate(analysis_data)
        expected = labeled_job()["expected"]
        expected["languages"] = {"German": "required"}
        expected["language_levels"] = {"German": "fluent"}
        self.assertTrue(compare_analysis(analysis, expected)["level_German"])


class TestPublicJobPreparation(unittest.TestCase):
    def test_changed_source_stops_before_writing_a_dataset(self):
        data = labeled_dataset()
        case = data["cases"][0]
        del case["job"]
        case["source"].update({"feed_url": "https://example.com/xml", "source_job_id": "1"})
        response = Mock()
        response.content = b"""<workzag-jobs><position><id>1</id><name>Junior Developer</name>
            <office>Berlin</office><jobDescriptions><jobDescription><name>Requirements</name>
            <value>Java is required.</value></jobDescription></jobDescriptions></position></workzag-jobs>"""
        with tempfile.TemporaryDirectory() as temporary_directory:
            labels_path = Path(temporary_directory) / "labels.json"
            output_path = Path(temporary_directory) / "jobs.json"
            labels_path.write_text(json.dumps(data), encoding="utf-8")
            with redirect_stderr(StringIO()), patch("prepare_job_evaluation.requests.get", return_value=response):
                with self.assertRaisesRegex(ValueError, "Source text changed"):
                    prepare_evaluation_dataset(labels_path, output_path)
            self.assertFalse(output_path.exists())


if __name__ == "__main__":
    unittest.main()
