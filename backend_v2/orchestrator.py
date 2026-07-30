from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from backend_v2.database import SessionLocal
from backend_v2.models import Book, ExtractionRun, SourceSegment
from backend.config import get_settings
from extractor.llm_client import LLMClient
from extractor.pipeline import extract_recipes_from_segment, ingest_book, segment_book

logger = logging.getLogger(__name__)

MAX_SEGMENT_RETRIES = 3


@dataclass
class ExtractionRunSummary:
    run_id: int
    book_id: int
    source_document_id: int
    segment_ids: List[int]
    recipe_ids: List[int] = field(default_factory=list)
    status: str = "created"
    request_count: int = 0
    cost_estimate_usd: float = 0.0


def _get_or_create_book(session, gutenberg_id: int, title: str = "", author: str = "") -> Book:
    book = session.query(Book).filter_by(gutenberg_id=gutenberg_id).first()
    if book:
        return book
    book = Book(
        gutenberg_id=gutenberg_id,
        title=title or f"Book #{gutenberg_id}",
        author=author,
    )
    session.add(book)
    session.commit()
    logger.info("Created book %d (gutenberg_id=%d)", book.id, gutenberg_id)
    return book


def run_full_extraction(
    gutenberg_id: int,
    file_path: Path,
    title: str = "",
    author: str = "",
    llm_client: Optional[LLMClient] = None,
) -> ExtractionRunSummary:
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    session = SessionLocal()
    try:
        book = _get_or_create_book(session, gutenberg_id, title, author)
        book_id = book.id

        source_doc_id = ingest_book(book_id, file_path)

        segment_ids = segment_book(source_doc_id, file_path)
        if not segment_ids:
            logger.warning("No segments created for source document %d", source_doc_id)
            return ExtractionRunSummary(
                run_id=0,
                book_id=book_id,
                source_document_id=source_doc_id,
                segment_ids=[],
                status="no_segments",
            )

        settings = get_settings()
        run = ExtractionRun(
            source_document_id=source_doc_id,
            provider=settings.llm_provider,
            model=settings.llm_model,
            prompt_version=settings.extraction_prompt_version,
            schema_version=settings.extraction_schema_version,
            status="running",
            started_at=datetime.now(timezone.utc),
            request_count=0,
            cost_estimate_usd=0.0,
        )
        session.add(run)
        session.commit()
        run_id = run.id
        logger.info("Created extraction run %d for book %d", run_id, book_id)

        client = llm_client or LLMClient()

        all_recipe_ids: list[int] = []
        failed_segments: list[int] = []

        for seg_id in segment_ids:
            segment = session.query(SourceSegment).filter_by(id=seg_id).first()
            if segment is None:
                logger.warning("Segment %d not found in DB, skipping", seg_id)
                continue

            if segment.status == "completed":
                logger.info("Segment %d already completed, skipping", seg_id)
                continue

            if segment.retry_count >= MAX_SEGMENT_RETRIES:
                logger.warning(
                    "Segment %d exceeded max retries (%d), skipping",
                    seg_id, MAX_SEGMENT_RETRIES,
                )
                failed_segments.append(seg_id)
                continue

            try:
                recipe_ids = extract_recipes_from_segment(seg_id, run_id, llm_client=client)
                all_recipe_ids.extend(recipe_ids)

                session.refresh(segment)
                if segment.status == "failed":
                    segment.retry_count = (segment.retry_count or 0) + 1
                    session.commit()
                    if segment.retry_count >= MAX_SEGMENT_RETRIES:
                        failed_segments.append(seg_id)

                session.refresh(run)
                if run.status == "budget_exceeded":
                    logger.info("Run %d budget exceeded, stopping segment processing", run_id)
                    break
            except Exception:
                logger.exception("Segment %d raised unexpected exception", seg_id)
                segment.retry_count = (segment.retry_count or 0) + 1
                segment.status = "failed"
                session.commit()

        session.refresh(run)
        if run.status == "running":
            run.status = "completed"
            if failed_segments:
                run.error_message = (
                    f"Segments exceeded retries: {failed_segments}"
                )
        run.completed_at = datetime.now(timezone.utc)
        session.commit()

        logger.info(
            "Extraction run %d finished with status=%s, %d recipes from %d segments, %d failed",
            run_id, run.status, len(all_recipe_ids), len(segment_ids), len(failed_segments),
        )

        return ExtractionRunSummary(
            run_id=run_id,
            book_id=book_id,
            source_document_id=source_doc_id,
            segment_ids=segment_ids,
            recipe_ids=all_recipe_ids,
            status=run.status,
            request_count=run.request_count or 0,
            cost_estimate_usd=run.cost_estimate_usd or 0.0,
        )
    finally:
        session.close()
