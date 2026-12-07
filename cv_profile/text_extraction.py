"""Read the text of an uploaded CV after checking the file."""

import io
import zipfile
from pathlib import Path

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_CV_FILE_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 15
# A DOCX file is a zip archive. This limit stops a small file that unpacks to a huge size.
MAX_DOCX_UNPACKED_BYTES = 50 * 1024 * 1024
# The local token budget of the model request limits the text. About 10,000 characters fit.
MAX_CV_TEXT_CHARACTERS = 10_000

PDF_SIGNATURE = b"%PDF-"
ZIP_SIGNATURE = b"PK\x03\x04"


class CvFileError(ValueError):
    """The uploaded file cannot be used. The message can be shown to the user."""


class CvFileTooLargeError(CvFileError):
    pass


def extract_cv_text(file_content: bytes, filename: str) -> str:
    if len(file_content) > MAX_CV_FILE_BYTES:
        raise CvFileTooLargeError(f"The file is larger than {MAX_CV_FILE_BYTES // (1024 * 1024)} MB.")
    if not file_content:
        raise CvFileError("The file is empty.")

    # The extension and the first bytes must agree, so a renamed file is not opened.
    file_extension = Path(filename).suffix.lower()
    if file_extension == ".pdf" and file_content.startswith(PDF_SIGNATURE):
        raw_text = read_pdf_text(file_content)
    elif file_extension == ".docx" and file_content.startswith(ZIP_SIGNATURE):
        raw_text = read_docx_text(file_content)
    else:
        raise CvFileError("Upload a PDF or DOCX file.")

    cv_text = clean_extracted_text(raw_text)
    if not cv_text:
        raise CvFileError(
            "No text was found in the file. Scanned CVs that only contain images are not supported."
        )
    if len(cv_text) > MAX_CV_TEXT_CHARACTERS:
        raise CvFileError(
            f"The CV text has more than {MAX_CV_TEXT_CHARACTERS} characters. Use a shorter CV."
        )
    return cv_text


def read_pdf_text(file_content: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(file_content))
        if reader.is_encrypted:
            raise CvFileError("Password protected PDF files are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise CvFileError(f"The PDF has more than {MAX_PDF_PAGES} pages. Use a shorter CV.")
        return "\n".join(page.extract_text() for page in reader.pages)
    except PdfReadError as error:
        raise CvFileError("The PDF file could not be read.") from error


def read_docx_text(file_content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(file_content)) as archive:
            unpacked_bytes = sum(entry.file_size for entry in archive.infolist())
        if unpacked_bytes > MAX_DOCX_UNPACKED_BYTES:
            raise CvFileError("The DOCX file is too large after unpacking.")
        document = Document(io.BytesIO(file_content))
    except (zipfile.BadZipFile, PackageNotFoundError, KeyError) as error:
        raise CvFileError("The DOCX file could not be read.") from error

    paragraphs = [paragraph.text for paragraph in document.paragraphs]
    # Many CVs use tables for their layout, so the table cells are read as well.
    for table in document.tables:
        for row in table.rows:
            paragraphs.extend(cell.text for cell in row.cells)
    return "\n".join(paragraphs)


def clean_extracted_text(raw_text: str) -> str:
    lines = (" ".join(line.split()) for line in raw_text.splitlines())
    return "\n".join(line for line in lines if line)

