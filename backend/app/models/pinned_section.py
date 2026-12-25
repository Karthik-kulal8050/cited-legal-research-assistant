
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


class PinnedSection(Base):
    __tablename__ = "pinned_sections"

    __table_args__ = (
        UniqueConstraint(
            "thread_id",
            "section_id",
            name="uq_thread_pinned_section"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    thread_id: Mapped[int] = mapped_column(
        ForeignKey("research_threads.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    note: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    pinned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    thread = relationship(
        "ResearchThread",
        back_populates="pinned_sections"
    )

    section = relationship(
        "Section",
        back_populates="pinned_references"
    )
