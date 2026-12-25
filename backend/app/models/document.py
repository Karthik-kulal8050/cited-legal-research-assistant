
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


class Document(Base):
    __tablename__ = "documents"

    # Primary key
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Basic document information
    title: Mapped[str] = mapped_column(
        String(300),
        nullable=False
    )

    document_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    # Official source information
    source_url: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    is_official_source: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    # Publication and legal-effect metadata
    publication_date: Mapped[datetime | None] = mapped_column(
        Date,
        nullable=True
    )

    effective_from: Mapped[datetime | None] = mapped_column(
        Date,
        nullable=True
    )

    effective_to: Mapped[datetime | None] = mapped_column(
        Date,
        nullable=True
    )

    legal_status_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # File information
    file_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False
    )

    file_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        unique=True
    )

    # Record creation time
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    # Relationship with sections
    sections = relationship(
        "Section",
        back_populates="document",
        cascade="all, delete-orphan"
    )
