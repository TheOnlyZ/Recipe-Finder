from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any, Optional

from backend_v2.database import SessionLocal, init_db
from backend_v2.models import (
    Book,
    ExtractionRun,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    ReviewFlag,
    SourceDocument,
    SourceSegment,
)
from backend.config import get_settings
from extractor.llm_client import LLMClient
from extractor.prompts import PROMPT_V1
from extractor.validator import compute_fingerprint, is_valid_json_schema, validate_extraction
from source_processor.processor import (
    SEGMENT_OVERLAP,
    SEGMENT_SIZE,
    clean_gutenberg_text,
    create_segments,
    number_lines,
)

logger = logging.getLogger(__name__)


def ingest_book(book_id: int, file_path: Path) -> int:
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    body = clean_gutenberg_text(raw)
    lines = number_lines(body)

    session = SessionLocal()
    try:
        existing = session.query(SourceDocument).filter_by(book_id=book_id, file_path=str(file_path)).first()
        if existing:
            logger.info("Source document already exists for book %s", book_id)
            return existing.id

        doc = SourceDocument(
            book_id=book_id,
            file_path=str(file_path),
            checksum=hashlib.sha256(body.encode()).hexdigest(),
            line_count=len(lines),
            status="ingested",
        )
        session.add(doc)
        session.commit()
        logger.info("Ingested source document %d for book %d", doc.id, book_id)
        return doc.id
    finally:
        session.close()


def segment_book(source_document_id: int, file_path: Path) -> list[int]:
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    body = clean_gutenberg_text(raw)
    lines = number_lines(body)
    segments = create_segments(lines)

    session = SessionLocal()
    ids = []
    try:
        for seg in segments:
            existing = session.query(SourceSegment).filter_by(source_document_id=source_document_id, checksum=seg["checksum"]).first()
            if existing:
                ids.append(existing.id)
                continue
            model = SourceSegment(
                source_document_id=source_document_id,
                start_line=seg["start_line"],
                end_line=seg["end_line"],
                content=seg["content"],
                checksum=seg["checksum"],
                status="pending",
            )
            session.add(model)
            session.flush()
            ids.append(model.id)
            logger.debug("Created segment %d (lines %d-%d)", model.id, seg["start_line"], seg["end_line"])
        session.commit()
    finally:
        session.close()
    return ids


def extract_recipes_from_segment(
    source_segment_id: int,
    extraction_run_id: int,
    llm_client: Optional[LLMClient] = None,
) -> list[int]:
    session = SessionLocal()
    try:
        segment = session.query(SourceSegment).filter_by(id=source_segment_id).first()
        if not segment:
            logger.error("Segment %d not found", source_segment_id)
            return []

        run = session.query(ExtractionRun).filter_by(id=extraction_run_id).first()
        if not run:
            logger.error("Extraction run %d not found", extraction_run_id)
            return []

        settings = get_settings()
        if (run.request_count or 0) >= settings.max_llm_requests_per_run:
            logger.warning(
                "Request budget exceeded for run %d (%d >= %d)",
                extraction_run_id, run.request_count, settings.max_llm_requests_per_run,
            )
            run.status = "budget_exceeded"
            session.commit()
            return []

        if (run.cost_estimate_usd or 0.0) >= settings.max_llm_cost_per_run_usd:
            logger.warning(
                "Cost budget exceeded for run %d ($%.4f >= $%.2f)",
                extraction_run_id, run.cost_estimate_usd, settings.max_llm_cost_per_run_usd,
            )
            run.status = "budget_exceeded"
            session.commit()
            return []

        client = llm_client or LLMClient()
        extraction = client.extract(PROMPT_V1, _format_segment(segment))

        run.request_count = (run.request_count or 0) + 1
        run.cost_estimate_usd = (run.cost_estimate_usd or 0.0) + extraction.cost_estimate_usd
        session.flush()

        if extraction.error:
            logger.warning(
                "LLM call failed for segment %d: %s",
                source_segment_id, extraction.error,
            )
            segment.status = "failed"
            session.commit()
            return []

        if not is_valid_json_schema(extraction):
            logger.error("Invalid JSON schema from LLM for segment %d", source_segment_id)
            segment.status = "failed"
            session.commit()
            return []

        errors = validate_extraction(extraction, segment.content, segment.start_line)
        if errors:
            logger.warning("Validation errors for segment %d: %s", source_segment_id, errors)
            segment.status = "failed"
            session.commit()
            return []

        if extraction["type"] == "not_recipe":
            segment.status = "completed"
            session.commit()
            return []

        if extraction["type"] == "insufficient_context":
            segment.status = "needs_context"
            session.commit()
            return []

        recipes_to_save = []
        if extraction["type"] == "recipe":
            recipes_to_save.append(extraction)
        else:
            recipes_to_save.extend(extraction.get("recipes", []))

        saved_ids = []
        for r in recipes_to_save:
            recipe_id = _save_recipe(session, run, segment, r)
            if recipe_id:
                saved_ids.append(recipe_id)
                logger.info("Saved recipe %d from segment %d", recipe_id, source_segment_id)

        segment.status = "completed"
        session.commit()
        return saved_ids
    finally:
        session.close()


def _save_recipe(session, run: ExtractionRun, segment: SourceSegment, data: dict) -> Optional[int]:
    from sqlalchemy import and_

    fingerprint = compute_fingerprint(data)
    existing = session.query(Recipe).filter(
        Recipe.source_segment_id == segment.id,
        Recipe.source_start_line == data.get("source_start_line"),
        Recipe.source_end_line == data.get("source_end_line"),
    ).first()
    if existing:
        logger.info("Recipe already exists for segment %d, span %d-%d", segment.id, data.get("source_start_line"), data.get("source_end_line"))
        return existing.id

    recipe = Recipe(
        book_id=run.source_document.book_id,
        source_segment_id=segment.id,
        extraction_run_id=run.id,
        title=data.get("title", "Untitled"),
        yield_text=data.get("yield"),
        notes=data.get("notes"),
        raw_source_excerpt=segment.content,
        source_start_line=data.get("source_start_line", segment.start_line),
        source_end_line=data.get("source_end_line", segment.end_line),
        confidence=data.get("confidence"),
        review_status="pending",
    )
    session.add(recipe)
    session.flush()

    for i, ing in enumerate(data.get("ingredients", [])):
        session.add(RecipeIngredient(
            recipe_id=recipe.id,
            sequence=i + 1,
            raw_text=ing.get("raw_text", ""),
            quantity=ing.get("quantity"),
            unit=ing.get("unit"),
            ingredient_name=ing.get("ingredient_name"),
            normalized_name=ing.get("normalized_name"),
            preparation=ing.get("preparation"),
        ))

    for i, step in enumerate(data.get("instructions", [])):
        session.add(RecipeStep(
            recipe_id=recipe.id,
            sequence=i + 1,
            instruction_text=step.get("text", ""),
            source_line_start=step.get("start_line"),
            source_line_end=step.get("end_line"),
        ))

    return recipe.id


def _format_segment(segment: SourceSegment) -> str:
    lines = segment.content.split("\n")
    numbered = [f"{segment.start_line + i:06d} | {l}" for i, l in enumerate(lines)]
    return "\n".join(numbered)
