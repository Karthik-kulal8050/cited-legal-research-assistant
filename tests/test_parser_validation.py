
from pathlib import Path
import pytest

from backend.app.services.parser import (
    extract_document_text,
    parse_sections,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"


def parse_document(filename, excluded_pages=None):
    path = RAW_DIR / filename

    if not path.exists():
        pytest.skip(f"Local source PDF not available: {filename}")

    pages = extract_document_text(str(path))

    return parse_sections(
        pages,
        excluded_page_numbers=excluded_pages,
    )


def test_it_act_has_94_provisions():
    sections = parse_document("it_act_2000.pdf")
    assert len(sections) == 94
    assert sections[-1].section_number == "94"


def test_dpdp_act_has_44_provisions():
    sections = parse_document(
        "dpdp_act_2023.pdf",
        excluded_pages={21},
    )
    assert len(sections) == 44
    assert sections[-1].section_number == "44"


def test_intermediary_rules_have_25_provisions():
    sections = parse_document("it_intermediary_rules_2021.pdf")
    assert len(sections) == 25


def test_spdi_rules_have_8_provisions():
    sections = parse_document("it_spdi_rules_2011.pdf")
    assert len(sections) == 8
