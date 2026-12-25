
from sqlalchemy import (
    Float,
    ForeignKey,
    Integer,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


class Citation(Base):
    __tablename__ = "citations"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Answer associated with this citation
    answer_id: Mapped[int] = mapped_column(
        ForeignKey("answers.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # Actual legal section being cited
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    # Retrieved chunk that supported this citation, if available
    chunk_id: Mapped[int | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"),
        nullable=True
    )

    # Supporting excerpt from the original legal text
    supporting_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # Retrieval relevance score
    relevance_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    # Relationships
    answer = relationship(
        "Answer",
        back_populates="citations"
    )

    section = relationship(
        "Section",
        back_populates="citations"
    )

    chunk = relationship("Chunk")
