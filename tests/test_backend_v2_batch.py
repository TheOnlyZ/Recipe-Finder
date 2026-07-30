from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def sample_csv(tmp_path: Path) -> Path:
    csv_path = tmp_path / "pg_catalog.csv"
    csv_path.write_text(
        "Text#,Type,Issued,Title,Language,Authors,Subjects,LoCC,Bookshelves\n"
        "101,Book,2000,English Cookbook,en,Chef A,\"Cooking; Food\",TX,\n"
        "102,Book,2001,Livre de Cuisine,fr,Chef B,\"Cooking; Food\",TX,\n"
        "103,Book,2002,German Kochbuch,de,Chef C,\"Cooking; Cookery\",TX,\n"
        "105,Book,2004,English Baking,en,Chef E,\"Baking; Pastry\",TX,\n"
        "106,Book,2005,Science Cookbook,en,Chef F,\"Cooking; Science\",TX,\n"
    )
    return csv_path


class TestDiscover:
    def test_discover_filters_by_language(self, sample_csv: Path):
        from scraper import catalog as cat_mod
        entries = cat_mod.filter_cookbooks(sample_csv, max_books=10, language="en")
        assert len(entries) == 2
        for e in entries:
            assert e.language == "en"

    def test_filters_out_non_cookbooks(self, tmp_path: Path):
        from scraper import catalog as cat_mod
        csv_path = tmp_path / "pg_filter.csv"
        csv_path.write_text(
            "Text#,Type,Issued,Title,Language,Authors,Subjects,LoCC,Bookshelves\n"
            "101,Book,2000,Cookbook,en,Chef A,\"Cooking; Food\",TX,\n"
            "202,Book,2001,Fiction Novel,en,Writer B,\"Fiction; Drama\",PR,\n"
        )
        entries = cat_mod.filter_cookbooks(csv_path, max_books=10, language="en")
        assert len(entries) == 1
        assert entries[0].id == 101

    def test_book_entry_contains_language(self, sample_csv: Path):
        from scraper import catalog as cat_mod
        entries = cat_mod.filter_cookbooks(sample_csv, max_books=10, language=None)
        assert len(entries) == 4  # all cookbook-subject entries regardless of language
        for e in entries:
            assert e.language in ("en", "fr", "de")


class TestDownload:
    def test_download_books_returns_empty_on_failure(self, tmp_path: Path):
        from backend_v2.batch import download_books
        from scraper.catalog import BookEntry

        cache_dir = tmp_path / "texts"
        cache_dir.mkdir()

        books = [
            BookEntry(id=1, title="Test", authors="A", subjects="Cooking",
                      text_url="file:///nonexistent", language="en"),
        ]

        results = download_books(books, cache_dir)
        assert len(results) == 0  # download fails


class TestBatch:
    def test_discover_english_cookbooks_calls_catalog(self, tmp_path: Path, monkeypatch):
        csv_path = tmp_path / "pg_catalog.csv"
        csv_path.write_text(
            "Text#,Type,Issued,Title,Language,Authors,Subjects,LoCC,Bookshelves\n"
            "101,Book,2000,English Book,en,Chef A,\"Cooking; Food\",TX,\n"
            "102,Book,2001,French Book,fr,Chef B,\"Cooking; Food\",TX,\n"
        )
        monkeypatch.setattr("backend_v2.batch.DATA_DIR", tmp_path)
        monkeypatch.setattr("backend_v2.batch.download_catalog", lambda p: csv_path)

        from backend_v2.batch import discover_english_cookbooks
        entries = discover_english_cookbooks(max_books=5, language="en", skip_existing=False)
        assert len(entries) == 1
        assert entries[0].language == "en"
        assert entries[0].id == 101

    def test_skip_existing_filters_database_books(self, tmp_path: Path, monkeypatch):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base, SessionLocal

        csv_path = tmp_path / "pg_catalog.csv"
        csv_path.write_text(
            "Text#,Type,Issued,Title,Language,Authors,Subjects,LoCC,Bookshelves\n"
            "101,Book,2000,Book One,en,Chef A,\"Cooking; Food\",TX,\n"
            "102,Book,2001,Book Two,en,Chef B,\"Cooking; Food\",TX,\n"
        )

        db_path = tmp_path / "test_skip.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        import backend_v2.models as m
        session = TestSession()
        session.add(m.Book(gutenberg_id=101, title="Book One", author="A", language="en"))
        session.commit()
        session.close()

        monkeypatch.setattr("backend_v2.batch.DATA_DIR", tmp_path)
        monkeypatch.setattr("backend_v2.batch.download_catalog", lambda p: csv_path)
        monkeypatch.setattr("backend_v2.database.SessionLocal", TestSession)
        monkeypatch.setattr("backend_v2.batch.SessionLocal", TestSession)

        from backend_v2.batch import discover_english_cookbooks
        entries = discover_english_cookbooks(max_books=5, language="en", skip_existing=True)
        assert len(entries) == 1
        assert entries[0].id == 102

    def test_extract_books_cost_cutoff(self, tmp_path: Path, monkeypatch):
        from backend_v2.batch import extract_books
        from scraper.catalog import BookEntry

        cache_dir = tmp_path / "texts"
        cache_dir.mkdir()
        (cache_dir / "pg101.txt").write_text("fake content")

        book = BookEntry(id=101, title="Cost Test", authors="A",
                         subjects="Cooking", text_url="", language="en")

        from backend_v2.orchestrator import ExtractionRunSummary
        fake_summary = ExtractionRunSummary(
            run_id=1, book_id=1, source_document_id=1,
            segment_ids=[1], recipe_ids=[1],
            status="completed", request_count=50, cost_estimate_usd=10.0,
        )

        def fake_extraction(**kwargs):
            return fake_summary

        monkeypatch.setattr("backend_v2.batch.run_full_extraction", fake_extraction)

        from extractor.llm_client import FakeProvider, LLMClient
        client = LLMClient(provider=FakeProvider())

        results = extract_books([book], cache_dir, max_total_cost=5.0, llm_client=client)
        assert len(results) == 1
        assert results[0].status == "completed"
