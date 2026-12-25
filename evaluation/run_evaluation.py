import json
from pathlib import Path

from sqlalchemy import select, or_
from sqlalchemy.orm import joinedload

from backend.app.database.connection import SessionLocal
from backend.app.models import Document, Section
from backend.app.services.semantic_search import semantic_search

import re

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

DATASET_PATH = BASE_DIR / "evaluation_questions.json"
OUTPUT_PATH = BASE_DIR / "results.json"

TOP_K = 5


# --------------------------------------------------
# DOCUMENT SCOPE DETECTION
# Keep this consistent with main.py
# --------------------------------------------------

def detect_document_scope(question: str) -> str | None:
    q = question.lower()

    # Explicit IT Act / digital signature questions take priority.
    it_act_terms = [
        "it act",
        "information technology act",
        "section 43a",
        "section 43",
        "unauthorized access",
        "computer resource",
        "digital signature certificate",
        "private key",
        "subscriber",
    ]

    intermediary_terms = [
        "intermediary",
        "grievance officer",
        "social media intermediary",
        "significant social media",
        "intermediary guidelines",
    ]

    dpdp_terms = [
        "dpdp",
        "data fiduciary",
        "personal data of children",
        "processing personal data",
        "digital personal data",
    ]

    spdi_terms = [
        "spdi",
        "sensitive personal data",
        "sensitive personal information",
        "reasonable security practices",
        "body corporate",
    ]

    if any(term in q for term in it_act_terms):
        return "it_act"

    if any(term in q for term in intermediary_terms):
        return "intermediary"

    if any(term in q for term in dpdp_terms):
        return "dpdp"

    if any(term in q for term in spdi_terms):
        return "spdi"

    return None


DOCUMENT_TITLE_PATTERNS = {
    "spdi": ["%Sensitive Personal Data%", "%SPDI%"],
    "intermediary": ["%Intermediary%"],
    "dpdp": ["%Digital Personal Data Protection%"],
    "it_act": ["%Information Technology Act%"],
}


# --------------------------------------------------
# KEYWORD RETRIEVAL
# Mirrors the keyword logic in main.py
# --------------------------------------------------

def get_keyword_scores(question: str, db):
    stop_words = {
        "what", "does", "do", "the", "a", "an", "is",
        "are", "of", "in", "on", "to", "for", "and",
        "or", "under", "about", "say", "says", "how",
        "can", "could", "would", "should", "explain",
        "tell", "me", "please"
    }

    keywords = list(dict.fromkeys(
        word.lower().strip(".,?!:;()[]{}\"'")
        for word in question.split()
        if len(word.strip(".,?!:;()[]{}\"'")) >= 3
        and word.lower().strip(".,?!:;()[]{}\"'") not in stop_words
    ))

    synonyms = {
        "children": ["child"],
        "child's": ["child"],
        "kids": ["child"],
    }

    search_terms = list(keywords)

    for keyword in keywords:
        search_terms.extend(synonyms.get(keyword, []))

    search_terms = list(dict.fromkeys(search_terms))

    if not keywords:
        return {}, None

    section_conditions = [
        or_(
            Section.content.ilike(f"%{keyword}%"),
            Section.heading.ilike(f"%{keyword}%")
        )
        for keyword in search_terms
    ]

    statement = (
        select(Section)
        .join(Section.document)
        .where(
            or_(*section_conditions),
            Document.is_official_source.is_(True)
        )
        .options(joinedload(Section.document))
    )

    document_scope = detect_document_scope(question)

    if document_scope:
        patterns = DOCUMENT_TITLE_PATTERNS[document_scope]

        statement = statement.where(
            or_(*[
                Document.title.ilike(pattern)
                for pattern in patterns
            ])
        )

    sections = db.execute(statement).unique().scalars().all()

    keyword_scores = {}

    for section in sections:
        heading_text = (section.heading or "").lower()
        content_text = (section.content or "").lower()

        heading_score = sum(
            5 for keyword in search_terms
            if keyword in heading_text
        )

        content_score = sum(
            1 for keyword in search_terms
            if keyword in content_text
        )

        score = heading_score + content_score

        # Give additional relevance to the private-key control provision.
        if (
            "private key" in question.lower()
            and "private key" in heading_text
        ):
            score += 20

        if (
            "security" in question.lower()
            and "practices" in question.lower()
            and "reasonable security practices" in heading_text
        ):
            score += 20

        if (
            "due diligence" in question.lower()
            and (
                "intermediary" in question.lower()
                or "intermediaries" in question.lower()
            )
            and "significant social media" not in question.lower()
            and "online gaming" not in question.lower()
            and "due diligence by an intermediary" in heading_text
        ):
            score += 20

        keyword_scores[section.id] = score

    return keyword_scores, document_scope


# --------------------------------------------------
# HYBRID RETRIEVAL
# --------------------------------------------------

def retrieve_sections(question: str, db):
    keyword_scores, document_scope = get_keyword_scores(question, db)

    semantic_results = semantic_search(question, top_k=100)

    semantic_scores = {}

    for result in semantic_results:
        section_id = result["section_id"]
        similarity = result["similarity"]

        semantic_scores[section_id] = max(
            semantic_scores.get(section_id, 0.0),
            similarity
        )

    candidate_ids = (
        set(keyword_scores.keys())
        | set(semantic_scores.keys())
    )

    if not candidate_ids:
        return []

    candidate_statement = (
        select(Section)
        .join(Section.document)
        .where(
            Section.id.in_(candidate_ids),
            Document.is_official_source.is_(True)
        )
        .options(joinedload(Section.document))
    )

    if document_scope:
        patterns = DOCUMENT_TITLE_PATTERNS[document_scope]

        candidate_statement = candidate_statement.where(
            or_(*[
                Document.title.ilike(pattern)
                for pattern in patterns
            ])
        )

    candidate_sections = (
        db.execute(candidate_statement)
        .unique()
        .scalars()
        .all()
    )

    max_keyword_score = max(
        keyword_scores.values(),
        default=0
    )

    ranked_sections = []

    question_normalized = normalize_text(question)

    for section in candidate_sections:
        keyword_score = keyword_scores.get(section.id, 0)
        semantic_score = semantic_scores.get(section.id, 0.0)

        heading_normalized = normalize_text(section.heading or "")
        content_normalized = normalize_text(section.content or "")

        # Match legal concepts even when punctuation differs.
        concept_bonus = 0.0

        has_third_party_information = (
            "third party information" in question_normalized
            and "third party information" in content_normalized
        )

        has_due_diligence = (
            "due diligence" in question_normalized
            and "due diligence" in content_normalized
        )

        has_liability = (
            "liability" in question_normalized
            and (
                "liable" in heading_normalized
                or "liable" in content_normalized
            )
        )

        if (
            has_third_party_information
            and has_due_diligence
            and has_liability
        ):
            concept_bonus = 0.15

        normalized_keyword_score = (
            keyword_score / max_keyword_score
            if max_keyword_score > 0
            else 0.0
        )

        hybrid_score = (
            0.4 * normalized_keyword_score
            + 0.6 * semantic_score
            + concept_bonus
        )

        ranked_sections.append({
            "document_id": section.document.id,
            "document_title": section.document.title,
            "section_number": str(section.section_number),
            "section_heading": section.heading,
            "score": hybrid_score,
        })

    ranked_sections.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return ranked_sections[:TOP_K]

def normalize_text(text: str) -> str:
    """Normalize punctuation and whitespace for phrase matching."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()

# --------------------------------------------------
# EVALUATION METRICS
# --------------------------------------------------

def evaluate_case(test_case: dict, db) -> dict:
    question = test_case["question"]

    expected_document_id = test_case["expected_document_id"]

    expected = {
        (
            expected_document_id,
            str(section_number)
        )
        for section_number in test_case["expected_section_numbers"]
    }

    retrieved = retrieve_sections(question, db)

    retrieved_keys = [
        (
            item["document_id"],
            item["section_number"]
        )
        for item in retrieved
    ]

    relevant_retrieved = [
        key for key in retrieved_keys
        if key in expected
    ]

    precision_at_5 = len(relevant_retrieved) / TOP_K

    recall_at_5 = (
        len(set(relevant_retrieved)) / len(expected)
        if expected
        else 0.0
    )

    reciprocal_rank = 0.0
    first_relevant_rank = None

    for rank, key in enumerate(retrieved_keys, start=1):
        if key in expected:
            first_relevant_rank = rank
            reciprocal_rank = 1 / rank
            break

    return {
        "id": test_case["id"],
        "question": question,
        "question_type": test_case.get("question_type"),
        "expected_document_id": expected_document_id,
        "expected_section_numbers": sorted(
            section_number for _, section_number in expected
        ),
        "retrieved": retrieved,
        "relevant_retrieved_count": len(set(relevant_retrieved)),
        "precision_at_5": precision_at_5,
        "recall_at_5": recall_at_5,
        "first_relevant_rank": first_relevant_rank,
        "reciprocal_rank": reciprocal_rank,
    }


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Evaluation dataset not found: {DATASET_PATH}"
        )

    with open(DATASET_PATH, "r", encoding="utf-8") as file:
        dataset = json.load(file)

    test_cases = dataset["test_cases"]

    db = SessionLocal()

    try:
        results = []

        for index, test_case in enumerate(test_cases, start=1):
            print(
                f"[{index}/{len(test_cases)}] "
                f"Evaluating {test_case['id']}..."
            )

            result = evaluate_case(test_case, db)
            results.append(result)

            print(
                f"  Precision@5: {result['precision_at_5']:.3f} | "
                f"Recall@5: {result['recall_at_5']:.3f} | "
                f"MRR: {result['reciprocal_rank']:.3f}"
            )

        total = len(results)

        summary = {
            "dataset_name": dataset.get("dataset_name"),
            "dataset_version": dataset.get("version"),
            "total_questions": total,
            "precision_at_5": (
                sum(r["precision_at_5"] for r in results) / total
                if total else 0.0
            ),
            "recall_at_5": (
                sum(r["recall_at_5"] for r in results) / total
                if total else 0.0
            ),
            "mrr": (
                sum(r["reciprocal_rank"] for r in results) / total
                if total else 0.0
            ),
            "questions_with_relevant_result": sum(
                1 for r in results
                if r["relevant_retrieved_count"] > 0
            ),
        }

        output = {
            "summary": summary,
            "results": results,
        }

        with open(OUTPUT_PATH, "w", encoding="utf-8") as file:
            json.dump(output, file, indent=4, ensure_ascii=False)

        print("\n========== EVALUATION SUMMARY ==========")
        print(f"Questions evaluated: {summary['total_questions']}")
        print(f"Precision@5:         {summary['precision_at_5']:.3f}")
        print(f"Recall@5:            {summary['recall_at_5']:.3f}")
        print(f"MRR:                 {summary['mrr']:.3f}")
        print(
            "Questions with a relevant result: "
            f"{summary['questions_with_relevant_result']}/{total}"
        )
        print(f"\nDetailed results saved to: {OUTPUT_PATH}")

    finally:
        db.close()


if __name__ == "__main__":
    main()