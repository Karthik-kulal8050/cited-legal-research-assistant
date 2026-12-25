
from datetime import date
from pathlib import Path

from sqlalchemy import select

from backend.app.database.connection import SessionLocal
from backend.app.models import Document
from backend.app.services.ingestion import (
    calculate_file_hash,
    ingest_document,
)


PROJECT_ROOT = Path(__file__).resolve().parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"


DOCUMENTS = [
    {
        "file_path": RAW_DIR / "it_act_2000.pdf",
        "title": "Information Technology Act, 2000 (Original Gazette Text)",
        "document_type": "Act",
        "source_url": (
            "https://www.indiacode.nic.in/indiacode/handle/"
            "123456789/1999?locale=en"
        ),
        "is_official_source": True,
        "publication_date": date(2000, 6, 9),
        "effective_from": date(2000, 10, 17),
        "legal_status_note": (
            "Original Gazette text. Not a consolidated version "
            "incorporating subsequent amendments. Verify amendments "
            "and later notifications separately."
        ),
    },
    {
        "file_path": RAW_DIR / "dpdp_act_2023.pdf",
        "title": "Digital Personal Data Protection Act, 2023",
        "document_type": "Act",
        "source_url": (
            "https://www.indiacode.nic.in/indiacode/handle/"
            "123456789/22037?view_type=browse"
        ),
        "is_official_source": True,
        "publication_date": date(2023, 8, 11),
        "effective_from": None,
        "legal_status_note": (
            "Commencement is phased under G.S.R. 843(E), "
            "dated 13 November 2025. Check the notification "
            "for the commencement date of each provision."
        ),
    },
    {
        "file_path": RAW_DIR / "it_intermediary_rules_2021.pdf",
        "title": (
            "Information Technology (Intermediary Guidelines and "
            "Digital Media Ethics Code) Rules, 2021"
        ),
        "document_type": "Rules",
        "source_url": (
            "https://www.meity.gov.in/static/uploads/2024/02/"
            "Information-Technology-Intermediary-Guidelines-and-"
            "Digital-Media-Ethics-Code-Rules-2021-updated-06.04.2023-.pdf"
        ),
        "is_official_source": True,
        "publication_date": date(2021, 2, 25),
        "effective_from": date(2021, 2, 25),
        "legal_status_note": (
            "Consolidated text updated as on 6 April 2023. "
            "Includes amendments shown in the source. Verify "
            "subsequent amendments and current applicability separately."
        ),
    },
    {
        "file_path": RAW_DIR / "it_spdi_rules_2011.pdf",
        "title": (
            "Information Technology (Reasonable Security Practices "
            "and Procedures and Sensitive Personal Data or Information) "
            "Rules, 2011"
        ),
        "document_type": "Rules",
        "source_url": (
            "https://www.dataguidance.com/sites/default/files/in098en.pdf"
        ),
        "is_official_source": False,
        "publication_date": date(2011, 4, 11),
        "effective_from": date(2011, 4, 11),
        "legal_status_note": (
            "Original Gazette notification G.S.R. 313(E), dated "
            "11 April 2011. The source file is hosted by a third party. "
            "Current applicability and interaction with DPDP Act "
            "commencement must be independently verified."
        ),
    },
]


def main():
    db = SessionLocal()

    successful = []
    skipped = []
    failed = []

    try:
        for metadata in DOCUMENTS:
            path = metadata["file_path"]
            title = metadata["title"]

            print(f"\nProcessing: {title}")

            try:
                if not path.is_file():
                    raise FileNotFoundError(
                        f"Source PDF not found: {path}"
                    )

                file_hash = calculate_file_hash(str(path))

                existing = db.scalar(
                    select(Document).where(
                        Document.file_hash == file_hash
                    )
                )

                if existing:
                    print(
                        f"SKIPPED: Already ingested "
                        f"(Document ID: {existing.id})"
                    )
                    skipped.append(title)
                    continue

                document = ingest_document(
                    db=db,
                    file_path=str(path.resolve()),
                    title=title,
                    document_type=metadata["document_type"],
                    source_url=metadata["source_url"],
                    is_official_source=metadata["is_official_source"],
                    publication_date=metadata["publication_date"],
                    effective_from=metadata["effective_from"],
                    legal_status_note=metadata["legal_status_note"],
                )

                print(
                    f"SUCCESS: Document ID {document.id} "
                    f"created with title: {document.title}"
                )
                successful.append(title)

            except Exception as error:
                db.rollback()
                print(f"FAILED: {error}")
                failed.append((title, str(error)))

    finally:
        db.close()

    print("\n" + "=" * 55)
    print("CORPUS INGESTION SUMMARY")
    print("=" * 55)
    print(f"Successfully ingested: {len(successful)}")
    print(f"Skipped (already present): {len(skipped)}")
    print(f"Failed: {len(failed)}")

    if failed:
        print("\nFailed documents:")
        for title, error in failed:
            print(f"- {title}: {error}")


if __name__ == "__main__":
    main()
