from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def _seed_full_data(session, engine):
    import backend_v2.models  # noqa: F401 — register models on Base.metadata
    from backend_v2.database import Base
    Base.metadata.create_all(engine)
    from backend_v2.models import Book, ExtractionRun, Recipe, RecipeIngredient, RecipeStep, SourceDocument, SourceSegment

    book = Book(gutenberg_id=200, title="Test Cookbook", author="Test Chef", subjects=["cooking"])
    session.add(book)
    session.flush()

    doc = SourceDocument(
        book_id=book.id,
        file_path="/dev/null/test.txt",
        checksum="full_api_doc",
        line_count=100,
        status="ingested",
    )
    session.add(doc)
    session.flush()

    run = ExtractionRun(
        source_document_id=doc.id,
        provider="fake",
        model="fake-model",
        prompt_version="v1",
        schema_version="v1",
        status="completed",
        request_count=3,
        cost_estimate_usd=0.5,
    )
    session.add(run)
    session.flush()

    seg = SourceSegment(
        source_document_id=doc.id,
        start_line=1,
        end_line=50,
        content="Recipe content for full API test.",
        checksum="full_api_seg",
        status="completed",
    )
    session.add(seg)
    session.flush()

    recipe1 = Recipe(
        book_id=book.id,
        source_segment_id=seg.id,
        extraction_run_id=run.id,
        title="Test Recipe One",
        yield_text="4 servings",
        notes="Easy to make",
        raw_source_excerpt="Recipe content.",
        source_start_line=1,
        source_end_line=10,
        confidence=0.95,
        review_status="pending",
    )
    session.add(recipe1)
    session.flush()

    recipe2 = Recipe(
        book_id=book.id,
        source_segment_id=seg.id,
        extraction_run_id=run.id,
        title="Test Recipe Two",
        yield_text="2 servings",
        notes="Quick meal",
        raw_source_excerpt="More recipe content.",
        source_start_line=11,
        source_end_line=20,
        confidence=0.85,
        review_status="approved",
    )
    session.add(recipe2)
    session.flush()

    for i, ing_data in enumerate([
        {"raw_text": "flour, 2 cups", "ingredient_name": "flour", "quantity": "2", "unit": "cups"},
        {"raw_text": "sugar, 1 cup", "ingredient_name": "sugar", "quantity": "1", "unit": "cup"},
    ]):
        session.add(RecipeIngredient(
            recipe_id=recipe1.id,
            sequence=i + 1,
            raw_text=ing_data["raw_text"],
            quantity=ing_data["quantity"],
            unit=ing_data["unit"],
            ingredient_name=ing_data["ingredient_name"],
        ))

    for i, step_text in enumerate(["Mix ingredients.", "Bake at 350."]):
        session.add(RecipeStep(
            recipe_id=recipe1.id,
            sequence=i + 1,
            instruction_text=step_text,
            source_line_start=1 + i * 5,
            source_line_end=5 + i * 5,
        ))

    session.commit()
    return book, doc, run, seg, recipe1, recipe2


class TestBooksAPI:
    def _make_client_and_db(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_books_api.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        return client, engine

    def test_list_books(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/books")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] >= 1
            assert len(data["books"]) >= 1
            book = data["books"][0]
            assert book["title"] == "Test Cookbook"
            assert book["author"] == "Test Chef"
            assert book["recipe_count"] >= 2
        finally:
            engine.dispose()

    def test_list_books_empty(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "empty_books.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.get("/api/v2/books")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 0
            assert data["books"] == []
        finally:
            engine.dispose()

    def test_get_book_found(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/books/1")
            assert resp.status_code == 200
            data = resp.json()
            assert data["gutenberg_id"] == 200
            assert data["recipe_count"] >= 2
            assert len(data["recipes"]) >= 2
        finally:
            engine.dispose()

    def test_get_book_not_found(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/books/9999")
            assert resp.status_code == 404
            assert resp.json()["detail"] == "Book not found"
        finally:
            engine.dispose()

    def test_get_book_recipes(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/books/1/recipes")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] >= 2
            assert len(data["recipes"]) >= 2
            assert data["recipes"][0]["book_title"] == "Test Cookbook"
        finally:
            engine.dispose()

    def test_get_book_recipes_not_found(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/books/9999/recipes")
            assert resp.status_code == 404
        finally:
            engine.dispose()


class TestRecipesAPI:
    def _make_client_and_db(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_recipes_api.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        return client, engine

    def test_list_recipes(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 2
            assert len(data["recipes"]) == 2
        finally:
            engine.dispose()

    def test_list_recipes_filtered_by_status(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes?review_status=approved")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 1
            assert data["recipes"][0]["review_status"] == "approved"
        finally:
            engine.dispose()

    def test_list_recipes_no_match(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes?review_status=rejected")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 0
        finally:
            engine.dispose()

    def test_get_recipe_detail(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/1")
            assert resp.status_code == 200
            data = resp.json()
            assert data["title"] == "Test Recipe One"
            assert data["book_id"] == 1
            assert data["review_status"] == "pending"
            assert len(data["ingredients"]) == 2
            assert data["ingredients"][0]["ingredient_name"] == "flour"
            assert len(data["steps"]) == 2
            assert data["steps"][0]["instruction_text"] == "Mix ingredients."
        finally:
            engine.dispose()

    def test_get_recipe_not_found(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/9999")
            assert resp.status_code == 404
        finally:
            engine.dispose()

    def test_search_recipes_found(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/search?q=one")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] >= 1
            assert any("One" in r["title"] for r in data["recipes"])
        finally:
            engine.dispose()

    def test_search_recipes_empty(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/search?q=zzzznotfound")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 0
        finally:
            engine.dispose()

    def test_search_recipes_no_query(self, tmp_path: Path):
        client, engine = self._make_client_and_db(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/search?q=")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 0
        finally:
            engine.dispose()


class TestExtractionsAPI:
    def test_trigger_extraction_creates_run(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()

        from backend_v2.database import Base

        db_path = tmp_path / "test_extract_api.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod
        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession
        pipeline_mod.SessionLocal = TestSession
        orch_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)

        text_file = tmp_path / "extract_book.txt"
        text_file.write_text("Book content for extraction test.\n")

        try:
            resp = client.post(
                "/api/v2/extractions",
                json={
                    "gutenberg_id": 300,
                    "file_path": str(text_file),
                    "title": "Extraction Test Book",
                    "author": "Extract Author",
                },
            )
            assert resp.status_code == 201
            data = resp.json()
            assert data["run_id"] > 0
            assert data["book_id"] > 0
            assert data["status"] in ("completed", "no_segments")
            assert "segment_count" in data
            assert "recipe_count" in data

            session = TestSession()
            try:
                from backend_v2.models import Book, ExtractionRun

                book = session.query(Book).filter_by(gutenberg_id=300).first()
                assert book is not None
                assert book.title == "Extraction Test Book"

                run = session.query(ExtractionRun).filter_by(id=data["run_id"]).first()
                assert run is not None
                assert run.status == data["status"]
            finally:
                session.close()
        finally:
            engine.dispose()
            monkeypatch.undo()

    def test_trigger_extraction_file_not_found(self, tmp_path: Path):
        monkeypatch = pytest.MonkeyPatch()

        from backend_v2.database import Base

        db_path = tmp_path / "test_extract_notfound.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod
        import extractor.pipeline as pipeline_mod
        import backend_v2.orchestrator as orch_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession
        pipeline_mod.SessionLocal = TestSession
        orch_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)

        try:
            resp = client.post(
                "/api/v2/extractions",
                json={
                    "gutenberg_id": 301,
                    "file_path": str(tmp_path / "nonexistent.txt"),
                    "title": "Missing File Book",
                },
            )
            assert resp.status_code == 404
            assert "not found" in resp.json()["detail"].lower()
        finally:
            engine.dispose()
            monkeypatch.undo()

    def test_list_extraction_runs(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_list_runs.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.get("/api/v2/extractions")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] >= 1
            run = data["runs"][0]
            assert run["provider"] == "fake"
            assert run["status"] == "completed"
            assert run["request_count"] >= 0
        finally:
            engine.dispose()

    def test_list_extraction_runs_filtered(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_list_runs_filt.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.get("/api/v2/extractions?status=completed")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] >= 1
        finally:
            engine.dispose()

    def test_get_extraction_run_found(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_get_run.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.get("/api/v2/extractions/1")
            assert resp.status_code == 200
            data = resp.json()
            assert data["id"] == 1
            assert data["status"] == "completed"
            assert data["cost_estimate_usd"] == 0.5
        finally:
            engine.dispose()

    def test_get_extraction_run_not_found(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_get_run_nf.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.get("/api/v2/extractions/9999")
            assert resp.status_code == 404
        finally:
            engine.dispose()


class TestIngredientSearch:
    def test_search_by_ingredients_found(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_ing_search.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post(
                "/api/v2/recipes/search-by-ingredients",
                json={"ingredients": ["flour", "sugar"], "match_all": True, "include_unreviewed": True},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] >= 1
            assert data["results"][0]["match_count"] >= 2
        finally:
            engine.dispose()

    def test_search_by_ingredients_match_any(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_ing_any.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post(
                "/api/v2/recipes/search-by-ingredients",
                json={"ingredients": ["flour", "nonexistent_xyz"], "match_all": False, "include_unreviewed": True},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] >= 1
        finally:
            engine.dispose()

    def test_search_by_ingredients_no_match(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_ing_nomatch.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post(
                "/api/v2/recipes/search-by-ingredients",
                json={"ingredients": ["zzzznotfound"], "match_all": True},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 0
        finally:
            engine.dispose()

    def test_search_excludes_rejected(self, tmp_path: Path):
        from backend_v2.database import Base
        from backend_v2.models import Book, ExtractionRun, Recipe, RecipeIngredient, SourceSegment

        db_path = tmp_path / "test_ing_rejected.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        book = session.query(Book).first()
        seg = session.query(SourceSegment).first()
        run = session.query(ExtractionRun).first()
        rej = Recipe(
            book_id=book.id, source_segment_id=seg.id, extraction_run_id=run.id,
            title="Rejected Bread", review_status="rejected",
            raw_source_excerpt="rejected", source_start_line=1, source_end_line=2,
        )
        session.add(rej)
        session.flush()
        session.add(RecipeIngredient(
            recipe_id=rej.id, sequence=1, raw_text="flour", ingredient_name="flour",
        ))
        session.commit()
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post(
                "/api/v2/recipes/search-by-ingredients",
                json={"ingredients": ["flour"], "match_all": True, "include_unreviewed": True},
            )
            assert resp.status_code == 200
            data = resp.json()
            for r in data["results"]:
                assert r["recipe"]["review_status"] != "rejected"
        finally:
            engine.dispose()

    def test_search_empty_ingredients(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_ing_empty.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod

        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post(
                "/api/v2/recipes/search-by-ingredients",
                json={"ingredients": [], "match_all": True},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 0
        finally:
            engine.dispose()


class TestBulkReview:
    def test_bulk_approve(self, tmp_path: Path):
        from backend_v2.database import Base
        from backend_v2.models import Book, ExtractionRun, Recipe, SourceSegment

        db_path = tmp_path / "test_bulk_approve.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        book, doc, run, seg, rec1, rec2 = _seed_full_data(session, engine)
        seg2 = session.query(SourceSegment).first()
        rec3 = Recipe(
            book_id=book.id, source_segment_id=seg2.id, extraction_run_id=run.id,
            title="Third Recipe", review_status="pending",
            raw_source_excerpt="third", source_start_line=1, source_end_line=2,
        )
        session.add(rec3)
        session.flush()
        rec3_id = rec3.id
        rec1_id = rec1.id
        session.commit()
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod
        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI
        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post("/api/v2/recipes/bulk-approve", json={"recipe_ids": [rec1_id, rec3_id]})
            assert resp.status_code == 200
            data = resp.json()
            assert data["succeeded"] == 2
            assert data["failed"] == 0

            session2 = TestSession()
            for rid in (rec1_id, rec3_id):
                r = session2.query(Recipe).filter(Recipe.id == rid).first()
                assert r.review_status == "approved"
            session2.close()
        finally:
            engine.dispose()

    def test_bulk_approve_partial(self, tmp_path: Path):
        from backend_v2.database import Base

        db_path = tmp_path / "test_bulk_partial.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        _seed_full_data(session, engine)
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod
        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI
        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post("/api/v2/recipes/bulk-approve", json={"recipe_ids": [1, 99999]})
            assert resp.status_code == 200
            data = resp.json()
            assert data["succeeded"] == 1
            assert data["failed"] >= 1
        finally:
            engine.dispose()

    def test_bulk_reject(self, tmp_path: Path):
        from backend_v2.database import Base
        from backend_v2.models import Recipe

        db_path = tmp_path / "test_bulk_reject.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)
        session = TestSession()
        book, doc, run, seg, rec1, rec2 = _seed_full_data(session, engine)
        rec1_id = rec1.id
        session.close()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod
        db_mod.SessionLocal = TestSession
        api_mod.SessionLocal = TestSession

        from fastapi import FastAPI
        app = FastAPI()
        app.include_router(api_mod.router)
        client = TestClient(app)
        try:
            resp = client.post("/api/v2/recipes/bulk-reject", json={"recipe_ids": [rec1_id], "reason": "Test reason"})
            assert resp.status_code == 200
            data = resp.json()
            assert data["succeeded"] == 1
            assert data["failed"] == 0

            session2 = TestSession()
            r = session2.query(Recipe).filter(Recipe.id == rec1_id).first()
            assert r.review_status == "rejected"
            session2.close()
        finally:
            engine.dispose()
