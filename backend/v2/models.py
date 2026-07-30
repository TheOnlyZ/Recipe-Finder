from __future__ import annotations

from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import V2Base


class TimestampMixin:
    created_at: Mapped[Any] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[Any] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Book(V2Base, TimestampMixin):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    gutenberg_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    subjects: Mapped[Any] = mapped_column(JSON, default=list, nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)

    source_documents: Mapped[List["SourceDocument"]] = relationship(
        back_populates="book",
        cascade="all, delete-orphan",
    )
    recipes: Mapped[List["Recipe"]] = relationship(back_populates="book")


class SourceDocument(V2Base):
    __tablename__ = "source_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), nullable=False, index=True)
    original_local_file: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_checksum: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    encoding: Mapped[str] = mapped_column(String(100), default="utf-8", nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False)
    gutenberg_start_line: Mapped[Optional[int]] = mapped_column(Integer)
    gutenberg_end_line: Mapped[Optional[int]] = mapped_column(Integer)
    acquired_at: Mapped[Any] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False, index=True)
    error_info: Mapped[Optional[Any]] = mapped_column(JSON)

    book: Mapped[Book] = relationship(back_populates="source_documents")
    extraction_runs: Mapped[List["ExtractionRun"]] = relationship(
        back_populates="source_document",
        cascade="all, delete-orphan",
    )
    source_segments: Mapped[List["SourceSegment"]] = relationship(
        back_populates="source_document",
        cascade="all, delete-orphan",
    )
    recipes: Mapped[List["Recipe"]] = relationship(back_populates="source_document")

    __table_args__ = (CheckConstraint("line_count >= 0", name="ck_source_documents_line_count_nonnegative"),)


class ExtractionRun(V2Base):
    __tablename__ = "extraction_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_document_id: Mapped[int] = mapped_column(ForeignKey("source_documents.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(100), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_checksum: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    configuration: Mapped[Any] = mapped_column(JSON, default=dict, nullable=False)
    configuration_checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    started_at: Mapped[Optional[Any]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[Any]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(50), default="created", nullable=False, index=True)
    error_info: Mapped[Optional[Any]] = mapped_column(JSON)
    created_at: Mapped[Any] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    source_document: Mapped[SourceDocument] = relationship(back_populates="extraction_runs")
    segment_extractions: Mapped[List["SegmentExtraction"]] = relationship(
        back_populates="extraction_run",
        cascade="all, delete-orphan",
    )
    recipes: Mapped[List["Recipe"]] = relationship(back_populates="extraction_run")

    __table_args__ = (
        UniqueConstraint(
            "source_document_id",
            "provider",
            "model",
            "prompt_version",
            "schema_version",
            "source_checksum",
            "configuration_checksum",
            name="uq_extraction_runs_idempotency_key",
        ),
    )


class SourceSegment(V2Base, TimestampMixin):
    __tablename__ = "source_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_document_id: Mapped[int] = mapped_column(ForeignKey("source_documents.id"), nullable=False, index=True)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    exact_source_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    segment_checksum: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    processing_status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False, index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[Optional[Any]] = mapped_column(JSON)

    source_document: Mapped[SourceDocument] = relationship(back_populates="source_segments")
    segment_extractions: Mapped[List["SegmentExtraction"]] = relationship(
        back_populates="source_segment",
        cascade="all, delete-orphan",
    )
    recipes: Mapped[List["Recipe"]] = relationship(back_populates="source_segment")

    __table_args__ = (
        CheckConstraint("start_line > 0", name="ck_source_segments_start_line_positive"),
        CheckConstraint("end_line >= start_line", name="ck_source_segments_valid_range"),
        CheckConstraint("attempt_count >= 0", name="ck_source_segments_attempt_count_nonnegative"),
        UniqueConstraint("source_document_id", "start_line", "end_line", name="uq_source_segments_document_range"),
    )


class SegmentExtraction(V2Base):
    __tablename__ = "segment_extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_segment_id: Mapped[int] = mapped_column(ForeignKey("source_segments.id"), nullable=False, index=True)
    extraction_run_id: Mapped[int] = mapped_column(ForeignKey("extraction_runs.id"), nullable=False, index=True)
    raw_response: Mapped[Optional[Any]] = mapped_column(JSON)
    parsed_response: Mapped[Optional[Any]] = mapped_column(JSON)
    response_status: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer)
    cost_estimate_usd: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[Any] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    source_segment: Mapped[SourceSegment] = relationship(back_populates="segment_extractions")
    extraction_run: Mapped[ExtractionRun] = relationship(back_populates="segment_extractions")

    __table_args__ = (
        UniqueConstraint("source_segment_id", "extraction_run_id", name="uq_segment_extractions_segment_run"),
    )


class Recipe(V2Base, TimestampMixin):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), nullable=False, index=True)
    source_document_id: Mapped[int] = mapped_column(ForeignKey("source_documents.id"), nullable=False, index=True)
    extraction_run_id: Mapped[int] = mapped_column(ForeignKey("extraction_runs.id"), nullable=False, index=True)
    source_segment_id: Mapped[int] = mapped_column(ForeignKey("source_segments.id"), nullable=False, index=True)
    original_title: Mapped[Optional[str]] = mapped_column(String(500))
    display_title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    original_yield: Mapped[Optional[str]] = mapped_column(Text)
    original_notes: Mapped[Optional[str]] = mapped_column(Text)
    source_start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    source_end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    exact_source_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    review_status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False, index=True)
    review_flags: Mapped[Any] = mapped_column(JSON, default=list, nullable=False)
    canonical_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    publication_status: Mapped[str] = mapped_column(String(50), default="unpublished", nullable=False, index=True)

    book: Mapped[Book] = relationship(back_populates="recipes")
    source_document: Mapped[SourceDocument] = relationship(back_populates="recipes")
    extraction_run: Mapped[ExtractionRun] = relationship(back_populates="recipes")
    source_segment: Mapped[SourceSegment] = relationship(back_populates="recipes")
    ingredients: Mapped[List["RecipeIngredient"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeIngredient.sequence",
    )
    steps: Mapped[List["RecipeStep"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeStep.sequence",
    )
    review_events: Mapped[List["ReviewEvent"]] = relationship(back_populates="recipe")

    __table_args__ = (
        CheckConstraint("source_start_line > 0", name="ck_recipes_start_line_positive"),
        CheckConstraint("source_end_line >= source_start_line", name="ck_recipes_valid_range"),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_recipes_confidence_range"),
        UniqueConstraint(
            "source_document_id",
            "source_start_line",
            "source_end_line",
            "canonical_fingerprint",
            name="uq_recipes_source_span_fingerprint",
        ),
        Index("ix_recipes_public_review", "publication_status", "review_status"),
    )


class RecipeIngredient(V2Base):
    __tablename__ = "recipe_ingredients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), nullable=False, index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_source_text: Mapped[str] = mapped_column(Text, nullable=False)
    quantity_text: Mapped[Optional[str]] = mapped_column(String(100))
    unit_text: Mapped[Optional[str]] = mapped_column(String(100))
    original_ingredient_name: Mapped[Optional[str]] = mapped_column(String(300))
    normalized_ingredient_name: Mapped[Optional[str]] = mapped_column(String(300), index=True)
    preparation: Mapped[Optional[str]] = mapped_column(Text)
    optional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_start_line: Mapped[Optional[int]] = mapped_column(Integer)
    source_end_line: Mapped[Optional[int]] = mapped_column(Integer)

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")

    __table_args__ = (
        UniqueConstraint("recipe_id", "sequence", name="uq_recipe_ingredients_recipe_sequence"),
        CheckConstraint("sequence > 0", name="ck_recipe_ingredients_sequence_positive"),
        CheckConstraint(
            "source_start_line IS NULL OR source_end_line IS NULL OR source_end_line >= source_start_line",
            name="ck_recipe_ingredients_valid_range",
        ),
    )


class RecipeStep(V2Base):
    __tablename__ = "recipe_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), nullable=False, index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    original_step_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[Optional[str]] = mapped_column(Text)
    source_start_line: Mapped[Optional[int]] = mapped_column(Integer)
    source_end_line: Mapped[Optional[int]] = mapped_column(Integer)

    recipe: Mapped[Recipe] = relationship(back_populates="steps")

    __table_args__ = (
        UniqueConstraint("recipe_id", "sequence", name="uq_recipe_steps_recipe_sequence"),
        CheckConstraint("sequence > 0", name="ck_recipe_steps_sequence_positive"),
        CheckConstraint(
            "source_start_line IS NULL OR source_end_line IS NULL OR source_end_line >= source_start_line",
            name="ck_recipe_steps_valid_range",
        ),
    )


class ReviewEvent(V2Base):
    __tablename__ = "review_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipe_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recipes.id"), index=True)
    source_segment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("source_segments.id"), index=True)
    flag_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    details: Mapped[Any] = mapped_column(JSON, default=dict, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(50), default="open", nullable=False, index=True)
    reviewer_action: Mapped[Optional[str]] = mapped_column(String(100))
    reviewer_id: Mapped[Optional[str]] = mapped_column(String(200))
    created_at: Mapped[Any] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    recipe: Mapped[Optional[Recipe]] = relationship(back_populates="review_events")
    source_segment: Mapped[Optional[SourceSegment]] = relationship()

    __table_args__ = (
        CheckConstraint(
            "recipe_id IS NOT NULL OR source_segment_id IS NOT NULL",
            name="ck_review_events_has_subject",
        ),
    )


__all__ = [
    "V2Base",
    "Book",
    "SourceDocument",
    "ExtractionRun",
    "SourceSegment",
    "SegmentExtraction",
    "Recipe",
    "RecipeIngredient",
    "RecipeStep",
    "ReviewEvent",
]
