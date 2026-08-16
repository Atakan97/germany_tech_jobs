import unittest
from services.scorer_service import calc_match_score, is_token_negated, nlp


class TestScoringService(unittest.TestCase):

    def test_calc_match_score_positive_skills(self):
        text = "We are looking for a Python developer with Docker and AWS experience."
        score = calc_match_score(text)
        # Python (+1) + Docker (+1) + AWS (+1) = 3
        self.assertEqual(score, 3)

    def test_calc_match_score_with_negation(self):
        text = "We do not use Java or Python. C# experience is required."
        score = calc_match_score(text)
        # Java and Python are negated (0), C# is required (+1) = 1
        self.assertEqual(score, 1)

    def test_calc_match_score_junior_and_english(self):
        text = "Junior Python Developer position. Fluent English is required."
        score = calc_match_score(text)
        # Junior (+3) + Python (+1) + English (+1) = 5
        self.assertEqual(score, 5)

    def test_calc_match_score_empty_or_none(self):
        self.assertEqual(calc_match_score(""), 0)
        self.assertEqual(calc_match_score(None), 0)

    def test_is_token_negated_helper(self):
        if nlp is not None:
            doc = nlp("We do not require Java knowledge.")
            java_token = [t for t in doc if t.lower_ == "java"][0]
            self.assertTrue(is_token_negated(java_token))

            doc2 = nlp("We actively use Java daily.")
            java_token2 = [t for t in doc2 if t.lower_ == "java"][0]
            self.assertFalse(is_token_negated(java_token2))


if __name__ == "__main__":
    unittest.main()
