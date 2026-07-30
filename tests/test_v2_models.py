import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.database import V2Base
from backend.v2.models import (
    Book,
    ExtractionRun,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    ReviewEvent,
    SegmentExtraction,
    SourceDocument,
    SourceSegment,
)


@pytest.fixture()
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'models.db'}")
    V2Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def make_graph(session):
    book = Book(
        gutenberg_id=123,
        title="Test Cookbook",
        author="Test Author",
        subjects=["Cookery"],
        source_url="https://www.gutenberg.org/ebooks/123",
    )
    source_document = SourceDocument(
        book=book,
        original_local_file="data/texts/pg123.txt",
        source_checksum="source-checksum",
        encoding="utf-8",
        line_count=100,
        processing_status="pending",
    )
    extraction_run = ExtractionRun(
        source_document=source_document,
        provider="fake",
        model="fake-recipe-extractor",
        prompt_version="recipe_extraction_v1",
        schema_version="recipe_extraction_v1",
        source_checksum="source-checksum",
        configuration={},
        configuration_checksum="config-checksum",
        status="created",
    )
    source_segment = SourceSegment(
        source_document=source_document,
        start_line=10,
        end_line=20,
        exact_source_excerpt="10 | Test Recipe\n11 | Mix flour and water.",
        segment_checksum="segment-checksum",
        processing_status="pending",
    )
    SegmentExtraction(
        source_segment=source_segment,
        extraction_run=extraction_run,
        raw_response={"result_type": "recipes"},
        parsed_response={"recipes": []},
        response_status="parsed",
    )
    recipe = Recipe(
        book=book,
        source_document=source_document,
        extraction_run=extraction_run,
        source_segment=source_segment,
        original_title="Test Recipe",
        display_title="Test Recipe",
        source_start_line=10,
        source_end_line=20,
        exact_source_excerpt="Test Recipe\nMix flour and water.",
        confidence=0.9,
        review_status="pending",
        review_flags=[],
        canonical_fingerprint="recipe-fingerprint",
        publication_status="unpublished",
    )
    RecipeIngredient(
        recipe=recipe,
        sequence=1,
        raw_source_text="flour",
        original_ingredient_name="flour",
        normalized_ingredient_name="flour",
        optional=False,
        source_start_line=11,
        source_end_line=11,
    )
    RecipeStep(
        recipe=recipe,
        sequence=1,
        original_step_text="Mix flour and water.",
        source_start_line=11,
        source_end_line=11,
    )
    ReviewEvent(recipe=recipe, flag_type="needs_review", details={}, resolution_status="open")
    session.add(book)
    session.commit()
    return book


def test_v2_metadata_contains_expected_tables(session):
    table_names = set(inspect(session.bind).get_table_names())

    assert table_names == {
        "books",
        "source_documents",
        "extraction_runs",
        "source_segments",
        "segment_extractions",
        "recipes",
        "recipe_ingredients",
        "recipe_steps",
        "review_events",
    }


def test_v2_relationship_graph_persists(session):
    book = make_graph(session)

    stored = session.query(Book).filter_by(gutenberg_id=123).one()

    assert stored.source_documents[0].source_checksum == "source-checksum"
    assert stored.source_documents[0].source_segments[0].segment_checksum == "segment-checksum"
    assert stored.recipes[0].ingredients[0].normalized_ingredient_name == "flour"
    assert stored.recipes[0].steps[0].sequence == 1
    assert stored.recipes[0].review_events[0].flag_type == "needs_review"


def test_uniqueness_constraints_prevent_duplicate_source_documents(session):
    make_graph(session)
    book = session.query(Book).filter_by(gutenberg_id=123).one()

    session.add(
        SourceDocument(
            book=book,
            original_local_file="data/texts/duplicate.txt",
            source_checksum="source-checksum",
            encoding="utf-8",
            line_count=10,
            processing_status="pending",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_uniqueness_constraints_prevent_duplicate_segments(session):
    make_graph(session)
    source_document = session.query(SourceDocument).one()

    session.add(
        SourceSegment(
            source_document=source_document,
            start_line=10,
            end_line=20,
            exact_source_excerpt="duplicate",
            segment_checksum="different-segment-checksum",
            processing_status="pending",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_uniqueness_constraints_prevent_duplicate_recipes(session):
    make_graph(session)
    book = session.query(Book).one()
    source_document = session.query(SourceDocument).one()
    extraction_run = session.query(ExtractionRun).one()
    source_segment = session.query(SourceSegment).one()

    session.add(
        Recipe(
            book=book,
            source_document=source_document,
            extraction_run=extraction_run,
            source_segment=source_segment,
            display_title="Duplicate Test Recipe",
            source_start_line=10,
            source_end_line=20,
            exact_source_excerpt="duplicate",
            review_status="pending",
            review_flags=[],
            canonical_fingerprint="recipe-fingerprint",
            publication_status="unpublished",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_check_constraints_reject_invalid_recipe_confidence(session):
    make_graph(session)
    book = session.query(Book).one()
    source_document = session.query(SourceDocument).one()
    extraction_run = session.query(ExtractionRun).one()
    source_segment = session.query(SourceSegment).one()

    session.add(
        Recipe(
            book=book,
            source_document=source_document,
            extraction_run=extraction_run,
            source_segment=source_segment,
            display_title="Invalid Confidence",
            source_start_line=30,
            source_end_line=40,
            exact_source_excerpt="invalid",
            confidence=1.5,
            review_status="pending",
            review_flags=[],
            canonical_fingerprint="invalid-confidence",
            publication_status="unpublished",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()
