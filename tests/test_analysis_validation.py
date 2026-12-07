import importlib.util
import json
import unittest

if importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the analyzer tests.")

from job_analysis import JobInput, analyze_job
from job_analysis.extraction import ModelExtraction, build_analysis, validate_skill_coverage
from job_analysis.language_levels import clean_language_level
from job_analysis.preparation import prepare_job
from job_analysis.remote_policy import validate_remote_region, validate_work_mode
from job_analysis.skill_coverage import find_technology_candidates
from job_analysis.technology_names import expand_technology_name
from tests.test_job_analysis import FakeClient
from tests.test_job_preparation import empty_extraction


class TestTechnologyValidation(unittest.TestCase):
    def test_task_only_ci_cd_is_not_promoted_by_the_candidate_list(self):
        job = JobInput(title="Developer", description="Your responsibilities\nAssist in integrating CI/CD pipelines.\nRequirements\nJava is required.")
        extraction = empty_extraction()
        extraction["required_skills"] = [
            {"name":"CI/CD", "evidence_line":3, "evidence_quote":"Assist in integrating CI/CD pipelines."},
            {"name":"Java", "evidence_line":5, "evidence_quote":"Java is required."},
        ]
        result = analyze_job(job, FakeClient(json.dumps(extraction)))
        self.assertEqual(result.status, "completed")
        self.assertEqual([skill.name for skill in result.analysis.required_skills], ["Java"])

    def test_explicit_requirement_in_a_tasks_section_still_counts(self):
        job = JobInput(title="Developer", description="Your tasks\nYou must have CI/CD experience.")
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name":"CI/CD", "evidence_line":3, "evidence_quote":"You must have CI/CD experience."}]
        result = analyze_job(job, FakeClient(json.dumps(extraction)))
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.analysis.required_skills[0].name, "CI/CD")

    def test_requirement_elsewhere_prevents_a_task_quote_from_being_used(self):
        job = JobInput(title="Developer", description="Your tasks\nBuild CI/CD pipelines.\nRequirements\nCI/CD is required.")
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name":"CI/CD", "evidence_line":3, "evidence_quote":"Build CI/CD pipelines."}]
        with self.assertRaisesRegex(ValueError, "applicant requirement quote"):
            build_analysis(ModelExtraction.model_validate(extraction), prepare_job(job))

    def test_open_framework_list_is_examples_and_keeps_the_required_python(self):
        text = "Python is required; exposure to LangChain, Azure AI Foundry, or similar tools is a plus."
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name":"Python", "evidence_line":2, "evidence_quote":"Python is required"}]
        extraction["skill_groups"] = [{"kind":"alternatives", "requirement":"preferred",
            "skills":["LangChain","Azure AI Foundry"], "evidence_line":2, "evidence_quote":text}]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepare_job(JobInput(title="Developer",description=text)))
        self.assertEqual(analysis.required_skills[0].name, "Python")
        self.assertEqual(analysis.skill_groups[0].kind, "examples")
        self.assertEqual(analysis.skill_groups[0].requirement, "preferred")

    def test_explicit_examples_cannot_be_flat_skills_when_the_model_omits_groups(self):
        text = "C#/.NET and SQL are required; mobile experience (z.B.: .NET MAUI, Android, iOS) is required."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name": "C#/.NET", "evidence_line": 2, "evidence_quote": text}]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual([skill.name for skill in analysis.required_skills], ["C#", ".NET"])
        for name in [".NET MAUI", "Android", "iOS"]:
            extraction["required_skills"] = [{"name": name, "evidence_line": 2, "evidence_quote": text}]
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "skill_groups"):
                build_analysis(ModelExtraction.model_validate(extraction), prepared)

    def test_explicit_alternatives_cannot_be_flat_required_skills(self):
        text = "React or Vue.js is required."
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name": "React", "evidence_line": 2, "evidence_quote": text}]
        with self.assertRaisesRegex(ValueError, "skill_groups"):
            build_analysis(ModelExtraction.model_validate(extraction), prepare_job(JobInput(title="Developer", description=text)))

    def test_only_known_compounds_are_split(self):
        self.assertEqual(expand_technology_name("C# / .NET"), ["C#", ".NET"])
        self.assertEqual(expand_technology_name("CI/CD"), ["CI/CD"])
        self.assertEqual(expand_technology_name("New/Library"), ["New/Library"])
        self.assertEqual(expand_technology_name("REST APIs"), ["REST"])

    def test_general_domains_are_removed_but_protocols_and_new_libraries_stay(self):
        quote = "APIs, REST APIs, Automation Testing and NewLibrary are required."
        prepared = prepare_job(JobInput(title="Developer", description=quote))
        extraction = empty_extraction()
        extraction["required_skills"] = [
            {"name": name, "evidence_line": 2, "evidence_quote": quote}
            for name in ["APIs", "REST APIs", "Automation Testing", "NewLibrary"]
        ]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual([skill.name for skill in analysis.required_skills], ["REST", "NewLibrary"])

    def test_compounds_keep_source_evidence_and_remove_duplicate_members(self):
        quote = "C#/.NET and SQL are required."
        prepared = prepare_job(JobInput(title="Developer", description=quote))
        extraction = empty_extraction()
        extraction["required_skills"] = [
            {"name": name, "evidence_line": 2, "evidence_quote": quote}
            for name in ["C#/.NET", "C#", "SQL"]
        ]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual([skill.name for skill in analysis.required_skills], ["C#", ".NET", "SQL"])
        self.assertTrue(all(skill.evidence == quote for skill in analysis.required_skills))

    def test_candidates_use_boundaries_and_the_longest_known_name(self):
        job = prepare_job(JobInput(title="Java Developer", description="JavaScript, .NET MAUI and REST APIs. NoSQL."))
        names = {candidate["name"] for candidate in find_technology_candidates(job)}
        self.assertEqual(names, {"JavaScript", ".NET MAUI", "REST"})

    def test_german_rest_is_not_a_protocol_but_explicit_rest_apis_still_count(self):
        job = prepare_job(JobInput(title="Developer", description="Den Rest bringen wir dir bei."))
        self.assertEqual(find_technology_candidates(job), [])
        job = prepare_job(JobInput(title="Developer", description="Experience with rest APIs and REST is required."))
        self.assertEqual([candidate["name"] for candidate in find_technology_candidates(job)], ["REST"])

    def test_missing_ci_cd_gets_one_correction_with_source_feedback(self):
        job = JobInput(title="Developer", description="Python and CI/CD experience is required.")
        extraction = empty_extraction()
        extraction["required_skills"] = [{
            "name": "Python", "evidence_line": 2, "evidence_quote": job.description,
        }]
        first_response = json.dumps(extraction)
        extraction["required_skills"].append({
            "name": "CI/CD", "evidence_line": 2, "evidence_quote": job.description,
        })
        client = FakeClient(first_response, json.dumps(extraction))
        result = analyze_job(job, client)
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.attempts, 2)
        self.assertIn("CI/CD", client.feedback[1][0])

    def test_company_mentions_need_a_reason_and_are_not_auto_added(self):
        job = JobInput(title="Developer", description="About us\nWe use Docker.\nRequirements\nPython is required.")
        extraction = empty_extraction()
        extraction["required_skills"] = [{
            "name": "Python", "evidence_line": 5, "evidence_quote": "Python is required.",
        }]
        extraction["excluded_skills"] = [{
            "name": "Docker", "evidence_line": 3, "evidence_quote": "We use Docker.",
            "reason": "This describes the company, not an applicant requirement.",
        }]
        result = analyze_job(job, FakeClient(json.dumps(extraction)))
        self.assertEqual(result.status, "completed")
        self.assertEqual([skill.name for skill in result.analysis.required_skills], ["Python"])

    def test_excluded_candidate_needs_matching_quote_and_cannot_be_included(self):
        prepared = prepare_job(JobInput(title="Developer", description="Python is required."))
        extraction = empty_extraction()
        extraction["excluded_skills"] = [{
            "name": "Docker", "evidence_line": 2, "evidence_quote": "Python is required.",
            "reason": "Company stack.",
        }]
        model = ModelExtraction.model_validate(extraction)
        analysis = build_analysis(model, prepared)
        with self.assertRaisesRegex(ValueError, "must occur"):
            validate_skill_coverage(model, prepared, analysis)
        extraction["required_skills"] = [{
            "name": "Python", "evidence_line": 2, "evidence_quote": "Python is required.",
        }]
        extraction["excluded_skills"][0]["name"] = "Python"
        model = ModelExtraction.model_validate(extraction)
        with self.assertRaisesRegex(ValueError, "included and excluded"):
            validate_skill_coverage(model, prepared, build_analysis(model, prepared))


class TestRemotePolicyValidation(unittest.TestCase):
    def test_an_office_address_does_not_establish_onsite_work(self):
        for quote in ["The position is based in Frankfurt am Main.", "Unser Büro ist in Berlin."]:
            with self.subTest(quote=quote), self.assertRaisesRegex(ValueError, "attendance"):
                validate_work_mode("onsite", quote)

    def test_explicit_office_attendance_and_hybrid_schedule_are_supported(self):
        validate_work_mode("onsite", "This is an on-site role.")
        validate_work_mode("onsite", "Du arbeitest vor Ort.")
        validate_work_mode("onsite", "You must work in the office every day.")
        validate_work_mode("hybrid", "Two days in the office and three days remote.")
        validate_work_mode("hybrid", "Gearbeitet wird überwiegend aus dem Freiburger Office, Remote-Office ist an einzelnen Tagen nach Absprache möglich")
        with self.assertRaises(ValueError):
            validate_work_mode("hybrid", "Remote-office work five days a week.")

    def test_explicit_remote_permissions_support_english_and_german(self):
        for name, quote in [
            ("Germany", "Fully remote from Germany only."),
            ("Germany", "Remote work is allowed from Germany."),
            ("Germany", "Remote-Arbeit ausschließlich aus Deutschland."),
            ("European Union", "Vollständig remote innerhalb der EU."),
            ("worldwide", "Remote work worldwide."),
            ("Berlin", "You can work remotely from Berlin."),
        ]:
            with self.subTest(name=name, quote=quote):
                validate_remote_region(name, quote)

    def test_offices_residence_workation_and_negation_are_not_remote_permissions(self):
        for quote in [
            "Our office is in Germany.", "You must live in Germany.",
            "Remote work from Germany is not permitted.", "A temporary workation allows remote work from Germany.",
            "Our German office has a hybrid work model.",
        ]:
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                validate_remote_region("Germany", quote)

    def test_region_objects_become_the_existing_public_string_list(self):
        job = JobInput(title="Developer", description="Fully remote from Germany only.")
        extraction = empty_extraction()
        extraction["remote"] = {
            "mode": "remote", "evidence_line": 2, "evidence_quote": job.description,
            "locations": [{"name": "Germany", "evidence_line": 2, "evidence_quote": job.description}],
        }
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepare_job(job))
        self.assertEqual(analysis.remote.locations, ["Germany"])

    def test_onsite_never_has_remote_regions(self):
        job = JobInput(title="Developer", description="This is an on-site role.")
        extraction = empty_extraction()
        extraction["remote"] = {
            "mode": "onsite", "evidence_line": 2, "evidence_quote": job.description,
            "locations": [{"name": "Germany", "evidence_line": 2, "evidence_quote": job.description}],
        }
        with self.assertRaisesRegex(ValueError, "cannot have remote regions"):
            build_analysis(ModelExtraction.model_validate(extraction), prepare_job(job))

    def test_vague_mobile_work_and_negated_remote_work_are_not_fully_remote(self):
        for quote in ["Mobile working possible.", "Remote work is not allowed.", "This is not fully remote."]:
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                validate_work_mode("remote", quote)

    def test_hybrid_cloud_and_negated_hybrid_are_not_work_policies(self):
        for quote in ["We build hybrid cloud products.", "No remote work; five days in the office."]:
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                validate_work_mode("hybrid", quote)


class TestLanguageLevelCleaning(unittest.TestCase):
    def test_level_is_shortened_while_the_source_proficiency_stays(self):
        evidence = "High proficiency in spoken and written English is a must."
        self.assertEqual(clean_language_level("High proficiency in spoken and written English", evidence), "High proficiency")
        self.assertEqual(clean_language_level("Gute - sehr gute", "Gute - sehr gute Deutschkenntnisse."), "Gute - sehr gute")
        self.assertEqual(clean_language_level("B2/C1", "English B2/C1 is required."), "B2/C1")
        self.assertEqual(clean_language_level("DSH-2", "German DSH-2 is required."), "DSH-2")

    def test_absent_and_invented_levels_stay_distinct(self):
        self.assertIsNone(clean_language_level(None, "German is required."))
        with self.assertRaises(ValueError):
            clean_language_level("B2", "Good German is required.")
        with self.assertRaises(ValueError):
            clean_language_level(None, "Good German is required.")


if __name__ == "__main__":
    unittest.main()
