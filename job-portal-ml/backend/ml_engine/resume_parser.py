import hashlib
import io
import re
import socket
import struct
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path

import pymupdf as fitz
from django.conf import settings
from docx import Document


class ResumeError(ValueError):
    pass


def validate_upload(upload):
    if upload.size > settings.MAX_RESUME_BYTES:
        raise ResumeError("Choose a document smaller than the upload limit.")
    suffix = Path(upload.name).suffix.lower()
    data = upload.read()
    upload.seek(0)
    if suffix == ".pdf" and data.startswith(b"%PDF-"):
        return hashlib.sha256(data).hexdigest()
    if suffix == ".docx" and data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()
                files = {entry.filename for entry in entries}
                if (len(entries) <= 500 and sum(entry.file_size for entry in entries) <= 24_000_000
                        and {"[Content_Types].xml", "word/document.xml"} <= files
                        and not any("vbaproject" in name.lower() or "/embeddings/" in name for name in files)):
                    return hashlib.sha256(data).hexdigest()
        except (zipfile.BadZipFile, OSError):
            pass
    raise ResumeError("Choose a valid PDF or DOCX document.")


def scan(data):
    if settings.CLAMD_HOST:
        try:
            with socket.create_connection((settings.CLAMD_HOST, 3310), timeout=35) as scanner:
                scanner.sendall(b"zINSTREAM\x00")
                for offset in range(0, len(data), 65536):
                    chunk = data[offset:offset + 65536]
                    scanner.sendall(struct.pack("!I", len(chunk)) + chunk)
                scanner.sendall(struct.pack("!I", 0))
                with scanner.makefile("rb") as reply:
                    result = reply.read(1024)
                if result.strip(b"\x00\r\n") != b"stream: OK":
                    raise ResumeError("The document could not pass the security scan.")
        except OSError as exc:
            raise ResumeError("Document scanning is temporarily unavailable.") from exc
        return
    if not settings.MALWARE_SCANNER:
        if settings.REQUIRE_MALWARE_SCANNER:
            raise ResumeError("Document scanning is temporarily unavailable.")
        return
    with tempfile.NamedTemporaryFile() as document:
        document.write(data)
        document.flush()
        result = subprocess.run([settings.MALWARE_SCANNER, document.name], timeout=45, capture_output=True)
        if result.returncode:
            raise ResumeError("The document could not pass the security scan.")


def extract_text(data, filename):
    scan(data)
    if Path(filename).suffix.lower() == ".pdf":
        with fitz.open(stream=data, filetype="pdf") as document:
            if document.needs_pass or document.page_count > 40:
                raise ResumeError("Upload an unlocked PDF with 40 pages or fewer.")
            text = "\n".join(page.get_text(sort=True) for page in document)
    else:
        document = Document(io.BytesIO(data))
        text = "\n".join([p.text for p in document.paragraphs] +
                         [cell.text for table in document.tables for row in table.rows for cell in row.cells])
    normalized = unicodedata.normalize("NFKC", text).replace("\x00", "")
    lines = [" ".join(line.split()) for line in normalized.splitlines() if line.strip()]
    if not lines:
        raise ResumeError("This document has no readable text. Upload a text-based PDF or DOCX.")
    if sum(map(len, lines)) > 70_000:
        raise ResumeError("The extracted document exceeds the text limit.")
    return "\n".join(lines)


def extract_skills(text, taxonomy):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    matches = []
    for skill in taxonomy:
        for alias in [skill.name, *skill.aliases]:
            if re.search(r"(?<![\w+#])" + re.escape(alias.casefold()) + r"(?![\w+#])", normalized):
                matches.append({"id": skill.id, "name": skill.name})
                break
    return sorted(matches, key=lambda skill: skill["name"])


SECTION_NAMES = {
    "summary": "summary", "profile": "summary", "professional summary": "summary",
    "skills": "skills", "technical skills": "skills", "core competencies": "skills",
    "education": "education", "academic background": "education",
    "experience": "experience", "work experience": "experience", "professional experience": "experience",
    "employment history": "experience", "projects": "projects", "selected projects": "projects",
    "certifications": "certifications", "licenses and certifications": "certifications",
}


def parse_resume(text, taxonomy):
    sections = {}
    active = None
    for line in text.splitlines():
        heading = SECTION_NAMES.get(line.casefold().strip(": "))
        if heading:
            active = heading
        elif active:
            sections.setdefault(active, []).append(line)
    email = re.search(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", text)
    phone = re.search(r"(?<!\w)(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}(?!\w)", text)
    return {
        "skills": extract_skills(text, taxonomy),
        "contact": {"email": email.group() if email else None, "phone": phone.group() if phone else None},
        "sections": {name: "\n".join(dict.fromkeys(lines))[:4000] for name, lines in sections.items()},
    }
