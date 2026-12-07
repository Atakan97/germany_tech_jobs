"""Find known technology mentions without deciding whether they are requirements."""

import re

from .preparation import PreparedJob, SECTION_HEADINGS
from .technology_names import TECHNOLOGY_NAMES, normalize_technology_name


# Longer names must match first: .NET MAUI is not a separate .NET mention.
TECHNOLOGY_PATTERN = re.compile(
    r"(?<!\w)(?:" + "|".join(
        re.escape(name) for name in sorted(TECHNOLOGY_NAMES, key=len, reverse=True)
    ) + r")(?!\w)",
    re.IGNORECASE,
)
CONTEXT_SECTIONS = {"tasks", "company", "benefits"}
ADDITIONAL_SECTION_HEADINGS = {
    "your responsibilities": "tasks",
    "your role": "tasks",
    "our offer": "benefits",
    "your background": "requirements",
}
APPLICANT_REQUIREMENT_PATTERN = re.compile(
    r"\b(?:must have|you (?:have|bring|need)|knowledge of|experience with|proficiency in|"
    r"(?:is|are) required|du (?:hast|bringst)|kenntnisse|erfahrung mit|voraussetzung)\b",
    re.IGNORECASE,
)
CONTEXT_ACTION_PATTERN = re.compile(
    r"\b(?:assist|support|develop|build|maintain|we use|our stack|training|courses?|"
    r"du entwickelst|du unterstützt|entwicklung|datenbankentwicklung|weiterentwicklung|"
    r"einarbeitung|schulungen)\b", re.IGNORECASE,
)


def technology_matches(text: str) -> list:
    matches = []
    for match in TECHNOLOGY_PATTERN.finditer(text):
        # A standalone German "Rest" is not the REST protocol. REST API aliases still match.
        if match.group().casefold() == "rest" and match.group() != "REST":
            continue
        matches.append(match)
    return matches


def technology_names_in_text(text: str) -> set[str]:
    return {normalize_technology_name(match.group()) for match in technology_matches(text)}


def technology_occurs_in_quote(name: str, text: str) -> bool:
    if name in technology_names_in_text(text):
        return True
    if name in TECHNOLOGY_NAMES.values():
        return False
    return re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.IGNORECASE) is not None


def source_section(line_number: int, prepared_job: PreparedJob) -> str:
    # Resolve extra headings without changing the original numbered model input.
    for line in reversed(prepared_job.source_lines[:line_number]):
        heading = line.text.strip().rstrip(":").casefold()
        if heading in ADDITIONAL_SECTION_HEADINGS:
            return ADDITIONAL_SECTION_HEADINGS[heading]
        if heading in SECTION_HEADINGS:
            return SECTION_HEADINGS[heading]
    return prepared_job.source_lines[line_number - 1].section


def is_context_only_technology(name: str, prepared_job: PreparedJob) -> bool:
    mentions = [line for line in prepared_job.source_lines
                if line.section not in {"title", "location"} and technology_occurs_in_quote(name, line.text)]
    return bool(mentions) and all(
        source_section(line.number, prepared_job) in CONTEXT_SECTIONS and CONTEXT_ACTION_PATTERN.search(line.text)
        and not APPLICANT_REQUIREMENT_PATTERN.search(line.text)
        for line in mentions
    )


def exclude_context_reference(name: str, line_number: int, quote: str, prepared_job: PreparedJob) -> bool:
    line = prepared_job.source_lines[line_number - 1]
    if (source_section(line.number, prepared_job) not in CONTEXT_SECTIONS or not CONTEXT_ACTION_PATTERN.search(quote)
            or APPLICANT_REQUIREMENT_PATTERN.search(quote)):
        return False
    if is_context_only_technology(name, prepared_job):
        return True
    raise ValueError(f"Use an applicant requirement quote for {name}, not a task/company/training quote.")


def open_example_ranges(text: str) -> list[tuple[int, int]]:
    ranges = []
    for marker in re.finditer(r"\b(?:or similar|oder ähnliche\w*|oder vergleichbare\w*)\b", text, re.IGNORECASE):
        mentions = [match for match in technology_matches(text) if match.end() <= marker.start()]
        if not mentions or text[mentions[-1].end():marker.start()].strip() not in {"", ","}:
            continue
        start = mentions[-1].start()
        for first, second in reversed(list(zip(mentions, mentions[1:]))):
            connector = text[first.end():second.start()].strip()
            if not re.fullmatch(r",\s*(?:(?:and|or|und|oder))?|(?:and|or|und|oder)", connector, re.IGNORECASE):
                break
            start = first.start()
        ranges.append((start, marker.end()))
    return ranges


def normalize_group_kind(kind: str, names: list[str], evidence: str) -> str:
    for start, end in open_example_ranges(evidence):
        if all(technology_occurs_in_quote(name, evidence[start:end]) for name in names):
            return "examples"
    return kind


def grouped_technology_ranges(text: str) -> list[tuple[int, int]]:
    ranges = open_example_ranges(text)
    example_marker = r"\b(?:e\.g\.|z\.\s?b\.|such as|for example|examples include|zum beispiel)"
    for parentheses in re.finditer(r"\([^()]*\)", text):
        if re.search(example_marker, parentheses.group(), re.IGNORECASE):
            ranges.append((parentheses.start(), parentheses.end()))
    marker_pattern = example_marker + r"|\bone or more\b|\b(?:frameworks|technologies|tools|technologien)\s+wie\b"
    for marker in re.finditer(marker_pattern, text, re.IGNORECASE):
        if any(start <= marker.start() < end for start, end in ranges):
            continue
        end = text.find(";", marker.end())
        ranges.append((marker.start(), len(text) if end == -1 else end))
    mentions = technology_matches(text)
    for first, second in zip(mentions, mentions[1:]):
        connector = text[first.end():second.start()].strip()
        if re.fullmatch(r",?\s*(?:or|oder)", connector, re.IGNORECASE):
            ranges.append((first.start(), second.end()))
    return ranges


def validate_individual_skill_context(name: str, quote: str, source: str) -> None:
    quote_start = source.index(quote)
    quote_end = quote_start + len(quote)
    for start, end in grouped_technology_ranges(source):
        if quote_start < end and start < quote_end and technology_occurs_in_quote(name, source[start:end]):
            raise ValueError(
                f"{name} occurs in an explicit example or alternative list. "
                "Put this claim in skill_groups with its required/preferred condition, "
                "rather than an individual skill."
            )


def find_technology_candidates(prepared_job: PreparedJob) -> list[dict]:
    source_lines_by_name = {}
    for line in prepared_job.source_lines:
        if line.section in {"title", "location"}:
            continue
        for name in sorted(technology_names_in_text(line.text)):
            source_lines_by_name.setdefault(name, []).append(line.number)
    return [
        {"name": name, "source_lines": source_lines_by_name[name]}
        for name in sorted(source_lines_by_name)
    ]
