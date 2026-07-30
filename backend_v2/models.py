from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import relationship

from backend_v2.database import Base


class Book(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True, autoincrement=True)
    gutenberg_id = Column(Integer, unique=True, nullable=False, index=True)
    title = Column(String(500), nullable=False)
    author = Column(String(500), default="", nullable=False)
    subjects = Column(JSON, default=list, nullable=False)
    source_url = Column(String(1000), default="", nullable=False)
    language = Column(String(10), default="", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    source_documents = relationship("SourceDocument", back_populates="book", cascade="all, delete-orphan")
    recipes = relationship("Recipe", back_populates="book")


class SourceDocument(Base):
    __tablename__ = "source_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    book_id = Column(ForeignKey("books.id"), nullable=False, index=True)
    file_path = Column(String(1000), nullable=False)
    checksum = Column(String(128), nullable=False, unique=True)
    line_count = Column(Integer, nullable=False)
    status = Column(String(50), default="pending", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    book = relationship("Book", back_populates="source_documents")
    source_segments = relationship("SourceSegment", back_populates="source_document", cascade="all, delete-orphan")
    extraction_runs = relationship("ExtractionRun", back_populates="source_document", cascade="all, delete-orphan")


class SourceSegment(Base):
    __tablename__ = "source_segments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_document_id = Column(ForeignKey("source_documents.id"), nullable=False, index=True)
    start_line = Column(Integer, nullable=False)
    end_line = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    checksum = Column(String(128), nullable=False, unique=True)
    status = Column(String(50), default="pending", nullable=False, index=True)
    retry_count = Column(Integer, default=0, nullable=False)

    source_document = relationship("SourceDocument", back_populates="source_segments")
    recipes = relationship("Recipe", back_populates="source_segment")


class ExtractionRun(Base):
    __tablename__ = "extraction_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_document_id = Column(ForeignKey("source_documents.id"), nullable=False, index=True)
    provider = Column(String(100), nullable=False)
    model = Column(String(200), nullable=False)
    prompt_version = Column(String(100), nullable=False)
    schema_version = Column(String(100), nullable=False)
    status = Column(String(50), default="created", nullable=False, index=True)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    error_message = Column(Text)
    request_count = Column(Integer, default=0, nullable=False)
    cost_estimate_usd = Column(Float, default=0.0, nullable=False)

    source_document = relationship("SourceDocument", back_populates="extraction_runs")
    recipes = relationship("Recipe", back_populates="extraction_run")


class Recipe(Base):
    __tablename__ = "recipes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    book_id = Column(ForeignKey("books.id"), nullable=False, index=True)
    source_segment_id = Column(ForeignKey("source_segments.id"), nullable=False, index=True)
    extraction_run_id = Column(ForeignKey("extraction_runs.id"), nullable=False, index=True)
    title = Column(String(500), nullable=False, index=True)
    yield_text = Column(Text)
    notes = Column(Text)
    raw_source_excerpt = Column(Text, nullable=False)
    source_start_line = Column(Integer, nullable=False)
    source_end_line = Column(Integer, nullable=False)
    confidence = Column(Float)
    review_status = Column(String(50), default="pending", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    book = relationship("Book", back_populates="recipes")
    source_segment = relationship("SourceSegment", back_populates="recipes")
    extraction_run = relationship("ExtractionRun", back_populates="recipes")
    ingredients = relationship("RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan")
    steps = relationship("RecipeStep", back_populates="recipe", cascade="all, delete-orphan")
    review_flags = relationship("ReviewFlag", back_populates="recipe", cascade="all, delete-orphan")


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id = Column(ForeignKey("recipes.id"), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    raw_text = Column(Text, nullable=False)
    quantity = Column(String(100))
    unit = Column(String(100))
    ingredient_name = Column(String(300))
    normalized_name = Column(String(300), index=True)
    preparation = Column(Text)

    recipe = relationship("Recipe", back_populates="ingredients")


class RecipeStep(Base):
    __tablename__ = "recipe_steps"

    id = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id = Column(ForeignKey("recipes.id"), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    instruction_text = Column(Text, nullable=False)
    source_line_start = Column(Integer)
    source_line_end = Column(Integer)

    recipe = relationship("Recipe", back_populates="steps")


class ReviewFlag(Base):
    __tablename__ = "review_flags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id = Column(ForeignKey("recipes.id"), nullable=False, index=True)
    flag_type = Column(String(100), nullable=False, index=True)
    details = Column(JSON, default=dict, nullable=False)
    resolved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    recipe = relationship("Recipe", back_populates="review_flags")


__all__ = [
    "Base",
    "Book",
    "SourceDocument",
    "SourceSegment",
    "ExtractionRun",
    "Recipe",
    "RecipeIngredient",
    "RecipeStep",
    "ReviewFlag",
]
