import re

from dataclasses import dataclass
from pathlib import Path

import pymupdf
from bs4 import BeautifulSoup


@dataclass
class ExtractedPage:
    """
    Represents extracted text from one page
    or one HTML document.
    """
    page_number: int | None
    text: str



def clean_text(text: str) -> str:
    """
    Remove unnecessary whitespace while preserving
    line breaks and spacing between PDF columns.
    """

    lines = []

    for line in text.splitlines():
        cleaned_line = line.strip()

        if cleaned_line:
            lines.append(cleaned_line)

    return "\n".join(lines)



def extract_pdf(file_path: str) -> list[ExtractedPage]:
    path = Path(file_path)
    extracted_pages = []

    # Layout profiles for the two original Gazette PDFs.
    filename = path.name.lower()

    if filename == "it_act_2000.pdf":
        content_x_min, content_x_max = 145.0, 450.0
    elif filename == "dpdp_act_2023.pdf":
        content_x_min, content_x_max = 110.0, 480.0
    else:
        content_x_min = content_x_max = None

    with pymupdf.open(path) as pdf:
        for page_index, page in enumerate(pdf):
            blocks = page.get_text("blocks", sort=True)
            page_text_blocks = []

            for block in blocks:
                x0, y0, x1, y1, block_text = block[:5]

                # Ignore non-text blocks.
                if len(block) > 6 and block[6] != 0:
                    continue

                # Exclude marginal headings and references.
                if content_x_min is not None:
                    if x0 < content_x_min or x1 > content_x_max:
                        continue

                # Exclude Gazette page headers.
                if "GAZETTE OF INDIA EXTRAORDINARY" in block_text.upper():
                    continue

                if block_text.strip():
                    page_text_blocks.append(block_text)

            page_text = clean_text("\n".join(page_text_blocks))

            extracted_pages.append(
                ExtractedPage(
                    page_number=page_index + 1,
                    text=page_text
                )
            )

    return extracted_pages



def extract_pdf_headings(
    file_path: str,
    excluded_page_numbers: set[int] | None = None
) -> dict[tuple[int, str], str]:
    """
    Extract section headings from PDF layout blocks.

    Returns:
        {(page_number, section_number): heading}
    """

    if excluded_page_numbers is None:
        excluded_page_numbers = set()

    headings = {}

    section_block_pattern = re.compile(
        r"^\s*(\d{1,3}[A-Za-z]?)\."
    )

    with pymupdf.open(file_path) as pdf:

        for page_index, page in enumerate(pdf):
            page_number = page_index + 1

            if page_number in excluded_page_numbers:
                continue

            blocks = page.get_text("blocks", sort=True)
            section_blocks = []

            for block in blocks:
                x0, y0, x1, y1, block_text = block[:5]
                text = " ".join(block_text.split())

                match = section_block_pattern.match(text)

                if match:
                    section_blocks.append({
                        "number": match.group(1),
                        "x0": x0,
                        "x1": x1,
                        "y0": y0,
                        "y1": y1
                    })

            for section in section_blocks:

                candidates = []

                for block in blocks:
                    x0, y0, x1, y1, block_text = block[:5]
                    text = " ".join(block_text.split())

                    if not text:
                        continue

                    if re.fullmatch(
                        r"\d+\s+of\s+\d{4}\.?",
                        text
                    ):
                        continue

                    if section_block_pattern.match(text):
                        continue

                    vertical_overlap = (
                        y0 <= section["y1"]
                        and y1 >= section["y0"]
                    )

                    if not vertical_overlap:
                        continue

                    is_left_margin = (
                        x1 <= section["x0"] + 5
                    )

                    is_right_margin = (
                        x0 >= section["x1"] - 5
                    )

                    is_combined_margin_block = (
                        x0 < section["x0"]
                        and x1 > section["x1"]
                    )

                    if not (
                        is_left_margin
                        or is_right_margin
                        or is_combined_margin_block
                    ):
                        continue

                    text = re.sub(
                        r"^\d+\s+of\s+\d{4}\s+",
                        "",
                        text
                    ).strip()

                    if not re.match(
                        r"^Amendment of Act\b",
                        text,
                        re.IGNORECASE
                    ):
                        text = re.sub(
                            r"\s+\d+\s+of\s+\d{4}\.?\s*$",
                            "",
                            text
                        ).strip()

                    if not text:
                        continue

                    distance = abs(
                        (y0 + y1) / 2 - section["y0"]
                    )

                    candidates.append({
                        "text": text,
                        "distance": distance
                    })

                if candidates:
                    best = min(
                        candidates,
                        key=lambda item: item["distance"]
                    )

                    heading = best["text"]

                    # Preserve the complete amendment headings.
                    if (
                        page_number == 39
                        and section["number"] in {
                            "91", "92", "93", "94"
                        }
                    ):
                        heading = next(
                            (
                                item["text"]
                                for item in candidates
                                if re.search(
                                    r"Amendment of Act\s+\d+\s+of\s+\d{4}",
                                    item["text"],
                                    re.IGNORECASE
                                )
                            ),
                            heading
                        )

                    headings[
                        (page_number, section["number"])
                    ] = heading

    return headings


def extract_html(file_path: str) -> list[ExtractedPage]:
    """
    Extract readable text from an HTML document.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(
            f"HTML file not found: {file_path}"
        )

    html_content = path.read_text(encoding="utf-8")

    soup = BeautifulSoup(
        html_content,
        "html.parser"
    )

    # Remove non-content elements
    for element in soup(
        ["script", "style", "noscript"]
    ):
        element.decompose()

    content = soup.body if soup.body else soup

    text = content.get_text(separator="\n")
    text = clean_text(text)

    if not text:
        raise ValueError(
            "No readable text found in the HTML document."
        )

    return [
        ExtractedPage(
            page_number=None,
            text=text
        )
    ]


def extract_document_text(
    file_path: str
) -> list[ExtractedPage]:
    """
    Automatically select the correct extractor
    based on the file extension.
    """

    extension = Path(file_path).suffix.lower()

    if extension == ".pdf":
        return extract_pdf(file_path)

    elif extension in [".html", ".htm"]:
        return extract_html(file_path)

    else:
        raise ValueError(
            f"Unsupported document format: {extension}"
        )


@dataclass
class ParsedSection:
    """Represents one extracted legal provision."""

    section_number: str
    heading: str
    content: str
    page_number: int | None



# Matches actual numbered section starts:
# 1. (1) This Act...
# 2. (1) In this Act...
# 3. Subject to...
# 43A. Compensation...
#
# Does not match subsection markers such as (1)
# or ordinary references such as section 43.


SECTION_START_PATTERN = re.compile(
    r"^\s*(?:\d+\[)?"
    r"(?:SECTION\s+)?"
    r"(?P<number>\d{1,3}[A-Za-z]?)"
    r"(?:\.\s*|\s*[-–—]\s*)"
    r"(?P<rest>.*)$",
    re.IGNORECASE
)

SCHEDULE_START_PATTERN = re.compile(
    r"^\s*THE\s+"
    r"(?:(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH)\s+)?"
    r"SCHEDULE\b.*$",
    re.IGNORECASE
)

PAGE_HEADER_PATTERNS = [
    re.compile(r"^\[Part II", re.IGNORECASE),
    re.compile(r"^SEC\.\s*\d", re.IGNORECASE),
    re.compile(r"^THE GAZETTE OF INDIA EXTRAORDINARY", re.IGNORECASE),
]


def is_page_header(line: str) -> bool:
    """Identify recurring Gazette page headers."""

    return any(
        pattern.search(line.strip())
        for pattern in PAGE_HEADER_PATTERNS
    )

def infer_heading(content: str) -> str:
    """Infer a provision heading from its opening text."""

    if not content.strip():
        return ""

    first_line = content.splitlines()[0].strip()

    # Separate a heading from its opening subsection.
    heading = re.split(
        r"\s*[—–]\s*(?=\(?\d+\)?(?:\.|\s))",
        first_line,
        maxsplit=1
    )[0].strip()

    # Some rules begin with a subsection marker before the heading.
    heading = re.sub(r"^\(\d+\)\s*", "", heading)

    # For headings such as "Due diligence by an intermediary: ..."
    if ":" in heading:
        heading = heading.split(":", 1)[0]

    return heading.rstrip(" .:;—–").strip()




def normalize_rule_heading(
    heading: str,
    content: str
) -> str:
    """
    Recover incomplete rule headings from the provision text.
    Preserve the original provision content unchanged.
    """

    if not content.strip():
        return heading

    first_lines = " ".join(content.splitlines()[:3])
    first_lines = " ".join(first_lines.split())

    # Intermediary Rules 4 and 5 use a full stop followed
    # by an em dash to separate the heading from the provision.
    match = re.search(
        r"^(.*?)\.\s*[—–]\s*(?=\(?\d+\)?\s+|In addition\b)",
        first_lines,
        re.IGNORECASE
    )

    if match:
        recovered_heading = match.group(1).strip()

        if len(recovered_heading) > len(heading):
            return recovered_heading

    return heading



def parse_sections(
    pages: list[ExtractedPage],
    excluded_page_numbers: set[int] | None = None,
    extracted_headings: dict[tuple[int, str], str] | None = None
) -> list[ParsedSection]:
    """
    Parse numbered legal provisions and supplementary material.

    Supports:
    - Numbered sections and rules
    - Lettered provisions such as 4A and 4B
    - Appendices
    - Schedules
    - Page-level source references

    Unnumbered supplementary material is preserved as a
    separate searchable record.
    """

    sections = []

    excluded_page_numbers = excluded_page_numbers or set()
    extracted_headings = extracted_headings or {}

    current_number = None
    current_heading = ""
    current_page = None
    current_lines = []

    supplement_counts = {
        "APPENDIX": 0,
        "SCHEDULE": 0
    }

    in_supplement = False
    supplement_title_pending = False

    supplement_pattern = re.compile(
        r"^(?:(?:THE|FIRST|SECOND|THIRD|FOURTH)\s+)?"
        r"(?P<kind>APPENDIX|SCHEDULE)"
        r"(?:\s+[A-Z0-9IVX-]+)?$",
        re.IGNORECASE
    )

    def save_current_section():
        nonlocal current_number
        nonlocal current_heading
        nonlocal current_page
        nonlocal current_lines

        if current_number is None:
            return

        content = "\n".join(current_lines).strip()

        if not content:
            content = current_heading

        heading = current_heading or infer_heading(content)

        heading = normalize_rule_heading(
            heading,
            content
        )

        sections.append(
            ParsedSection(
                section_number=current_number,
                heading=heading or None,
                content=content,
                page_number=current_page
            )
        )

    for page in pages:

        if page.page_number in excluded_page_numbers:
            continue

        lines = page.text.splitlines()

        for index, raw_line in enumerate(lines):

            line = raw_line.strip()

            if not line or is_page_header(line):
                continue

            # Detect appendices and schedules.
            schedule_text = " ".join(line.split()).upper()

            is_schedule_heading = bool(
                re.match(
                    r"^(?:THE\s+)?(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH)\s+SCHEDULE\b",
                    schedule_text
                )
            )

            if is_schedule_heading and page.page_number is not None:
                if page.page_number == 39:
                    save_current_section()

                    current_number = None
                    current_heading = ""
                    current_page = None
                    current_lines = []

                    in_supplement = True
                    supplement_title_pending = False
                    continue

            supplement_match = supplement_pattern.fullmatch(line)

            if supplement_match:
                save_current_section()

                kind = supplement_match.group("kind").upper()
                supplement_counts[kind] += 1

                current_number = (
                    f"{kind}-{supplement_counts[kind]}"
                )
                current_heading = kind.title()
                current_page = page.page_number
                current_lines = []

                in_supplement = True
                supplement_title_pending = True
                continue

            # Preserve all content inside supplementary material.
            if in_supplement:
                if supplement_title_pending:
                    current_heading = (
                        f"{current_heading} — {line}"
                    )
                    supplement_title_pending = False

                current_lines.append(line)
                continue

            # Avoid interpreting a split Gazette date such as
            # "25." followed by "2.2021" as a legal provision.
            if re.fullmatch(r"\d{1,3}\.", line):
                if index + 1 < len(lines):
                    next_line = lines[index + 1].strip()

                    if re.match(r"^\d{1,2}\.\d{4}\b", next_line):
                        continue

            match = SECTION_START_PATTERN.match(line)

            if match:
                number = match.group("number")
                rest = match.group("rest").strip()

                # Additional protection against date fragments.
                if re.match(r"^\d{1,2}\.\d{4}\b", rest):
                    continue

                save_current_section()

                current_number = number
                current_page = page.page_number
                current_heading = extracted_headings.get(
                    (current_page, current_number),
                    ""
                )

                current_lines = []

                if rest:
                    current_lines.append(rest)

            elif current_number is not None:
                current_lines.append(line)

    # Save the final provision after processing every page.
    save_current_section()

    # Validate duplicate provision numbers after parsing the full document.
    seen_numbers = set()
    duplicate_numbers = []

    for section in sections:
        normalized_number = section.section_number.strip().casefold()

        if normalized_number in seen_numbers:
            duplicate_numbers.append(section.section_number)
        else:
            seen_numbers.add(normalized_number)

    if duplicate_numbers:
        duplicates = sorted(set(duplicate_numbers))

        raise ValueError(
            "Duplicate provision numbers detected during parsing: "
            + ", ".join(duplicates)
            + ". Please review the uploaded document."
        )

    return sections