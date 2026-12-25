
from sqlalchemy import select

from backend.app.database.connection import SessionLocal
from backend.app.models import Chunk, ChunkEmbedding
from backend.app.services.embedding import (
    generate_embeddings,
    MODEL_NAME,
)

BATCH_SIZE = 32


def generate_and_store_embeddings():
    db = SessionLocal()

    try:
        chunks = db.execute(
            select(Chunk).order_by(Chunk.id)
        ).scalars().all()

        existing_ids = set(
            db.execute(
                select(ChunkEmbedding.chunk_id)
                .join(Chunk, Chunk.id == ChunkEmbedding.chunk_id)
                .where(ChunkEmbedding.model_name == MODEL_NAME)
            ).scalars().all()
        )

        pending_chunks = [
            chunk for chunk in chunks
            if chunk.id not in existing_ids
        ]

        print("Total chunks:", len(chunks))
        print("Already embedded:", len(existing_ids))
        print("Remaining:", len(pending_chunks))

        for start in range(0, len(pending_chunks), BATCH_SIZE):
            batch = pending_chunks[start:start + BATCH_SIZE]

            texts = [
                f"{chunk.content}"
                for chunk in batch
            ]

            vectors = generate_embeddings(texts)

            for chunk, vector in zip(batch, vectors):
                db.add(
                    ChunkEmbedding(
                        chunk_id=chunk.id,
                        model_name=MODEL_NAME,
                        vector_data=vector,
                    )
                )

            db.commit()

            print(
                f"Processed {min(start + BATCH_SIZE, len(pending_chunks))}"
                f"/{len(pending_chunks)}"
            )

        print("Embedding generation completed.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    generate_and_store_embeddings()
