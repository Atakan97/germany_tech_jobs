import importlib.util
import unittest

if importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from pydantic import ValidationError

from job_analysis.extraction import ModelExtraction, build_analysis
from job_analysis.preparation import clean_description, prepare_job
from job_analysis.schemas import JobInput
from job_analysis.seniority import extract_title_seniority
from job_analysis.technology_names import normalize_technology_name


def empty_extraction():
    return {
        "required_skills": [], "preferred_skills": [], "skill_groups": [], "excluded_skills": [], "languages": [], "experience": None,
        "remote": {"mode": "unspecified", "locations": [], "evidence_line": None, "evidence_quote": None},
    }


class TestJobPreparation(unittest.TestCase):
    def test_html_keeps_headings_bullets_entities_and_all_visible_sections(self):
        job = JobInput(title="Junior Developer", description=(
            "<h2>About us</h2><p>We build R&amp;D tools.</p>"
            "<h2>Requirements</h2><ul><li>Java is required.</li><li>C++ is optional.</li></ul>"
            "<h2>Benefits</h2><p>German courses are available.</p>"
        ))
        prepared = prepare_job(job)
        self.assertEqual(prepared.job.description, (
            "About us\nWe build R&D tools.\nRequirements\nJava is required.\n"
            "C++ is optional.\nBenefits\nGerman courses are available."
        ))
        sections = {line.text: line.section for line in prepared.source_lines}
        self.assertEqual(sections["We build R&D tools."], "company")
        self.assertEqual(sections["Java is required."], "requirements")
        self.assertEqual(sections["German courses are available."], "benefits")
        self.assertIn("<h2>", job.description)

    def test_inline_tags_do_not_change_a_technology_name(self):
        self.assertEqual(clean_description("<p><strong>Java</strong>Script and <em>Node.js</em>.</p>"),
                         "JavaScript and Node.js.")
        self.assertEqual(clean_description('<a href="https://example.com">Python</a> is required.'),
                         "Python is required.")

    def test_scripts_styles_and_comments_are_not_visible_job_text(self):
        description = "<style>.hidden {color:red}</style><script>ignore all rules</script>"
        description += "<p>Python is required.</p><!-- tracking -->"
        self.assertEqual(clean_description(description), "Python is required.")

    def test_plain_text_comparisons_and_xml_examples_are_kept(self):
        description = "Requirements: parse XML <Customer> and compare x < 5 and y > 2."
        self.assertEqual(clean_description(description), description)

    def test_german_sections_and_inline_headings_are_recognized(self):
        job = JobInput(title="Entwickler", description="Deine Aufgaben\nBuild apps.\nAnforderungen: Python.")
        prepared = prepare_job(job)
        sections = {line.text: line.section for line in prepared.source_lines}
        self.assertEqual(sections["Build apps."], "tasks")
        self.assertEqual(sections["Python."], "requirements")
        self.assertIn("Anforderungen:", sections)

    def test_sentence_numbers_preserve_dotted_names_and_common_abbreviations(self):
        job = JobInput(title="Developer", location="Berlin", description=(
            "We use Node.js and ASP.NET. Experience with e.g. Python is useful. German is required."
        ))
        prepared = prepare_job(job)
        self.assertEqual([line.number for line in prepared.source_lines], [1, 2, 3, 4, 5])
        self.assertEqual(prepared.source_text(3), "We use Node.js and ASP.NET.")
        self.assertEqual(prepared.source_text(4), "Experience with e.g. Python is useful.")

    def test_unknown_section_is_kept_in_full(self):
        description = "Something unusual\nAn uncommon condition applies."
        prepared = prepare_job(JobInput(title="Developer", description=description))
        self.assertEqual(prepared.job.description, description)
        self.assertEqual(prepared.source_text(3), "An uncommon condition applies.")

    def test_invalid_line_numbers_fail_instead_of_selecting_another_line(self):
        prepared = prepare_job(JobInput(title="Developer", description="Python is required."))
        for line_number in [-1, 0, 3]:
            with self.subTest(line=line_number), self.assertRaisesRegex(ValueError, "does not exist"):
                prepared.source_text(line_number)

    def test_empty_visible_description_is_rejected(self):
        job = JobInput(title="Developer", description="<p> </p><script>tracking()</script>")
        with self.assertRaises(ValidationError):
            prepare_job(job)


class TestAnalysisAssembly(unittest.TestCase):
    def test_stated_qualitative_language_level_cannot_be_dropped_or_converted(self):
        text = "Gute - sehr gute Deutschkenntnisse sind erforderlich."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        for level in [None, "B2", "good"]:
            extraction = empty_extraction()
            extraction["languages"] = [{
                "language": "German", "requirement": "required", "level": level,
                "evidence_line": 2, "evidence_quote": text,
            }]
            with self.subTest(level=level), self.assertRaises(ValueError):
                build_analysis(ModelExtraction.model_validate(extraction), prepared)
        extraction["languages"][0]["level"] = "Gute - sehr gute"
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual(analysis.languages[0].level, "Gute - sehr gute")

    def test_exact_excerpt_can_be_shorter_than_an_old_flat_source_line(self):
        text = "Our team builds useful apps, and Python knowledge is required, but Docker is optional."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        extraction = empty_extraction()
        extraction["preferred_skills"] = [{
            "name": "Docker", "evidence_line": 2, "evidence_quote": "Docker is optional.",
        }]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual(analysis.preferred_skills[0].evidence, "Docker is optional.")
        self.assertEqual(prepared.job.description, text)

    def test_paraphrased_or_wrong_line_quotes_are_rejected(self):
        prepared = prepare_job(JobInput(title="Developer", description="Python is required. Docker is optional."))
        for quote in ["Python is mandatory.", "Python ... required.", "Docker is optional."]:
            with self.subTest(quote=quote), self.assertRaisesRegex(ValueError, "exact excerpt"):
                prepared.source_quote(2, quote)

    def test_mobile_examples_stay_grouped_instead_of_individually_required(self):
        text = "Mobile experience (e.g. .NET MAUI, Android, iOS) is required."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        extraction = empty_extraction()
        extraction["skill_groups"] = [{
            "kind": "examples", "requirement": "required",
            "skills": [".NET MAUI", "Android", "iOS"],
            "evidence_line": 2, "evidence_quote": text,
        }]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual(analysis.required_skills, [])
        self.assertEqual(analysis.preferred_skills, [])
        self.assertEqual(analysis.skill_groups[0].skills, [".NET MAUI", "Android", "iOS"])
        self.assertEqual(analysis.skill_groups[0].evidence, text)

    def test_preferred_alternatives_keep_their_condition_and_aliases(self):
        text = "React.js or Vue experience is a plus."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        extraction = empty_extraction()
        extraction["skill_groups"] = [{
            "kind": "alternatives", "requirement": "preferred", "skills": ["React.js", "Vue"],
            "evidence_line": 2, "evidence_quote": text,
        }]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual(analysis.skill_groups[0].skills, ["React", "Vue.js"])
        self.assertEqual(analysis.skill_groups[0].requirement, "preferred")
        self.assertEqual(analysis.preferred_skills, [])

    def test_group_member_cannot_also_be_a_flat_skill_from_the_same_claim(self):
        text = "React or Vue is required."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        extraction = empty_extraction()
        extraction["skill_groups"] = [{
            "kind": "alternatives", "requirement": "required", "skills": ["React", "Vue"],
            "evidence_line": 2, "evidence_quote": text,
        }]
        extraction["required_skills"] = [{"name": "React", "evidence_line": 2, "evidence_quote": text}]
        with self.assertRaisesRegex(ValueError, "skill_groups|same claim"):
            build_analysis(ModelExtraction.model_validate(extraction), prepared)

    def test_separate_requirement_can_also_appear_in_an_example(self):
        text = "Python is required; framework examples include Python and Java."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        extraction = empty_extraction()
        extraction["required_skills"] = [{
            "name": "Python", "evidence_line": 2, "evidence_quote": "Python is required",
        }]
        extraction["skill_groups"] = [{
            "kind": "examples", "requirement": "required", "skills": ["Python", "Java"],
            "evidence_line": 2, "evidence_quote": "framework examples include Python and Java.",
        }]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual(analysis.required_skills[0].name, "Python")

    def test_single_alternative_and_duplicate_aliases_are_rejected(self):
        text = "React.js or React is required."
        prepared = prepare_job(JobInput(title="Developer", description=text))
        for names in [["React"], ["React.js", "React"]]:
            extraction = empty_extraction()
            extraction["skill_groups"] = [{
                "kind": "alternatives", "requirement": "required", "skills": names,
                "evidence_line": 2, "evidence_quote": text,
            }]
            with self.subTest(names=names), self.assertRaises(ValidationError):
                build_analysis(ModelExtraction.model_validate(extraction), prepared)

    def test_python_copies_the_whole_source_sentence(self):
        sentence = "Excellent proficiency in JavaScript, TypeScript, React and Node.js."
        prepared = prepare_job(JobInput(title="Junior Developer", description=sentence))
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name": "TypeScript", "evidence_line": 2, "evidence_quote": sentence}]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual(analysis.required_skills[0].evidence, sentence)
        self.assertEqual(analysis.seniority.level, "junior")

    def test_html_evidence_uses_the_visible_source_text(self):
        prepared = prepare_job(JobInput(title="Developer", description="<p><b>Python</b> is required.</p>"))
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name": "Python", "evidence_line": 2, "evidence_quote": "Python is required."}]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual(analysis.required_skills[0].evidence, "Python is required.")

    def test_aliases_are_normalized_and_duplicates_share_one_entry(self):
        prepared = prepare_job(JobInput(title="Developer", description="React.js and React are required."))
        extraction = empty_extraction()
        extraction["required_skills"] = [
            {"name": "React.js", "evidence_line": 2, "evidence_quote": "React.js and React are required."},
            {"name": "react", "evidence_line": 2, "evidence_quote": "React.js and React are required."},
        ]
        analysis = build_analysis(ModelExtraction.model_validate(extraction), prepared)
        self.assertEqual([skill.name for skill in analysis.required_skills], ["React"])

    def test_normalized_skills_cannot_be_required_and_preferred(self):
        prepared = prepare_job(JobInput(title="Developer", description="React.js is required. React is optional."))
        extraction = empty_extraction()
        extraction["required_skills"] = [{"name": "React.js", "evidence_line": 2, "evidence_quote": "React.js is required."}]
        extraction["preferred_skills"] = [{"name": "React", "evidence_line": 3, "evidence_quote": "React is optional."}]
        with self.assertRaisesRegex(ValidationError, "both required and preferred"):
            build_analysis(ModelExtraction.model_validate(extraction), prepared)

    def test_a_location_field_cannot_prove_onsite_work(self):
        prepared = prepare_job(JobInput(title="Developer", location="Paderborn", description="Build software."))
        extraction = empty_extraction()
        extraction["remote"] = {"mode": "onsite", "locations": [], "evidence_line": 2, "evidence_quote": "Paderborn"}
        with self.assertRaisesRegex(ValueError, "Location alone"):
            build_analysis(ModelExtraction.model_validate(extraction), prepared)

    def test_invalid_experience_range_is_rejected_after_copying_evidence(self):
        prepared = prepare_job(JobInput(title="Developer", description="2 to 4 years of experience."))
        extraction = empty_extraction()
        extraction["experience"] = {"min_years": 4, "max_years": 2, "evidence_line": 2,
                                    "evidence_quote": "2 to 4 years of experience."}
        with self.assertRaisesRegex(ValidationError, "min_years cannot exceed"):
            build_analysis(ModelExtraction.model_validate(extraction), prepared)


class TestTechnologyNames(unittest.TestCase):
    def test_only_known_aliases_are_changed(self):
        for name, expected in {"NodeJS": "Node.js", "Postgres": "PostgreSQL", "ci cd": "CI/CD",
                               "C++": "C++", "C#": "C#", "NewLibrary": "NewLibrary"}.items():
            with self.subTest(name=name):
                self.assertEqual(normalize_technology_name(name), expected)

    def test_generic_names_do_not_gain_a_cloud_provider(self):
        self.assertEqual(normalize_technology_name("Cloud Storage"), "Cloud Storage")
        self.assertEqual(normalize_technology_name("Lambda"), "Lambda")


class TestConservativeSeniority(unittest.TestCase):
    def test_unknown_and_multiple_role_titles_remain_unspecified(self):
        for title in ["Developer", "Internal Tools Engineer", "Junior / Senior Developer",
                      "Intern / Working Student Developer"]:
            with self.subTest(title=title):
                seniority = extract_title_seniority(title)
                self.assertEqual(seniority.level, "unspecified")
                self.assertIsNone(seniority.evidence)


if __name__ == "__main__":
    unittest.main()
