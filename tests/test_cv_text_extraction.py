import io
import unittest
import zipfile

from cv_profile.text_extraction import (
    MAX_CV_FILE_BYTES, MAX_CV_TEXT_CHARACTERS, CvFileError, CvFileTooLargeError, extract_cv_text,
)
from tests.cv_helpers import SAMPLE_CV_LINES, make_docx, make_pdf


class TestExtractCvText(unittest.TestCase):
    def test_reads_the_text_lines_of_a_pdf(self):
        text = extract_cv_text(make_pdf(SAMPLE_CV_LINES), "cv.pdf")
        for line in ("Built REST APIs with Python and FastAPI.", "German: B1"):
            self.assertIn(line, text)

    def test_reads_paragraphs_and_table_cells_of_a_docx_file(self):
        content = make_docx(["Built APIs with Python."], table_cells=["Skills: Docker", "Git"])
        text = extract_cv_text(content, "cv.DOCX")
        self.assertIn("Built APIs with Python.", text)
        self.assertIn("Skills: Docker", text)

    def test_extra_spaces_and_empty_lines_are_removed(self):
        text = extract_cv_text(make_docx(["  Python    and   Docker ", "", "   ", "Git"]), "cv.docx")
        self.assertEqual(text, "Python and Docker\nGit")

    def test_other_file_types_are_rejected(self):
        with self.assertRaisesRegex(CvFileError, "PDF or DOCX"):
            extract_cv_text(b"plain text", "cv.txt")

    def test_a_renamed_file_is_rejected(self):
        with self.assertRaisesRegex(CvFileError, "PDF or DOCX"):
            extract_cv_text(make_docx(["Python"]), "cv.pdf")
        with self.assertRaisesRegex(CvFileError, "PDF or DOCX"):
            extract_cv_text(make_pdf(["Python"]), "cv.docx")

    def test_an_empty_file_is_rejected(self):
        with self.assertRaisesRegex(CvFileError, "empty"):
            extract_cv_text(b"", "cv.pdf")

    def test_a_file_over_the_size_limit_is_rejected(self):
        with self.assertRaises(CvFileTooLargeError):
            extract_cv_text(b"%PDF-" + b"0" * MAX_CV_FILE_BYTES, "cv.pdf")

    def test_a_pdf_without_text_is_rejected(self):
        with self.assertRaisesRegex(CvFileError, "No text"):
            extract_cv_text(make_pdf([]), "cv.pdf")

    def test_a_damaged_pdf_is_rejected(self):
        with self.assertRaisesRegex(CvFileError, "could not be read"):
            extract_cv_text(b"%PDF-1.4 this is not a real pdf", "cv.pdf")

    def test_a_zip_file_that_is_not_a_docx_file_is_rejected(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("notes.txt", "Python")
        with self.assertRaisesRegex(CvFileError, "could not be read"):
            extract_cv_text(buffer.getvalue(), "cv.docx")

    def test_a_docx_file_that_unpacks_to_a_huge_size_is_rejected(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", b"0" * (51 * 1024 * 1024))
        self.assertLess(len(buffer.getvalue()), MAX_CV_FILE_BYTES)
        with self.assertRaisesRegex(CvFileError, "too large after unpacking"):
            extract_cv_text(buffer.getvalue(), "cv.docx")

    def test_a_text_over_the_character_limit_is_rejected(self):
        content = make_docx(["Python " * (MAX_CV_TEXT_CHARACTERS // 7 + 10)])
        with self.assertRaisesRegex(CvFileError, "shorter CV"):
            extract_cv_text(content, "cv.docx")


if __name__ == "__main__":
    unittest.main()

