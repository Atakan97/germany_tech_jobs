import unittest
from datetime import datetime, timedelta, timezone

from services.job_search import JobSearchFilters, search_jobs, split_keywords

NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


def make_job(dedupe_key="job", **changes):
    job = {
        "dedupe_key": dedupe_key,
        "title": "Software Engineer",
        "company": "Example Company",
        "location": "Berlin, Germany",
        "remote_guess": False,
        "description": "We build web applications.",
        "published_at": (NOW - timedelta(hours=1)).isoformat(),
    }
    job.update(changes)
    return job


def found_keys(jobs, filters, offset=0, limit=20):
    page = search_jobs(jobs, filters, offset, limit, now=NOW)
    return [job["dedupe_key"] for job in page.items]


class TestSplitKeywords(unittest.TestCase):
    def test_commas_separate_keywords_and_spaces_stay_inside_a_keyword(self):
        self.assertEqual(split_keywords("Python,  spring boot "), ("Python", "spring boot"))

    def test_empty_parts_are_removed(self):
        self.assertEqual(split_keywords(" , ,"), ())
        self.assertEqual(split_keywords(""), ())


class TestKeywordSearch(unittest.TestCase):
    def test_every_keyword_must_appear_in_title_company_or_description(self):
        jobs = [
            make_job("python-docker", description="Python and Docker are used."),
            make_job("python-only", description="Python is used."),
        ]
        filters = JobSearchFilters(keywords=("python", "docker"))
        self.assertEqual(found_keys(jobs, filters), ["python-docker"])

    def test_keyword_is_a_whole_word_so_java_does_not_find_javascript(self):
        jobs = [
            make_job("javascript", description="We use JavaScript."),
            make_job("java", description="We use Java."),
        ]
        self.assertEqual(found_keys(jobs, JobSearchFilters(keywords=("java",))), ["java"])

    def test_keywords_with_special_characters_work(self):
        jobs = [make_job("csharp", description="Experience with C# is needed.")]
        self.assertEqual(found_keys(jobs, JobSearchFilters(keywords=("c#",))), ["csharp"])

    def test_title_match_ranks_above_description_match(self):
        jobs = [
            make_job("description-match", description="Python is used."),
            make_job("title-match", title="Python Developer"),
        ]
        self.assertEqual(found_keys(jobs, JobSearchFilters(keywords=("python",))),
                         ["title-match", "description-match"])

    def test_equal_relevance_shows_the_newest_job_first(self):
        jobs = [
            make_job("older", published_at=(NOW - timedelta(hours=5)).isoformat()),
            make_job("newer", published_at=(NOW - timedelta(hours=1)).isoformat()),
        ]
        self.assertEqual(found_keys(jobs, JobSearchFilters()), ["newer", "older"])


class TestOtherFilters(unittest.TestCase):
    def test_location_matches_part_of_the_text_without_case(self):
        jobs = [make_job("berlin", location="Berlin, Germany"),
                make_job("hamburg", location="Hamburg, Germany")]
        self.assertEqual(found_keys(jobs, JobSearchFilters(location="berlin")), ["berlin"])

    def test_remote_only_hides_jobs_that_are_not_remote(self):
        jobs = [make_job("remote", remote_guess=True), make_job("office", remote_guess=False)]
        self.assertEqual(found_keys(jobs, JobSearchFilters(remote_only=True)), ["remote"])
        self.assertCountEqual(found_keys(jobs, JobSearchFilters(remote_only=False)),
                              ["remote", "office"])

    def test_seniority_junior_and_mid(self):
        jobs = [
            make_job("junior", title="Junior Software Engineer"),
            make_job("graduate", title="Graduate Python Developer"),
            make_job("mid", title="Software Engineer"),
            make_job("international", title="International Software Engineer"),
        ]
        self.assertCountEqual(found_keys(jobs, JobSearchFilters(seniority="junior")),
                              ["junior", "graduate"])
        self.assertCountEqual(found_keys(jobs, JobSearchFilters(seniority="mid")),
                              ["mid", "international"])

    def test_publication_period_hides_older_and_undated_jobs(self):
        jobs = [
            make_job("today", published_at=(NOW - timedelta(hours=2)).isoformat()),
            make_job("two-days", published_at=(NOW - timedelta(days=2)).isoformat()),
            make_job("five-days", published_at=(NOW - timedelta(days=5)).isoformat()),
            make_job("undated", published_at=None),
        ]
        self.assertEqual(found_keys(jobs, JobSearchFilters(posted_within_days=1)), ["today"])
        self.assertEqual(found_keys(jobs, JobSearchFilters(posted_within_days=3)),
                         ["today", "two-days"])
        self.assertEqual(found_keys(jobs, JobSearchFilters(posted_within_days=7)),
                         ["today", "two-days", "five-days"])

    def test_filters_work_together(self):
        jobs = [
            make_job("match", title="Junior Python Developer", location="Berlin", remote_guess=True),
            make_job("wrong-city", title="Junior Python Developer", location="Munich", remote_guess=True),
            make_job("not-remote", title="Junior Python Developer", location="Berlin"),
        ]
        filters = JobSearchFilters(keywords=("python",), location="Berlin", remote_only=True,
                                   seniority="junior")
        self.assertEqual(found_keys(jobs, filters), ["match"])


class TestPaging(unittest.TestCase):
    def setUp(self):
        # Job "0" is the newest, so the order of the results is 0, 1, 2.
        self.jobs = [make_job(str(number), published_at=(NOW - timedelta(hours=number + 1)).isoformat())
                     for number in range(3)]

    def test_first_page_has_a_next_offset_and_the_total_count(self):
        page = search_jobs(self.jobs, JobSearchFilters(), offset=0, limit=2, now=NOW)
        self.assertEqual([job["dedupe_key"] for job in page.items], ["0", "1"])
        self.assertEqual(page.total_count, 3)
        self.assertEqual(page.next_offset, 2)

    def test_last_page_has_no_next_offset(self):
        page = search_jobs(self.jobs, JobSearchFilters(), offset=2, limit=2, now=NOW)
        self.assertEqual([job["dedupe_key"] for job in page.items], ["2"])
        self.assertIsNone(page.next_offset)

    def test_offset_after_the_last_job_gives_an_empty_page(self):
        page = search_jobs(self.jobs, JobSearchFilters(), offset=10, limit=2, now=NOW)
        self.assertEqual(page.items, [])
        self.assertEqual(page.total_count, 3)
        self.assertIsNone(page.next_offset)


if __name__ == "__main__":
    unittest.main()

