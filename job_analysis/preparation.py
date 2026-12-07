"""Prepare readable source lines without dropping job description sections."""

import re
from dataclasses import dataclass

from services.description_text import clean_description

from .schemas import JobInput, normalize


PREPARATION_VERSION = "numbered-source-lines-v3-sections"

SECTION_HEADINGS = {
    "requirements": "requirements",
    "qualifications": "requirements",
    "your profile": "requirements",
    "what you bring": "requirements",
    "what you bring to the table": "requirements",
    "anforderungen": "requirements",
    "qualifikationen": "requirements",
    "die anforderungen": "requirements",
    "die qualifikationen": "requirements",
    "das zeichnet dich aus": "requirements",
    "dein profil": "requirements",
    "ihr profil": "requirements",
    "das bringst du mit": "requirements",
    "was du mitbringst": "requirements",
    "responsibilities": "tasks",
    "your tasks": "tasks",
    "your mission": "tasks",
    "aufgaben": "tasks",
    "deine aufgaben": "tasks",
    "die aufgaben": "tasks",
    "dein arbeitsalltag": "tasks",
    "ihre aufgaben": "tasks",
    "benefits": "benefits",
    "what we offer": "benefits",
    "we offer": "benefits",
    "wir bieten": "benefits",
    "das bieten wir dir": "benefits",
    "was wir bieten": "benefits",
    "about us": "company",
    "who we are": "company",
    "über uns": "company",
    "wer wir sind": "company",
    "work arrangement": "work_policy",
    "working model": "work_policy",
    "arbeitsmodell": "work_policy",
}



@dataclass
class SourceLine:
    number: int
    section: str
    text: str


@dataclass
class PreparedJob:
    job: JobInput
    source_lines: list[SourceLine]

    def source_text(self, line_number: int) -> str:
        if not 1 <= line_number <= len(self.source_lines):
            raise ValueError(
                f"Source line {line_number} does not exist. Choose a listed source line number."
            )
        return self.source_lines[line_number - 1].text

    def source_quote(self, line_number: int, quote: str) -> str:
        source = self.source_text(line_number)
        start = source.find(quote)
        if not quote.strip() or start == -1:
            raise ValueError(
                f"Evidence quote must be an exact excerpt from source line {line_number}. "
                "Copy a complete supporting clause without changes or ellipses."
            )
        return source[start:start + len(quote)]

    def model_input(self) -> list[dict]:
        return [
            {"number": line.number, "section": line.section, "text": line.text}
            for line in self.source_lines
        ]




def split_sentences(paragraph: str) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", paragraph)
    joined_sentences = []
    for sentence in sentences:
        if joined_sentences and joined_sentences[-1].lower().endswith(("e.g.", "i.e.", "z.b.")):
            joined_sentences[-1] += " " + sentence
        else:
            joined_sentences.append(sentence)
    return joined_sentences


def prepare_job(job: JobInput) -> PreparedJob:
    cleaned_job = JobInput(
        title=clean_description(job.title),
        location=clean_description(job.location),
        description=clean_description(job.description),
    )
    source_lines = [SourceLine(number=1, section="title", text=cleaned_job.title)]
    if cleaned_job.location:
        source_lines.append(SourceLine(number=2, section="location", text=cleaned_job.location))

    section_name = "description"
    for paragraph in cleaned_job.description.splitlines():
        heading, separator, body = paragraph.partition(":")
        heading_key = normalize(heading)
        if heading_key in SECTION_HEADINGS:
            section_name = SECTION_HEADINGS[heading_key]
            heading_text = heading + separator
            source_lines.append(SourceLine(len(source_lines) + 1, section_name, heading_text))
            paragraph = body.strip()
        for sentence in split_sentences(paragraph):
            if sentence:
                source_lines.append(SourceLine(len(source_lines) + 1, section_name, sentence))
    return PreparedJob(job=cleaned_job, source_lines=source_lines)
