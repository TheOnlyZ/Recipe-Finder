from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def _make_test_session(tmp_path: Path, name: str):
    from backend_v2.database import Base
    db_path = tmp_path / f"{name}.db"
    engine = create_engine(f"sqlite:///{db_path}", echo=False)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)
    return TestSession, engine


class TestOrchestrator:
    def test_full_extraction_creates_recipes(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()
        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        TestSession, engine = _make_test_session(tmp_path, "full_extract")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        monkeypatch.setattr(orch_mod, "SessionLocal", TestSession)

        text_file = tmp_path / "book.txt"
        text_file.write_text("Some text with a recipe.\n\nIngredients: flour, water.\nInstructions: Mix and bake.\n")

        try:
            from extractor.llm_client import FakeProvider, LLMClient

            provider = FakeProvider(response={
                "type": "recipe",
                "title": "Simple Bread",
                "ingredients": [{"raw_text": "flour", "ingredient_name": "flour"}],
                "instructions": [{"text": "Mix and bake."}],
                "source_start_line": 1,
                "source_end_line": 4,
            })
            llm_client = LLMClient(provider=provider)

            summary = orch_mod.run_full_extraction(
                gutenberg_id=1,
                file_path=text_file,
                title="Test Book",
                author="Test Author",
                llm_client=llm_client,
            )

            assert summary.book_id > 0
            assert summary.source_document_id > 0
            assert summary.run_id > 0
            assert summary.status == "completed"
            assert len(summary.recipe_ids) > 0

            session = TestSession()
            try:
                from backend_v2.models import Book, Recipe
                book = session.query(Book).filter_by(gutenberg_id=1).first()
                assert book is not None
                assert book.title == "Test Book"
                assert book.author == "Test Author"
                recipes = session.query(Recipe).filter_by(extraction_run_id=summary.run_id).all()
                assert len(recipes) > 0
            finally:
                session.close()
        finally:
            engine.dispose()
            monkeypatch.undo()

    def test_auto_creates_book_when_missing(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()
        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        TestSession, engine = _make_test_session(tmp_path, "auto_book")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        monkeypatch.setattr(orch_mod, "SessionLocal", TestSession)

        text_file = tmp_path / "book.txt"
        text_file.write_text("Some book content.\n")

        try:
            from extractor.llm_client import FakeProvider, LLMClient
            provider = FakeProvider()
            llm_client = LLMClient(provider=provider)

            summary = orch_mod.run_full_extraction(
                gutenberg_id=999,
                file_path=text_file,
                title="Auto Created Book",
                author="Unknown",
                llm_client=llm_client,
            )

            assert summary.status == "completed"

            session = TestSession()
            try:
                from backend_v2.models import Book
                book = session.query(Book).filter_by(gutenberg_id=999).first()
                assert book is not None
                assert book.title == "Auto Created Book"
                assert book.author == "Unknown"
            finally:
                session.close()
        finally:
            engine.dispose()
            monkeypatch.undo()

    def test_uses_existing_book(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()
        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        TestSession, engine = _make_test_session(tmp_path, "existing_book")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        monkeypatch.setattr(orch_mod, "SessionLocal", TestSession)

        text_file = tmp_path / "book.txt"
        text_file.write_text("Content.\n")

        session = TestSession()
        try:
            from backend_v2.models import Book
            book = Book(gutenberg_id=42, title="Pre-existing Book", author="Pre Author")
            session.add(book)
            session.commit()
        finally:
            session.close()

        try:
            from extractor.llm_client import FakeProvider, LLMClient
            provider = FakeProvider()
            llm_client = LLMClient(provider=provider)

            summary = orch_mod.run_full_extraction(
                gutenberg_id=42,
                file_path=text_file,
                title="Should Not Create New",
                author="Should Not Create New",
                llm_client=llm_client,
            )

            assert summary.status == "completed"

            session2 = TestSession()
            try:
                books = session2.query(Book).filter_by(gutenberg_id=42).all()
                assert len(books) == 1
                assert books[0].title == "Pre-existing Book"
            finally:
                session2.close()
        finally:
            engine.dispose()
            monkeypatch.undo()

    def test_budget_exceeded_stops_run_early(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setenv("MAX_LLM_REQUESTS_PER_RUN", "1")
        from backend.config import get_settings
        get_settings.cache_clear()

        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        TestSession, engine = _make_test_session(tmp_path, "budget_run")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        monkeypatch.setattr(orch_mod, "SessionLocal", TestSession)

        lines = [f"Line {i} with potential recipe content." for i in range(500)]
        text_file = tmp_path / "book.txt"
        text_file.write_text("\n".join(lines))

        try:
            from extractor.llm_client import FakeProvider, LLMClient
            provider = FakeProvider(response={"type": "not_recipe", "reason": "no_recipe"})
            llm_client = LLMClient(provider=provider)

            summary = orch_mod.run_full_extraction(
                gutenberg_id=10,
                file_path=text_file,
                title="Budget Test Book",
                llm_client=llm_client,
            )

            assert provider.call_count <= 1
            assert summary.request_count <= 1
            assert summary.status == "budget_exceeded"
        finally:
            engine.dispose()
            monkeypatch.undo()
            get_settings.cache_clear()

    def test_continues_on_segment_error(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()
        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        TestSession, engine = _make_test_session(tmp_path, "continue_on_err")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        monkeypatch.setattr(orch_mod, "SessionLocal", TestSession)

        lines = [f"Line {i}." for i in range(500)]
        text_file = tmp_path / "book.txt"
        text_file.write_text("\n".join(lines))

        try:
            from extractor.llm_client import ExtractionResult, LLMClient

            class _FailingProvider:
                def __init__(self):
                    self.call_count = 0

                def complete(self, system_prompt, user_content):
                    self.call_count += 1
                    if self.call_count >= 2:
                        raise RuntimeError("Simulated crash in LLM call")
                    return ExtractionResult(
                        data={"type": "not_recipe", "reason": "fake"},
                        prompt_tokens=10,
                        completion_tokens=5,
                        cost_estimate_usd=0.0,
                    )

            client = LLMClient(provider=_FailingProvider())

            summary = orch_mod.run_full_extraction(
                gutenberg_id=20,
                file_path=text_file,
                title="Continue Test Book",
                llm_client=client,
            )

            assert summary.status == "completed"

            session = TestSession()
            try:
                from backend_v2.models import ExtractionRun, SourceSegment
                run = session.query(ExtractionRun).order_by(ExtractionRun.id.desc()).first()
                assert run is not None
                assert run.status == "completed"

                failed_segs = (
                    session.query(SourceSegment)
                    .filter(
                        SourceSegment.source_document_id == summary.source_document_id,
                        SourceSegment.status == "failed",
                    )
                    .all()
                )
                assert len(failed_segs) > 0
                for seg in failed_segs:
                    assert seg.retry_count > 0
            finally:
                session.close()
        finally:
            engine.dispose()
            monkeypatch.undo()

    def test_file_not_found_raises(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()
        import backend_v2.orchestrator as orch_mod

        with pytest.raises(FileNotFoundError):
            orch_mod.run_full_extraction(
                gutenberg_id=1,
                file_path=tmp_path / "nonexistent.txt",
                title="Missing File",
            )

        monkeypatch.undo()

    def test_idempotent_re_run(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()
        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        TestSession, engine = _make_test_session(tmp_path, "idempotent")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        monkeypatch.setattr(orch_mod, "SessionLocal", TestSession)

        text_file = tmp_path / "book.txt"
        text_file.write_text("Unique book content for idempotent test.\n")

        try:
            from extractor.llm_client import FakeProvider, LLMClient
            provider = FakeProvider(response={
                "type": "recipe",
                "title": "Unique Bread",
                "ingredients": [{"raw_text": "flour", "ingredient_name": "flour"}],
                "instructions": [{"text": "Bake."}],
                "source_start_line": 1,
                "source_end_line": 1,
            })
            llm_client = LLMClient(provider=provider)

            summary1 = orch_mod.run_full_extraction(
                gutenberg_id=77,
                file_path=text_file,
                title="Idempotent Book",
                llm_client=llm_client,
            )

            summary2 = orch_mod.run_full_extraction(
                gutenberg_id=77,
                file_path=text_file,
                title="Idempotent Book",
                llm_client=llm_client,
            )

            assert summary1.book_id == summary2.book_id
            assert summary1.source_document_id == summary2.source_document_id

            session = TestSession()
            try:
                from backend_v2.models import SourceSegment
                segments = session.query(SourceSegment).filter_by(
                    source_document_id=summary1.source_document_id,
                ).all()
                assert len(segments) > 0
            finally:
                session.close()

            assert summary1.status == "completed"
            assert summary2.status == "completed"
        finally:
            engine.dispose()
            monkeypatch.undo()
