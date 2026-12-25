
import json
from pathlib import Path

from backend.app.database.connection import SessionLocal
from backend.app.models import Document, Section

db = SessionLocal()

try:
    results = (
        db.query(Section, Document)
        .join(Document, Section.document_id == Document.id)
        .filter(Document.is_official_source.is_(True))
        .order_by(Document.id, Section.id)
        .all()
    )

    provisions = []

    for section, document in results:
        provisions.append({
            "document_id": document.id,
            "document_title": document.title,
            "section_id": section.id,
            "section_number": section.section_number,
            "section_heading": section.heading,
            "page_number": section.page_number,
            "content": section.content
        })

    output_dir = Path("evaluation")
    output_dir.mkdir(exist_ok=True)

    output_file = output_dir / "official_provisions.json"

    with output_file.open("w", encoding="utf-8") as file:
        json.dump(provisions, file, ensure_ascii=False, indent=2)

    print("=" * 50)
    print("OFFICIAL PROVISION EXPORT")
    print("=" * 50)
    print("Documents included:", len(set(p["document_id"] for p in provisions)))
    print("Total provisions exported:", len(provisions))
    print("Output file:", output_file.resolve())

    for doc_id in sorted(set(p["document_id"] for p in provisions)):
        doc_provisions = [
            p for p in provisions if p["document_id"] == doc_id
        ]
        print(
            f'{doc_provisions[0]["document_title"]}: '
            f'{len(doc_provisions)} provisions'
        )

finally:
    db.close()
