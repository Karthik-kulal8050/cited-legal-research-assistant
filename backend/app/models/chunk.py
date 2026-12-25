

from sqlalchemy import (
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base
from backend.app.models.section import Section

class Chunk(Base):
    __tablename__ = "chunks"

    __table_args__ = (
        UniqueConstraint(
            "section_id",
            "chunk_index",
            name="uq_section_chunk_index"
        ),
    )

    # Primary key
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Parent legal section
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # Position of this chunk within its section
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    # Actual text used for retrieval
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    # Original PDF page reference
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    # Approximate token count
    token_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    # Relationship with parent section
    section: Mapped["Section"] = relationship(
        "Section",
        back_populates="chunks"
    )
