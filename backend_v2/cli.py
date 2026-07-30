from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from backend_v2.batch import discover_english_cookbooks, download_books, extract_books, run_batch
from backend_v2.database import DATA_DIR, SessionLocal
from backend_v2.models import SourceSegment
from backend_v2.orchestrator import run_full_extraction


def _reset_failed_segments() -> None:
    session = SessionLocal()
    try:
        count = (
            session.query(SourceSegment)
            .filter(SourceSegment.status == "failed")
            .update({"status": "pending", "retry_count": 0})
        )
        session.commit()
        if count:
            logging.getLogger(__name__).info("Reset %d failed segment(s) to pending", count)
        else:
            logging.getLogger(__name__).info("No failed segments to reset")
    finally:
        session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Recipe Extraction CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    extract = sub.add_parser("extract", help="Run full extraction on a book")
    extract.add_argument("--gutenberg-id", type=int, required=True, help="Project Gutenberg ID")
    extract.add_argument("--file", type=Path, required=True, help="Path to the raw text file")
    extract.add_argument("--title", type=str, default="", help="Book title")
    extract.add_argument("--author", type=str, default="", help="Book author")
    extract.add_argument("--provider", type=str, default=None, help="LLM provider name")
    extract.add_argument("--model", type=str, default=None, help="LLM model name")
    extract.add_argument("--max-requests", type=int, default=None, help="Max LLM requests per run")
    extract.add_argument("--max-cost", type=float, default=None, help="Max LLM cost per run in USD")

    download = sub.add_parser("download", help="Download Gutenberg cookbooks (Phase 1)")
    download.add_argument("--max-books", type=int, default=30, help="Maximum books to download")
    download.add_argument("--language", type=str, default="en", help="Language filter")
    download.add_argument("--dry-run", action="store_true", help="List books without downloading")
    download.add_argument("--include-existing", action="store_true",
                          help="Include already-processed books")

    batch = sub.add_parser("batch", help="Discover, download, and extract (Phases 1-3)")
    batch.add_argument("--max-books", type=int, default=3, help="Maximum books to process")
    batch.add_argument("--language", type=str, default="en", help="Language filter")
    batch.add_argument("--max-total-cost", type=float, default=5.0,
                       help="Stop batch when cumulative cost exceeds this (USD)")
    batch.add_argument("--retry-failed", action="store_true",
                       help="Reset failed segments to pending before extraction")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    if args.command == "extract":
        summary = run_full_extraction(
            gutenberg_id=args.gutenberg_id,
            file_path=args.file.resolve(),
            title=args.title or "",
            author=args.author or "",
        )
        print(f"Run {summary.run_id}: {summary.status}")
        print(f"  Book: {summary.book_id}")
        print(f"  Segments: {len(summary.segment_ids)}")
        print(f"  Recipes found: {len(summary.recipe_ids)}")
        print(f"  Requests: {summary.request_count}")
        print(f"  Cost: ${summary.cost_estimate_usd:.4f}")
        sys.exit(0 if summary.status in ("completed", "no_segments") else 1)

    elif args.command == "download":
        books = discover_english_cookbooks(
            max_books=args.max_books,
            language=args.language,
            skip_existing=not args.include_existing,
        )
        if not books:
            print("No new cookbooks found.")
            sys.exit(0)
        print(f"Found {len(books)} cookbook(s):")
        for b in books:
            print(f"  pg{b.id:>6}  [{b.language}] {b.title} by {b.authors}")
        if args.dry_run:
            print("\nDry-run mode — no files downloaded.")
            sys.exit(0)
        downloaded = download_books(books)
        print(f"\nDownloaded {len(downloaded)} of {len(books)} book(s)")

    elif args.command == "batch":
        if args.retry_failed:
            _reset_failed_segments()
        results = run_batch(
            max_books=args.max_books,
            language=args.language,
            max_total_cost=args.max_total_cost,
        )
        sys.exit(0 if any(r.status == "completed" for r in results) else 1)


if __name__ == "__main__":
    main()
