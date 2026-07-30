import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from backend_v2.database import Base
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


@pytest.fixture
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'backend_v2_test.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def populated_db(session):
    book = Book(gutenberg_id=999, title="Test V2 Cookbook", author="Test")
    session.add(book)
    session.flush()

    doc = SourceDocument(book_id=book.id, file_path="/test.txt", checksum="abc123", line_count=100, status="ingested")
    session.add(doc)
    session.flush()

    run = ExtractionRun(source_document_id=doc.id, provider="openai", model="gpt-4o", prompt_version="v1", schema_version="v1", status="completed")
    session.add(run)
    session.flush()

    seg = SourceSegment(source_document_id=doc.id, start_line=1, end_line=50, content="test content\nwith lines", checksum="seg123", status="completed")
    session.add(seg)
    session.flush()

    recipe = Recipe(book_id=book.id, source_segment_id=seg.id, extraction_run_id=run.id, title="Test Recipe", raw_source_excerpt="test content", source_start_line=1, source_end_line=10, confidence=0.95, review_status="pending")
    session.add(recipe)
    session.flush()

    session.add(RecipeIngredient(recipe_id=recipe.id, sequence=1, raw_text="flour", quantity="2", unit="cups", ingredient_name="flour"))
    session.add(RecipeStep(recipe_id=recipe.id, sequence=1, instruction_text="Mix ingredients.", source_line_start=5, source_line_end=5))
    session.add(ReviewFlag(recipe_id=recipe.id, flag_type="low_confidence", details={"confidence": 0.5}))

    session.commit()
    return session, book, doc, run, seg, recipe


def test_backend_v2_tables_exist(session):
    tables = set(inspect(session.bind).get_table_names())
    assert "books" in tables
    assert "source_documents" in tables
    assert "source_segments" in tables
    assert "extraction_runs" in tables
    assert "recipes" in tables
    assert "recipe_ingredients" in tables
    assert "recipe_steps" in tables
    assert "review_flags" in tables


def test_backend_v2_relationship_graph(populated_db):
    session, book, doc, run, seg, recipe = populated_db

    assert session.query(Book).count() == 1
    assert session.query(SourceDocument).count() == 1
    assert session.query(ExtractionRun).count() == 1
    assert session.query(SourceSegment).count() == 1
    assert session.query(Recipe).count() == 1
    assert session.query(RecipeIngredient).count() == 1
    assert session.query(RecipeStep).count() == 1
    assert session.query(ReviewFlag).count() == 1

    stored = session.query(Recipe).filter_by(id=recipe.id).one()
    assert stored.book.gutenberg_id == 999
    assert len(stored.ingredients) == 1
    assert len(stored.steps) == 1
    assert len(stored.review_flags) == 1
