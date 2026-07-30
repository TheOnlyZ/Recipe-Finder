from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def _seed_test_data(session, engine):
    from backend_v2.models import Book, ExtractionRun, Recipe, ReviewFlag, SourceDocument, SourceSegment

    book = Book(gutenberg_id=100, title="Review Test Book")
    session.add(book)
    session.flush()

    doc = SourceDocument(
        book_id=book.id,
        file_path="/dev/null/test.txt",
        checksum="rev_test_doc",
        line_count=50,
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
    )
    session.add(run)
    session.flush()

    seg = SourceSegment(
        source_document_id=doc.id,
        start_line=1,
        end_line=10,
        content="Test content for review.",
        checksum="rev_test_seg",
        status="completed",
    )
    session.add(seg)
    session.flush()

    recipes = []
    for i in range(3):
        r = Recipe(
            book_id=book.id,
            source_segment_id=seg.id,
            extraction_run_id=run.id,
            title=f"Review Recipe {i+1}",
            yield_text="",
            notes="",
            raw_source_excerpt=f"Recipe {i+1} content.",
            source_start_line=1,
            source_end_line=10,
            confidence=0.9,
            review_status="pending",
        )
        session.add(r)
        session.flush()
        recipes.append(r)

    flag = ReviewFlag(
        recipe_id=recipes[0].id,
        flag_type="missing_unit",
        details={"ingredient": "flour", "note": "no unit specified"},
        resolved=False,
    )
    session.add(flag)
    session.commit()

    return book, doc, run, seg, recipes, flag


class TestReviewService:
    def test_list_recipes_all(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import list_recipes_for_review

        db_path = tmp_path / "test_review.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            _seed_test_data(session, engine)
            recipes, total = list_recipes_for_review(session)
            assert total == 3
            assert len(recipes) == 3
        finally:
            session.close()
            engine.dispose()

    def test_list_recipes_filtered(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import list_recipes_for_review

        db_path = tmp_path / "test_review_filt.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            _seed_test_data(session, engine)
            recipes, total = list_recipes_for_review(session, status="approved")
            assert total == 0
            assert recipes == []
        finally:
            session.close()
            engine.dispose()

    def test_list_recipes_invalid_status(self, tmp_path):
        from backend_v2.services.review import list_recipes_for_review
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base

        db_path = tmp_path / "test_review_inv.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            with pytest.raises(ValueError, match="Invalid review status"):
                list_recipes_for_review(session, status="bogus")
        finally:
            session.close()
            engine.dispose()

    def test_create_flag(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import create_flag, list_recipes_for_review

        db_path = tmp_path / "test_create_flag.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            _, _, _, _, recipes, _ = _seed_test_data(session, engine)
            flag = create_flag(session, recipes[0].id, "duplicate", {"note": "same as recipe 2"})
            assert flag.flag_type == "duplicate"
            assert flag.details == {"note": "same as recipe 2"}
            assert flag.resolved is False

            flags = session.query(type(flag)).filter(type(flag).recipe_id == recipes[0].id).all()
            assert len(flags) == 2
        finally:
            session.close()
            engine.dispose()

    def test_create_flag_nonexistent_recipe(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import create_flag

        db_path = tmp_path / "test_flag_nonexist.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            with pytest.raises(ValueError, match="Recipe 9999 not found"):
                create_flag(session, 9999, "error")
        finally:
            session.close()
            engine.dispose()

    def test_resolve_flag(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import resolve_flag

        db_path = tmp_path / "test_resolve.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            _, _, _, _, _, flag = _seed_test_data(session, engine)
            resolved = resolve_flag(session, flag.id)
            assert resolved is not None
            assert resolved.resolved is True
        finally:
            session.close()
            engine.dispose()

    def test_resolve_flag_nonexistent(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import resolve_flag

        db_path = tmp_path / "test_resolve_nonexist.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            assert resolve_flag(session, 9999) is None
        finally:
            session.close()
            engine.dispose()

    def test_approve_recipe(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import approve_recipe

        db_path = tmp_path / "test_approve.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            _, _, _, _, recipes, _ = _seed_test_data(session, engine)
            approved = approve_recipe(session, recipes[0].id)
            assert approved is not None
            assert approved.review_status == "approved"
        finally:
            session.close()
            engine.dispose()

    def test_reject_recipe_with_reason(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base
        from backend_v2.services.review import reject_recipe

        db_path = tmp_path / "test_reject.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        try:
            _, _, _, _, recipes, _ = _seed_test_data(session, engine)
            rejected = reject_recipe(session, recipes[0].id, reason="Not a real recipe")
            assert rejected is not None
            assert rejected.review_status == "rejected"
            from backend_v2.models import ReviewFlag
            flags = session.query(ReviewFlag).filter(
                ReviewFlag.recipe_id == recipes[0].id,
                ReviewFlag.flag_type == "rejection_reason",
            ).all()
            assert len(flags) >= 1
            assert flags[0].details == {"reason": "Not a real recipe"}
        finally:
            session.close()
            engine.dispose()


class TestReviewAPI:
    def _make_client_and_data(self, tmp_path):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend_v2.database import Base, SessionLocal

        db_path = tmp_path / "test_api.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()

        import backend_v2.database as db_mod
        import backend_v2.api as api_mod
        import backend.main as main_mod

        original_session_local = db_mod.SessionLocal

        def _test_session_local():
            s = sessionmaker(bind=engine)()
            return s

        db_mod.SessionLocal = _test_session_local
        api_mod.SessionLocal = _test_session_local

        from fastapi import FastAPI
        app = FastAPI()
        app.include_router(api_mod.router)

        _seed_test_data(session, engine)
        session.close()

        client = TestClient(app)
        return client, engine

    def test_list_review_recipes(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 3
            assert len(data["recipes"]) == 3
        finally:
            engine.dispose()

    def test_list_review_recipes_filtered(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review?status=pending")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 3
        finally:
            engine.dispose()

    def test_list_review_recipes_empty_status(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review?status=approved")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total"] == 0
        finally:
            engine.dispose()

    def test_get_recipe_review(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review")
            assert resp.status_code == 200
            recipe_id = resp.json()["recipes"][0]["id"]

            resp2 = client.get(f"/api/v2/recipes/{recipe_id}/review")
            assert resp2.status_code == 200
            data = resp2.json()
            assert data["id"] == recipe_id
            assert data["review_status"] == "pending"
            assert len(data["flags"]) == 1
            assert data["flags"][0]["flag_type"] == "missing_unit"
        finally:
            engine.dispose()

    def test_get_recipe_review_not_found(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/9999/review")
            assert resp.status_code == 404
        finally:
            engine.dispose()

    def test_create_flag(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review")
            recipe_id = resp.json()["recipes"][0]["id"]

            resp2 = client.post(
                f"/api/v2/recipes/{recipe_id}/flags",
                json={"flag_type": "bad_title", "details": {"current": "Review Recipe 1"}},
            )
            assert resp2.status_code == 201
            data = resp2.json()
            assert data["flag_type"] == "bad_title"
            assert data["resolved"] is False
        finally:
            engine.dispose()

    def test_create_flag_on_nonexistent(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.post(
                "/api/v2/recipes/9999/flags",
                json={"flag_type": "error"},
            )
            assert resp.status_code == 404
        finally:
            engine.dispose()

    def test_resolve_flag(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review")
            recipe = resp.json()["recipes"][0]
            flag_id = recipe["flags"][0]["id"]
            recipe_id = recipe["id"]

            resp2 = client.patch(f"/api/v2/recipes/{recipe_id}/flags/{flag_id}/resolve")
            assert resp2.status_code == 200
            data = resp2.json()
            assert data["resolved"] is True
            assert data["id"] == flag_id
        finally:
            engine.dispose()

    def test_resolve_flag_nonexistent(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review")
            recipe_id = resp.json()["recipes"][0]["id"]

            resp2 = client.patch(f"/api/v2/recipes/{recipe_id}/flags/9999/resolve")
            assert resp2.status_code == 404
        finally:
            engine.dispose()

    def test_approve_recipe(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review")
            recipe_id = resp.json()["recipes"][0]["id"]

            resp2 = client.post(f"/api/v2/recipes/{recipe_id}/approve")
            assert resp2.status_code == 200
            data = resp2.json()
            assert data["review_status"] == "approved"
        finally:
            engine.dispose()

    def test_approve_nonexistent(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.post("/api/v2/recipes/9999/approve")
            assert resp.status_code == 404
        finally:
            engine.dispose()

    def test_reject_recipe(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.get("/api/v2/recipes/review")
            recipe_id = resp.json()["recipes"][0]["id"]

            resp2 = client.post(
                f"/api/v2/recipes/{recipe_id}/reject",
                json={"action": "reject", "reason": "Not a recipe"},
            )
            assert resp2.status_code == 200
            data = resp2.json()
            assert data["review_status"] == "rejected"
        finally:
            engine.dispose()

    def test_reject_nonexistent(self, tmp_path):
        client, engine = self._make_client_and_data(tmp_path)
        try:
            resp = client.post(
                "/api/v2/recipes/9999/reject",
                json={"action": "reject", "reason": "nope"},
            )
            assert resp.status_code == 404
        finally:
            engine.dispose()
