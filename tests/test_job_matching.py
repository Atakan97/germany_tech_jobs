import unittest
from datetime import timedelta

from job_matching.ranking import rank_jobs
from job_matching.scoring import (
    label_for_score, score_job_from_text, score_job_with_analysis,
)
from job_matching.technologies import find_technologies, skill_keys
from tests.matching_helpers import (
    NOW, language, make_analysis, make_job, make_profile, skill,
)


def component_named(match, name):
    return next(component for component in match.components if component.name == name)


class TestLabels(unittest.TestCase):
    def test_the_thresholds_split_the_scores_into_three_labels(self):
        expected_labels = {100: "strong", 70: "strong", 69: "medium", 40: "medium", 39: "weak", 0: "weak"}
        for score, label in expected_labels.items():
            with self.subTest(score=score):
                self.assertEqual(label_for_score(score), label)


class TestTechnologies(unittest.TestCase):
    def test_a_technology_is_a_whole_word(self):
        self.assertEqual(find_technologies("We use JavaScript."), ["JavaScript"])
        self.assertEqual(find_technologies("We use PostgreSQL."), ["PostgreSQL"])

    def test_technologies_with_special_characters_are_found(self):
        self.assertEqual(set(find_technologies("C# and Node.js")), {"C#", "Node.js"})

    def test_the_word_rest_alone_is_not_a_technology(self):
        self.assertEqual(find_technologies("Enjoy the rest of the day."), [])
        self.assertEqual(find_technologies("Build a REST API."), ["REST"])

    def test_different_spellings_of_a_skill_have_the_same_key(self):
        self.assertEqual(skill_keys("nodejs"), skill_keys("Node.js"))
        self.assertEqual(skill_keys("C#/.NET"), {"c#", ".net"})


class TestEstimatedScore(unittest.TestCase):
    def test_a_profile_with_every_technology_of_the_job_gets_the_full_score(self):
        match = score_job_from_text(make_profile(), make_job())
        self.assertEqual(match.score, 100)
        self.assertEqual(match.label, "strong")
        self.assertEqual(match.score_kind, "estimated")
        self.assertEqual(match.matched_skills, ["Python", "Docker"])
        self.assertEqual(match.missing_skills, [])

    def test_a_missing_technology_lowers_the_score_and_is_listed(self):
        job = make_job(description="Python and Kubernetes.")
        match = score_job_from_text(make_profile(), job)
        # Skills: 30 of 60 points. Seniority: 10 of 10 points. 40 / 70 is 57.
        self.assertEqual(match.score, 57)
        self.assertEqual(match.label, "medium")
        self.assertEqual(match.matched_skills, ["Python"])
        self.assertEqual(match.missing_skills, ["Kubernetes"])

    def test_a_text_without_a_known_technology_earns_no_skill_points(self):
        job = make_job(title="Junior Developer", description="We build great things.")
        match = score_job_from_text(make_profile(), job)
        skills = component_named(match, "skills")
        self.assertEqual(skills.points_earned, 0)
        self.assertEqual(skills.points_possible, 60)
        # Only the seniority points are earned: 10 of 70 points.
        self.assertEqual(match.score, 14)
        self.assertEqual(match.label, "weak")

    def test_a_title_without_a_junior_word_is_half_a_step_away_from_a_junior_profile(self):
        match = score_job_from_text(make_profile(), make_job(title="Python Developer"))
        seniority = component_named(match, "seniority")
        self.assertEqual(seniority.points_earned, 5)
        # Skills: 60 of 60 points. Seniority: 5 of 10 points. 65 / 70 is 93.
        self.assertEqual(match.score, 93)

    def test_a_remote_only_profile_gets_a_warning_for_an_office_job(self):
        match = score_job_from_text(make_profile(remote_only=True), make_job())
        self.assertEqual(component_named(match, "workplace").points_earned, 0)
        self.assertEqual(match.warnings,
                         ["You only want remote roles, but this role does not say it is remote."])
        self.assertGreater(match.score, 0)

    def test_a_remote_only_profile_likes_a_remote_job(self):
        match = score_job_from_text(make_profile(remote_only=True), make_job(remote_guess=True))
        self.assertEqual(component_named(match, "workplace").points_earned, 10)
        self.assertEqual(match.warnings, [])

    def test_a_preferred_location_or_a_remote_job_fits(self):
        profile = make_profile(preferred_locations=["berlin"])
        berlin_job = make_job(location="Berlin, Germany")
        remote_job = make_job(location="Hamburg, Germany", remote_guess=True)
        hamburg_job = make_job(location="Hamburg, Germany")
        self.assertEqual(component_named(score_job_from_text(profile, berlin_job), "workplace").points_earned, 10)
        self.assertEqual(component_named(score_job_from_text(profile, remote_job), "workplace").points_earned, 10)
        self.assertEqual(component_named(score_job_from_text(profile, hamburg_job), "workplace").points_earned, 0)

    def test_a_profile_without_location_preference_does_not_rate_the_workplace(self):
        match = score_job_from_text(make_profile(), make_job())
        self.assertEqual(component_named(match, "workplace").points_possible, 0)


class TestAnalyzedScore(unittest.TestCase):
    def test_required_and_preferred_skills_are_rated_separately(self):
        analysis = make_analysis(
            required_skills=[skill("Python"), skill("Kubernetes")],
            preferred_skills=[skill("Docker")],
        )
        match = score_job_with_analysis(make_profile(), make_job(), analysis)
        self.assertEqual(match.score_kind, "analyzed")
        self.assertEqual(component_named(match, "required_skills").points_earned, 22.5)
        self.assertEqual(component_named(match, "preferred_skills").points_earned, 15)
        # 22.5 + 15 + 10 (seniority from the title) = 47.5 of 70 points. 47.5 / 70 is 68.
        self.assertEqual(match.score, 68)
        self.assertEqual(match.matched_skills, ["Python", "Docker"])
        self.assertEqual(match.missing_skills, ["Kubernetes"])

    def test_one_alternative_is_enough_to_meet_a_group(self):
        analysis = make_analysis(skill_groups=[{
            "kind": "alternatives", "requirement": "required",
            "skills": ["Java", "Kotlin"], "evidence": "Java or Kotlin",
        }])
        profile = make_profile(skills=[{"name": "Kotlin", "evidence": None}])
        match = score_job_with_analysis(profile, make_job(), analysis)
        self.assertEqual(match.matched_skills, ["Java or Kotlin"])
        self.assertEqual(match.score, 100)

    def test_a_group_of_examples_is_not_a_requirement(self):
        analysis = make_analysis(skill_groups=[{
            "kind": "examples", "requirement": "required",
            "skills": ["Java", "Kotlin"], "evidence": "for example Java or Kotlin",
        }])
        match = score_job_with_analysis(make_profile(), make_job(), analysis)
        self.assertEqual(component_named(match, "required_skills").points_possible, 0)

    def test_too_little_experience_lowers_the_score_and_gives_a_warning(self):
        analysis = make_analysis(experience={"min_years": 3, "max_years": None, "evidence": "3+ years"})
        profile = make_profile(years_of_experience=1)
        match = score_job_with_analysis(profile, make_job(), analysis)
        self.assertAlmostEqual(component_named(match, "experience").points_earned, 10 / 3)
        self.assertEqual(match.warnings,
                         ["The posting asks for at least 3 years of experience. Your profile has 1."])

    def test_enough_experience_earns_all_points(self):
        analysis = make_analysis(experience={"min_years": 2, "max_years": None, "evidence": "2+ years"})
        match = score_job_with_analysis(make_profile(years_of_experience=2), make_job(), analysis)
        self.assertEqual(component_named(match, "experience").points_earned, 10)
        self.assertEqual(match.warnings, [])

    def test_experience_is_not_rated_when_the_profile_has_no_years(self):
        analysis = make_analysis(experience={"min_years": 2, "max_years": None, "evidence": "2+ years"})
        match = score_job_with_analysis(make_profile(years_of_experience=None), make_job(), analysis)
        self.assertEqual(component_named(match, "experience").points_possible, 0)

    def test_a_required_language_that_is_missing_gives_a_warning_but_not_a_zero_score(self):
        analysis = make_analysis(
            required_skills=[skill("Python")],
            languages=[language("German", "required", "B2"), language("English", "preferred")],
        )
        match = score_job_with_analysis(make_profile(), make_job(), analysis)
        self.assertEqual(component_named(match, "languages").points_earned, 0)
        self.assertEqual(match.warnings, ["German is required, but it is not in your profile."])
        self.assertGreater(match.score, 0)

    def test_a_language_level_below_the_required_level_earns_half_the_points(self):
        analysis = make_analysis(languages=[language("German", "required", "B2")])
        profile = make_profile(languages=[{"language": "German", "level": "B1", "evidence": None}])
        match = score_job_with_analysis(profile, make_job(), analysis)
        self.assertEqual(component_named(match, "languages").points_earned, 7.5)
        self.assertEqual(match.warnings, ["German B2 is required. Your profile says B1."])

    def test_a_level_that_is_not_a_cefr_level_cannot_be_too_low(self):
        analysis = make_analysis(languages=[language("German", "required", "B2")])
        profile = make_profile(languages=[{"language": "german", "level": "fluent", "evidence": None}])
        match = score_job_with_analysis(profile, make_job(), analysis)
        self.assertEqual(component_named(match, "languages").points_earned, 15)
        self.assertEqual(match.warnings, [])

    def test_the_seniority_of_the_analysis_is_used_before_the_title(self):
        analysis = make_analysis(seniority={"level": "senior", "evidence": "Senior"})
        match = score_job_with_analysis(make_profile(), make_job(), analysis)
        self.assertEqual(component_named(match, "seniority").points_earned, 0)
        self.assertEqual(match.warnings, ["The role looks senior, but your profile says junior."])

    def test_the_work_arrangement_of_the_analysis_is_used_before_the_collector_guess(self):
        analysis = make_analysis(remote={"mode": "onsite", "locations": [], "evidence": "On site"})
        job = make_job(remote_guess=True)
        match = score_job_with_analysis(make_profile(remote_only=True), job, analysis)
        self.assertEqual(component_named(match, "workplace").points_earned, 0)


class TestRanking(unittest.TestCase):
    def ranked_keys(self, jobs_with_analysis, offset=0, limit=20):
        page = rank_jobs(make_profile(), jobs_with_analysis, offset, limit)
        return [ranked.job["dedupe_key"] for ranked in page.items]

    def test_the_best_score_comes_first_and_newer_jobs_win_a_tie(self):
        older = (NOW - timedelta(days=2)).isoformat()
        jobs = [
            (make_job("no-match", title="Junior Developer", description="Nothing known."), None),
            (make_job("match-older", published_at=older), None),
            (make_job("match-newer"), None),
        ]
        self.assertEqual(self.ranked_keys(jobs), ["match-newer", "match-older", "no-match"])

    def test_a_job_with_an_analysis_gets_an_analyzed_score(self):
        analysis = make_analysis(required_skills=[skill("Python")])
        page = rank_jobs(make_profile(), [(make_job("a"), analysis), (make_job("b"), None)], 0, 20)
        kinds = {ranked.job["dedupe_key"]: ranked.match.score_kind for ranked in page.items}
        self.assertEqual(kinds, {"a": "analyzed", "b": "estimated"})

    def test_pages_use_an_offset_and_report_the_next_one(self):
        jobs = [(make_job(f"job-{number}", published_at=(NOW - timedelta(hours=number)).isoformat()), None)
                for number in range(1, 4)]
        first_page = rank_jobs(make_profile(), jobs, 0, 2)
        self.assertEqual(first_page.total_count, 3)
        self.assertEqual(first_page.next_offset, 2)
        second_page = rank_jobs(make_profile(), jobs, 2, 2)
        self.assertEqual([ranked.job["dedupe_key"] for ranked in second_page.items], ["job-3"])
        self.assertIsNone(second_page.next_offset)


if __name__ == "__main__":
    unittest.main()
