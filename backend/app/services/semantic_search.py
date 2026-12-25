import math

from sqlalchemy import select

from backend.app.database.connection import SessionLocal
from backend.app.models import Chunk, ChunkEmbedding, Document, Section
from backend.app.services.embedding import (
    generate_embedding,
    MODEL_NAME,
)


def cosine_similarity(vector_a: list[float], vector_b: list[float]) -> float:
    """Calculate cosine similarity between two vectors."""

    dot_product = sum(a * b for a, b in zip(vector_a, vector_b))

    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


def semantic_search(question: str, top_k: int = 5) -> list[dict]:
    """Retrieve semantically relevant chunks from official documents only."""

    if not question.strip():
        raise ValueError("Question cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    question_vector = generate_embedding(question)

    db = SessionLocal()

    try:
        rows = db.execute(
            select(Chunk, Section, ChunkEmbedding)
            .join(Section, Chunk.section_id == Section.id)
            .join(Section.document)
            .join(
                ChunkEmbedding,
                ChunkEmbedding.chunk_id == Chunk.id
            )
            .where(
                ChunkEmbedding.model_name == MODEL_NAME,
                Document.is_official_source.is_(True)
            )
        ).all()

        results = []

        for chunk, section, embedding in rows:
            score = cosine_similarity(
                question_vector,
                embedding.vector_data
            )

            results.append({
                "chunk_id": chunk.id,
                "section_id": section.id,
                "section_number": section.section_number,
                "section_heading": section.heading,
                "page_number": chunk.page_number,
                "content": chunk.content,
                "similarity": score,
            })

        results.sort(
            key=lambda item: item["similarity"],
            reverse=True
        )

        return results[:top_k]

    finally:
        db.close()