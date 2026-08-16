import spacy
from typing import Optional, Set
import config

# Load spaCy model for English
nlp = spacy.load("en_core_web_sm", disable=["ner"])

NEGATION_WORDS = {"no", "not", "never", "without", "n't", "neither", "nor", "none"}


# Checks if a token is modified by a negation word in the syntactic dependency tree
def is_token_negated(token) -> bool:
    # Check direct children of the token
    for child in token.children:
        if child.dep_ == "neg" or child.lower_ in NEGATION_WORDS:
            return True

    # Check parent/head verb for negation (e.g. "We do not use Python")
    head = token.head
    if head != token:
        for child in head.children:
            if child.dep_ == "neg" or child.lower_ in NEGATION_WORDS:
                return True

        # Check grandparent head (e.g. "do not require knowledge of Python")
        grand_head = head.head
        if grand_head != head:
            for child in grand_head.children:
                if child.dep_ == "neg" or child.lower_ in NEGATION_WORDS:
                    return True

    return False


# Calculate CV match score using Rule-Based NLP with syntactic dependency parsing
def calc_match_score(text: Optional[str]) -> int:
    if not text:
        return 0

    score = 0
    text_lower = text.lower()
    doc = nlp(text_lower)
    matched_skills: Set[str] = set()

    for skill in config.PROFILE_SKILLS:
        skill_lower = skill.lower()

        if skill_lower not in text_lower:
            continue

        # Multi-word or special character skill (e.g. "c#", "ci/cd", "spring boot", "node.js")
        if any(ch in skill_lower for ch in [" ", "/", ".", "#"]):
            root_word = skill_lower.replace("#", " ").replace("/", " ").replace(".", " ").split()[0]
            negated = False
            for token in doc:
                if token.text == root_word:
                    if is_token_negated(token):
                        negated = True
                        break
            if not negated:
                matched_skills.add(skill_lower)
        else:
            # Single-word skill (e.g. "python", "java", "docker", "aws", "react")
            for token in doc:
                if token.text == skill_lower:
                    if not is_token_negated(token):
                        matched_skills.add(skill_lower)
                        break

    score += len(matched_skills)

    # Junior keyword bonus (+3)
    for keyword in config.JUNIOR_KEYWORDS:
        if keyword in text_lower:
            root_word = keyword.split()[0]
            negated = False
            for token in doc:
                if token.text == root_word:
                    if is_token_negated(token):
                        negated = True
                        break
            if not negated:
                score += 3
                break

    # English keyword bonus (+1)
    if "english" in text_lower:
        for token in doc:
            if token.text == "english" and not is_token_negated(token):
                score += 1
                break

    return score
