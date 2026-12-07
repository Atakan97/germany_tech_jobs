"""Helpers for the CV profile tests: sample CV files, a fake model and a test table."""

import io
import json
import unittest

import boto3
from docx import Document
from moto import mock_aws

from create_profiles_table import create_profiles_table
from storage import ProfileRepository

SAMPLE_CV_LINES = [
    "Ada Lovelace",
    "Junior Software Engineer",
    "ada@example.com | +49 170 1234567 | https://github.com/ada",
    "Experience",
    "Software Engineer Intern, Example GmbH, 06/2024 - 12/2024",
    "Built REST APIs with Python and FastAPI.",
    "Deployed services with Docker.",
    "Languages",
    "English: fluent",
    "German: B1",
]
SAMPLE_CV_TEXT = "\n".join(SAMPLE_CV_LINES)


def valid_model_answer():
    return {
        "skills": [
            {"name": "Python", "evidence_quote": "Built REST APIs with Python and FastAPI."},
            {"name": "FastAPI", "evidence_quote": "Built REST APIs with Python and FastAPI."},
            {"name": "Docker", "evidence_quote": "Deployed services with Docker."},
        ],
        "languages": [
            {"language": "English", "level": "fluent", "evidence_quote": "English: fluent"},
            {"language": "German", "level": "B1", "evidence_quote": "German: B1"},
        ],
        "years_of_experience": 0,
    }


def make_pdf(lines: list[str]) -> bytes:
    """Build a small valid PDF file with one line of text per list item."""
    def escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    drawing_commands = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
    drawing_commands += [f"({escape(line)}) Tj T*" for line in lines]
    drawing_commands.append("ET")
    stream = "\n".join(drawing_commands).encode("latin-1")
    pdf_objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(pdf_objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_position = len(output)
    output += f"xref\n0 {len(pdf_objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (f"trailer\n<< /Size {len(pdf_objects) + 1} /Root 1 0 R >>\n"
               f"startxref\n{xref_position}\n%%EOF\n").encode()
    return bytes(output)


def make_docx(paragraphs: list[str], table_cells: list[str] | None = None) -> bytes:
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table_cells:
        table = document.add_table(rows=1, cols=len(table_cells))
        for cell, text in zip(table.rows[0].cells, table_cells):
            cell.text = text
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class FakeProfileModel:
    """Returns prepared answers and remembers what it received."""

    def __init__(self, *answers):
        self.answers = iter(answers)
        self.received_texts = []
        self.received_feedback = []

    def generate(self, cv_text, feedback, request_budget=None):
        self.received_texts.append(cv_text)
        self.received_feedback.append(list(feedback))
        answer = next(self.answers)
        if isinstance(answer, Exception):
            raise answer
        return (answer if isinstance(answer, str) else json.dumps(answer)), {}


class ProfileTableTestCase(unittest.TestCase):
    TABLE_NAME = "test_profiles"

    def setUp(self):
        aws = mock_aws()
        aws.start()
        self.addCleanup(aws.stop)
        self.dynamodb_client = boto3.client(
            "dynamodb", region_name="eu-central-1",
            aws_access_key_id="testing", aws_secret_access_key="testing",
        )
        create_profiles_table(self.dynamodb_client, self.TABLE_NAME)
        self.repository = ProfileRepository(
            table_name=self.TABLE_NAME, region_name="eu-central-1",
            aws_access_key_id="testing", aws_secret_access_key="testing",
        )

