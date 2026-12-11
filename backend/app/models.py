from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(500))
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="pending")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    graphics: Mapped[list["AnalysisGraphics"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
    )
    tags: Mapped[list["Tag"]] = relationship(
        secondary="analysis_tags",
        back_populates="analyses",
    )


class ExportJob(Base):
    __tablename__ = "export_jobs"
    __table_args__ = (
        Index("ix_export_jobs_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#14b8a6")
    analyses: Mapped[list[Analysis]] = relationship(
        secondary="analysis_tags",
        back_populates="tags",
    )


class AnalysisTag(Base):
    __tablename__ = "analysis_tags"

    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(
        ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )


class AnalysisGraphics(Base):
    __tablename__ = "analysis_graphics"
    __table_args__ = (
        Index("ix_analysis_graphics_analysis_timestamp", "analysis_id", "timestamp"),
        Index("ix_analysis_graphics_analysis_window_timestamp", "analysis_id", "window_seconds", "timestamp"),
    )

    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    window_seconds: Mapped[int] = mapped_column(Integer, primary_key=True)
    value: Mapped[float] = mapped_column(nullable=False)

    analysis: Mapped[Analysis] = relationship(back_populates="graphics")


class AnalysisHistogramRow(Base):
    __tablename__ = "analysis_histograms"
    __table_args__ = (
        Index("ix_analysis_histograms_analysis_window", "analysis_id", "window_seconds"),
    )

    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    window_seconds: Mapped[int] = mapped_column(Integer, primary_key=True)
    bin_start: Mapped[float] = mapped_column(Float, primary_key=True)
    bin_end: Mapped[float] = mapped_column(Float, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    relative_frequency: Mapped[float] = mapped_column(Float, nullable=False)


class AnalysisRecurrenceRow(Base):
    __tablename__ = "analysis_recurrences"
    __table_args__ = (
        Index("ix_analysis_recurrences_analysis_timestamp", "analysis_id", "timestamp"),
    )

    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    repetition: Mapped[int] = mapped_column(Integer, primary_key=True)
    original_value: Mapped[float] = mapped_column(Float, nullable=False)
    displaced_value: Mapped[float] = mapped_column(Float, nullable=False)


class AnalysisSpectrumRow(Base):
    __tablename__ = "analysis_spectra"
    __table_args__ = (
        Index("ix_analysis_spectra_analysis_series", "analysis_id", "series_type"),
    )

    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    series_type: Mapped[str] = mapped_column(String(100), primary_key=True)
    point_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
