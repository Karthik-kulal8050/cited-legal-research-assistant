
import hashlib
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import Document, Section, Chunk
from backend.app.services.parser import (
    extract_document_text,
    parse_sections,
)


def calculate_file_hash(file_path: str) -> str:
    """Calculate the SHA-256 hash of a document."""
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:
        for block in iter(lambda: file.read(8192), b""):
            sha256.update(block)

    return sha256.hexdigest()


def create_chunks(
    content: str,
    max_chars: int = 1200
) -> list[str]:
    """Split provision content while preserving paragraph boundaries."""

    paragraphs = [
        paragraph.strip()
        for paragraph in content.splitlines()
        if paragraph.strip()
    ]

    chunks = []
    current_chunk = ""

    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = ""

            for start in range(0, len(paragraph), max_chars):
                chunks.append(paragraph[start:start + max_chars])

            continue

        candidate = (
            f"{current_chunk}\n{paragraph}"
            if current_chunk else paragraph
        )

        if len(candidate) <= max_chars:
            current_chunk = candidate
        else:
            if current_chunk:
                chunks.append(current_chunk)
            current_chunk = paragraph

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


def ingest_document(
    db: Session,
    file_path: str,
    title: str,
    document_type: str,
    source_url: str,
    is_official_source: bool = False,
    publication_date: date | None = None,
    effective_from: date | None = None,
    effective_to: date | None = None,
    legal_status_note: str | None = None,
) -> Document:
    """
    Extract, parse, validate and store a legal document.

    All database inserts are committed together. Any failure
    rolls back the entire ingestion transaction.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Document not found: {file_path}")

    if path.suffix.lower() not in {".pdf", ".html", ".htm"}:
        raise ValueError("Only PDF and HTML documents are supported.")

    file_hash = calculate_file_hash(str(path))

    existing = db.scalar(
        select(Document).where(Document.file_hash == file_hash)
    )

    if existing:
        raise ValueError(
            f"This document has already been ingested: {existing.title}"
        )

    try:
        # 1. Extract document text.
        pages = extract_document_text(str(path))

        if not pages or not any(page.text.strip() for page in pages):
            raise ValueError("No readable text was extracted.")

        # 2. Use layout-based heading extraction where available.
        # The parser can infer headings when layout extraction
        # does not provide them.
        extracted_headings = {}

        # 3. Parse legal provisions.
        parsed_sections = parse_sections(
            pages,
            extracted_headings=extracted_headings,
        )

        if not parsed_sections:
            raise ValueError(
                "No legal provisions were identified. "
                "The document requires extraction review."
            )

        # 4. Basic quality checks before database insertion.
        valid_sections = [
            item for item in parsed_sections
            if item.section_number.strip() and item.content.strip()
        ]

        if not valid_sections:
            raise ValueError("No valid provisions were extracted.")

        empty_headings = [
            item.section_number
            for item in valid_sections
            if not item.heading
        ]

        if empty_headings:
            print(
                f"WARNING: {len(empty_headings)} provisions "
                "have no extracted heading. Original content is preserved."
            )

        if len(valid_sections) < 2:
            raise ValueError(
                "Too few provisions were extracted."
            )

        # 5. Create document record.
        document = Document(
            title=title,
            document_type=document_type,
            source_url=source_url,
            is_official_source=is_official_source,
            publication_date=publication_date,
            effective_from=effective_from,
            effective_to=effective_to,
            legal_status_note=legal_status_note,
            file_path=str(path.resolve()),
            file_hash=file_hash,
        )

        db.add(document)
        db.flush()

        # 6. Store provisions and their searchable chunks.
        for parsed in valid_sections:
            section = Section(
                document_id=document.id,
                section_number=parsed.section_number,
                heading=parsed.heading or None,
                content=parsed.content,
                page_number=parsed.page_number,
            )

            db.add(section)
            db.flush()

            for index, chunk_text in enumerate(
                create_chunks(parsed.content)
            ):
                db.add(
                    Chunk(
                        section_id=section.id,
                        chunk_index=index,
                        content=chunk_text,
                        page_number=parsed.page_number,
                        token_count=None,
                    )
                )

        # 7. Commit everything atomically.
        db.commit()
        db.refresh(document)

        return document

    except Exception:
        db.rollback()
        raise
