from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from backend_v2.database import DATA_DIR, SessionLocal, init_db
from backend_v2.models import Book
from backend_v2.orchestrator import run_full_extraction
from backend.config import get_settings
from extractor.llm_client import LLMClient
from scraper.catalog import BookEntry, download_catalog, filter_cookbooks
from scraper.downloader import download_text

logger = logging.getLogger(__name__)

CACHE_DIR = DATA_DIR / "texts"


@dataclass
class BatchResult:
    gutenberg_id: int
    title: str
    run_id: int
    status: str
    recipe_count: int
    request_count: int
    cost_estimate_usd: float
    error: Optional[str] = None


def discover_english_cookbooks(
    max_books: int = 30,
    language: str = "en",
    skip_existing: bool = True,
) -> list[BookEntry]:
    catalog = DATA_DIR / "pg_catalog.csv"
    download_catalog(catalog)
    entries = filter_cookbooks(catalog, max_books=max_books, language=language)

    if skip_existing:
        session = SessionLocal()
        try:
            existing = {
                row[0]
                for row in session.query(Book.gutenberg_id).all()
            }
        finally:
            session.close()
        before = len(entries)
        entries = [e for e in entries if e.id not in existing]
        skipped = before - len(entries)
        if skipped:
            print(f"Skipped {skipped} already-processed book(s)")

    return entries


def download_books(
    books: list[BookEntry],
    cache_dir: Optional[Path] = None,
) -> dict[int, Path]:
    cache_dir = cache_dir or CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)

    results: dict[int, Path] = {}
    total = len(books)
    for i, book in enumerate(books, 1):
        print(f"[{i}/{total}] Downloading pg{book.id}.txt ({book.title})...")
        path = download_text(book.id, book.text_url, cache_dir)
        if path is None:
            print(f"  SKIP — download failed")
            continue
        results[book.id] = path
    return results


def extract_books(
    books: list[BookEntry],
    cache_dir: Optional[Path] = None,
    language: str = "en",
    max_total_cost: float = 5.0,
    llm_client: Optional[LLMClient] = None,
) -> list[BatchResult]:
    cache_dir = cache_dir or CACHE_DIR
    client = llm_client or LLMClient()
    settings = get_settings()

    results: list[BatchResult] = []
    cumulative_cost = 0.0
    total = len(books)

    for i, book in enumerate(books, 1):
        file_path = cache_dir / f"pg{book.id}.txt"
        if not file_path.exists():
            results.append(BatchResult(
                gutenberg_id=book.id,
                title=book.title,
                run_id=0,
                status="skipped",
                recipe_count=0,
                request_count=0,
                cost_estimate_usd=0.0,
                error=f"File not found: {file_path}",
            ))
            print(f"  [{i}/{total}] {book.title} — SKIP (file not downloaded)")
            continue

        print(f"  [{i}/{total}] Extracting {book.title}...")

        try:
            summary = run_full_extraction(
                gutenberg_id=book.id,
                file_path=file_path,
                title=book.title,
                author=book.authors,
                llm_client=client,
            )
            cumulative_cost += summary.cost_estimate_usd

            results.append(BatchResult(
                gutenberg_id=book.id,
                title=book.title,
                run_id=summary.run_id,
                status=summary.status,
                recipe_count=len(summary.recipe_ids),
                request_count=summary.request_count,
                cost_estimate_usd=summary.cost_estimate_usd,
            ))

            print(f"    Run #{summary.run_id}: {summary.status}, "
                  f"{len(summary.recipe_ids)} recipes, "
                  f"${summary.cost_estimate_usd:.4f}")

            if cumulative_cost >= max_total_cost:
                print(f"  Cumulative cost ${cumulative_cost:.4f} >= "
                      f"max ${max_total_cost:.2f}, stopping")
                remaining = total - i
                for j in range(i, total):
                    results.append(BatchResult(
                        gutenberg_id=books[j].id,
                        title=books[j].title,
                        run_id=0,
                        status="budget_exceeded",
                        recipe_count=0,
                        request_count=0,
                        cost_estimate_usd=0.0,
                    ))
                break

        except Exception as e:
            logger.exception("Extraction failed for book %d", book.id)
            results.append(BatchResult(
                gutenberg_id=book.id,
                title=book.title,
                run_id=0,
                status="failed",
                recipe_count=0,
                request_count=0,
                cost_estimate_usd=0.0,
                error=str(e),
            ))

    return results


def run_batch(
    max_books: int = 3,
    language: str = "en",
    max_total_cost: float = 5.0,
) -> list[BatchResult]:
    print("=== Phase 1: Discover ===")
    books = discover_english_cookbooks(max_books=max_books, language=language)
    if not books:
        print("No new cookbooks found.")
        return []
    for b in books:
        print(f"  pg{b.id}: {b.title} by {b.authors} [{b.language}]")

    print(f"\n=== Phase 2: Download ===")
    downloaded = download_books(books)
    books_to_extract = [b for b in books if b.id in downloaded]
    if not books_to_extract:
        print("No books were downloaded.")
        return []

    print(f"\n=== Phase 3: Extract ===")
    results = extract_books(books_to_extract, max_total_cost=max_total_cost)

    print(f"\n=== Summary ===")
    total_cost = sum(r.cost_estimate_usd for r in results)
    total_recipes = sum(r.recipe_count for r in results)
    success = sum(1 for r in results if r.status == "completed")
    failed = sum(1 for r in results if r.status in ("failed", "skipped"))
    print(f"  {success} succeeded, {failed} failed")
    print(f"  {total_recipes} total recipes extracted")
    print(f"  Total cost: ${total_cost:.4f}")
    return results
