
from __future__ import annotations

from sqlalchemy import (
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base
from backend.app.models.document import Document


class Section(Base):
    __tablename__ = "sections"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "section_number",
            name="uq_document_section_number"
        ),
    )

    # Primary key
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Parent document
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # Legal provision information
    section_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    heading: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    # Original text of the legal provision
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    # Source location inside the original document
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    # Relationships
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="sections"
    )

    chunks = relationship(
        "Chunk",
        back_populates="section",
        cascade="all, delete-orphan"
    )

    citations = relationship(
        "Citation",
        back_populates="section"
    )

    pinned_references = relationship(
        "PinnedSection",
        back_populates="section"
    )
