import pytest
from source_processor.processor import clean_gutenberg_text, create_segments, number_lines


def test_clean_gutenberg_text_strips_boilerplate():
    raw = """The Project Gutenberg eBook

*** START OF THE PROJECT GUTENBERG EBOOK SOME BOOK ***
BODY TEXT HERE
*** END OF THE PROJECT GUTENBERG EBOOK SOME BOOK ***
License text."""

    cleaned = clean_gutenberg_text(raw)
    assert "BODY TEXT HERE" in cleaned
    assert "START OF THE PROJECT" not in cleaned
    assert "END OF THE PROJECT" not in cleaned
    assert "License text" not in cleaned


def test_number_lines():
    lines = number_lines("line1\nline2\nline3")
    assert lines == ["line1", "line2", "line3"]


def test_create_segments_defaults():
    lines = [f"line{i}" for i in range(1000)]
    segments = create_segments(lines, size=200, overlap=40)
    assert len(segments) > 0
    assert segments[0]["start_line"] == 1
    assert segments[0]["end_line"] == 200

    assert segments[-1]["end_line"] == 1000
    for seg in segments:
        assert seg["end_line"] >= seg["start_line"]
        assert seg["checksum"]
        assert seg["content"]


def test_segments_overlap():
    lines = [f"line{i}" for i in range(100)]
    segments = create_segments(lines, size=50, overlap=10)
    if len(segments) >= 2:
        assert segments[1]["start_line"] == 41
        assert "line40" in segments[0]["content"]
        assert "line40" in segments[1]["content"]


def _make_test_env(tmp_path, name):
    """Create a fresh SQLite DB at tmp_path and return (session, engine) with
    all v2 tables created. Also returns a sessionmaker factory to inject into
    the pipeline module."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend_v2.database import Base

    db_path = tmp_path / f"{name}.db"
    engine = create_engine(f"sqlite:///{db_path}", echo=False)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)
    return TestSession, engine


class TestPipelineBudgetEnforcement:
    def test_request_budget_exceeded_returns_empty(self, tmp_path):
        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setenv("MAX_LLM_REQUESTS_PER_RUN", "5")
        from backend.config import get_settings
        get_settings.cache_clear()

        import extractor.pipeline as pipeline_mod

        TestSession, engine = _make_test_env(tmp_path, "budget_req")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        session = TestSession()

        try:
            from backend_v2.models import Book, ExtractionRun, SourceDocument, SourceSegment

            book = Book(gutenberg_id=1, title="Test Book")
            session.add(book)
            session.flush()

            doc = SourceDocument(
                book_id=book.id,
                file_path=str(tmp_path / "test.txt"),
                checksum="abc123", line_count=10, status="ingested",
            )
            session.add(doc)
            session.flush()

            seg = SourceSegment(
                source_document_id=doc.id,
                start_line=1, end_line=10,
                content="This is test content for extraction.",
                checksum="seg123", status="pending",
            )
            session.add(seg)
            session.flush()

            run = ExtractionRun(
                source_document_id=doc.id,
                provider="fake", model="fake-model",
                prompt_version="v1", schema_version="v1",
                status="active", request_count=5, cost_estimate_usd=0.0,
            )
            session.add(run)
            session.commit()

            from extractor.llm_client import LLMClient, FakeProvider

            llm_client = LLMClient(provider=FakeProvider())

            result = pipeline_mod.extract_recipes_from_segment(
                seg.id, run.id, llm_client=llm_client,
            )
            assert result == []

            session.refresh(run)
            assert run.status == "budget_exceeded"
        finally:
            session.close()
            engine.dispose()
            monkeypatch.undo()
            get_settings.cache_clear()

    def test_cost_budget_exceeded_returns_empty(self, tmp_path):
        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setenv("MAX_LLM_COST_PER_RUN_USD", "5.0")
        from backend.config import get_settings
        get_settings.cache_clear()

        import extractor.pipeline as pipeline_mod

        TestSession, engine = _make_test_env(tmp_path, "budget_cost")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        session = TestSession()

        try:
            from backend_v2.models import Book, ExtractionRun, SourceDocument, SourceSegment

            book = Book(gutenberg_id=2, title="Cost Test Book")
            session.add(book)
            session.flush()

            doc = SourceDocument(
                book_id=book.id,
                file_path=str(tmp_path / "cost_test.txt"),
                checksum="cost123", line_count=10, status="ingested",
            )
            session.add(doc)
            session.flush()

            seg = SourceSegment(
                source_document_id=doc.id,
                start_line=1, end_line=10,
                content="Some test content.",
                checksum="seg_cost_123", status="pending",
            )
            session.add(seg)
            session.flush()

            run = ExtractionRun(
                source_document_id=doc.id,
                provider="fake", model="fake-model",
                prompt_version="v1", schema_version="v1",
                status="active", request_count=1, cost_estimate_usd=5.0,
            )
            session.add(run)
            session.commit()

            from extractor.llm_client import LLMClient, FakeProvider

            llm_client = LLMClient(provider=FakeProvider())

            result = pipeline_mod.extract_recipes_from_segment(
                seg.id, run.id, llm_client=llm_client,
            )
            assert result == []

            session.refresh(run)
            assert run.status == "budget_exceeded"
        finally:
            session.close()
            engine.dispose()
            monkeypatch.undo()
            get_settings.cache_clear()

    def test_llm_client_tracks_request_count(self, tmp_path):
        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setenv("MAX_LLM_REQUESTS_PER_RUN", "100")
        monkeypatch.setenv("MAX_LLM_COST_PER_RUN_USD", "5.0")
        from backend.config import get_settings
        get_settings.cache_clear()

        import extractor.pipeline as pipeline_mod

        TestSession, engine = _make_test_env(tmp_path, "track")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        session = TestSession()

        try:
            from backend_v2.models import Book, ExtractionRun, SourceDocument, SourceSegment

            book = Book(gutenberg_id=3, title="Track Test Book")
            session.add(book)
            session.flush()

            doc = SourceDocument(
                book_id=book.id,
                file_path=str(tmp_path / "track_test.txt"),
                checksum="track123", line_count=10, status="ingested",
            )
            session.add(doc)
            session.flush()

            seg = SourceSegment(
                source_document_id=doc.id,
                start_line=1, end_line=10,
                content="Content for tracking test.",
                checksum="seg_track_123", status="pending",
            )
            session.add(seg)
            session.flush()

            run = ExtractionRun(
                source_document_id=doc.id,
                provider="fake", model="fake-model",
                prompt_version="v1", schema_version="v1",
                status="active", request_count=0, cost_estimate_usd=0.0,
            )
            session.add(run)
            session.commit()

            from extractor.llm_client import LLMClient, FakeProvider

            provider = FakeProvider(response={"type": "not_recipe"})
            llm_client = LLMClient(provider=provider)

            result = pipeline_mod.extract_recipes_from_segment(
                seg.id, run.id, llm_client=llm_client,
            )
            assert result == []

            session.refresh(run)
            assert run.request_count == 1
            assert run.cost_estimate_usd == 0.0
        finally:
            session.close()
            engine.dispose()
            monkeypatch.undo()
            get_settings.cache_clear()

    def test_extraction_error_sets_segment_failed(self, tmp_path):
        monkeypatch = pytest.MonkeyPatch()
        import extractor.pipeline as pipeline_mod

        TestSession, engine = _make_test_env(tmp_path, "extraction_error")
        monkeypatch.setattr(pipeline_mod, "SessionLocal", TestSession)
        session = TestSession()

        try:
            from backend_v2.models import Book, ExtractionRun, SourceDocument, SourceSegment
            from extractor.llm_client import ExtractionResult, LLMClient

            class _ErrorProvider:
                def complete(self, system_prompt, user_content):
                    return ExtractionResult(
                        data={"type": "error", "message": "LLM call failed"},
                        error="LLM call failed",
                        prompt_tokens=0,
                        completion_tokens=0,
                        cost_estimate_usd=0.0,
                    )

            book = Book(gutenberg_id=4, title="Error Test Book")
            session.add(book)
            session.flush()

            doc = SourceDocument(
                book_id=book.id,
                file_path=str(tmp_path / "err_test.txt"),
                checksum="err123", line_count=10, status="ingested",
            )
            session.add(doc)
            session.flush()

            seg = SourceSegment(
                source_document_id=doc.id,
                start_line=1, end_line=10,
                content="Test content.",
                checksum="seg_err_123", status="pending",
            )
            session.add(seg)
            session.flush()

            run = ExtractionRun(
                source_document_id=doc.id,
                provider="fake", model="fake-model",
                prompt_version="v1", schema_version="v1",
                status="active", request_count=0, cost_estimate_usd=0.0,
            )
            session.add(run)
            session.commit()

            llm_client = LLMClient(provider=_ErrorProvider())

            result = pipeline_mod.extract_recipes_from_segment(
                seg.id, run.id, llm_client=llm_client,
            )
            assert result == []

            session.refresh(seg)
            assert seg.status == "failed"
        finally:
            session.close()
            engine.dispose()
            monkeypatch.undo()
