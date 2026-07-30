"""create v2 schema

Revision ID: 20260715_0001
Revises:
Create Date: 2026-07-15
"""
from alembic import op
import sqlalchemy as sa


revision = "20260715_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "books",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("gutenberg_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("author", sa.String(length=500), nullable=False),
        sa.Column("subjects", sa.JSON(), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gutenberg_id"),
    )
    op.create_index(op.f("ix_books_gutenberg_id"), "books", ["gutenberg_id"], unique=False)

    op.create_table(
        "source_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column("original_local_file", sa.String(length=1000), nullable=False),
        sa.Column("source_checksum", sa.String(length=128), nullable=False),
        sa.Column("encoding", sa.String(length=100), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column("gutenberg_start_line", sa.Integer(), nullable=True),
        sa.Column("gutenberg_end_line", sa.Integer(), nullable=True),
        sa.Column("acquired_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("processing_status", sa.String(length=50), nullable=False),
        sa.Column("error_info", sa.JSON(), nullable=True),
        sa.CheckConstraint("line_count >= 0", name="ck_source_documents_line_count_nonnegative"),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_checksum"),
    )
    op.create_index(op.f("ix_source_documents_book_id"), "source_documents", ["book_id"], unique=False)
    op.create_index(op.f("ix_source_documents_processing_status"), "source_documents", ["processing_status"], unique=False)

    op.create_table(
        "extraction_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_document_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("prompt_version", sa.String(length=100), nullable=False),
        sa.Column("schema_version", sa.String(length=100), nullable=False),
        sa.Column("source_checksum", sa.String(length=128), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("configuration_checksum", sa.String(length=128), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("error_info", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["source_document_id"], ["source_documents.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_document_id",
            "provider",
            "model",
            "prompt_version",
            "schema_version",
            "source_checksum",
            "configuration_checksum",
            name="uq_extraction_runs_idempotency_key",
        ),
    )
    op.create_index(op.f("ix_extraction_runs_source_checksum"), "extraction_runs", ["source_checksum"], unique=False)
    op.create_index(op.f("ix_extraction_runs_source_document_id"), "extraction_runs", ["source_document_id"], unique=False)
    op.create_index(op.f("ix_extraction_runs_status"), "extraction_runs", ["status"], unique=False)

    op.create_table(
        "source_segments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_document_id", sa.Integer(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("exact_source_excerpt", sa.Text(), nullable=False),
        sa.Column("segment_checksum", sa.String(length=128), nullable=False),
        sa.Column("processing_status", sa.String(length=50), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("attempt_count >= 0", name="ck_source_segments_attempt_count_nonnegative"),
        sa.CheckConstraint("end_line >= start_line", name="ck_source_segments_valid_range"),
        sa.CheckConstraint("start_line > 0", name="ck_source_segments_start_line_positive"),
        sa.ForeignKeyConstraint(["source_document_id"], ["source_documents.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("segment_checksum"),
        sa.UniqueConstraint("source_document_id", "start_line", "end_line", name="uq_source_segments_document_range"),
    )
    op.create_index(op.f("ix_source_segments_processing_status"), "source_segments", ["processing_status"], unique=False)
    op.create_index(op.f("ix_source_segments_source_document_id"), "source_segments", ["source_document_id"], unique=False)

    op.create_table(
        "segment_extractions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_segment_id", sa.Integer(), nullable=False),
        sa.Column("extraction_run_id", sa.Integer(), nullable=False),
        sa.Column("raw_response", sa.JSON(), nullable=True),
        sa.Column("parsed_response", sa.JSON(), nullable=True),
        sa.Column("response_status", sa.String(length=50), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_estimate_usd", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["extraction_run_id"], ["extraction_runs.id"]),
        sa.ForeignKeyConstraint(["source_segment_id"], ["source_segments.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_segment_id", "extraction_run_id", name="uq_segment_extractions_segment_run"),
    )
    op.create_index(op.f("ix_segment_extractions_extraction_run_id"), "segment_extractions", ["extraction_run_id"], unique=False)
    op.create_index(op.f("ix_segment_extractions_response_status"), "segment_extractions", ["response_status"], unique=False)
    op.create_index(op.f("ix_segment_extractions_source_segment_id"), "segment_extractions", ["source_segment_id"], unique=False)

    op.create_table(
        "recipes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column("source_document_id", sa.Integer(), nullable=False),
        sa.Column("extraction_run_id", sa.Integer(), nullable=False),
        sa.Column("source_segment_id", sa.Integer(), nullable=False),
        sa.Column("original_title", sa.String(length=500), nullable=True),
        sa.Column("display_title", sa.String(length=500), nullable=False),
        sa.Column("original_yield", sa.Text(), nullable=True),
        sa.Column("original_notes", sa.Text(), nullable=True),
        sa.Column("source_start_line", sa.Integer(), nullable=False),
        sa.Column("source_end_line", sa.Integer(), nullable=False),
        sa.Column("exact_source_excerpt", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("review_status", sa.String(length=50), nullable=False),
        sa.Column("review_flags", sa.JSON(), nullable=False),
        sa.Column("canonical_fingerprint", sa.String(length=128), nullable=False),
        sa.Column("publication_status", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_recipes_confidence_range"),
        sa.CheckConstraint("source_end_line >= source_start_line", name="ck_recipes_valid_range"),
        sa.CheckConstraint("source_start_line > 0", name="ck_recipes_start_line_positive"),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"]),
        sa.ForeignKeyConstraint(["extraction_run_id"], ["extraction_runs.id"]),
        sa.ForeignKeyConstraint(["source_document_id"], ["source_documents.id"]),
        sa.ForeignKeyConstraint(["source_segment_id"], ["source_segments.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canonical_fingerprint"),
        sa.UniqueConstraint(
            "source_document_id",
            "source_start_line",
            "source_end_line",
            "canonical_fingerprint",
            name="uq_recipes_source_span_fingerprint",
        ),
    )
    op.create_index(op.f("ix_recipes_book_id"), "recipes", ["book_id"], unique=False)
    op.create_index(op.f("ix_recipes_display_title"), "recipes", ["display_title"], unique=False)
    op.create_index(op.f("ix_recipes_extraction_run_id"), "recipes", ["extraction_run_id"], unique=False)
    op.create_index("ix_recipes_public_review", "recipes", ["publication_status", "review_status"], unique=False)
    op.create_index(op.f("ix_recipes_publication_status"), "recipes", ["publication_status"], unique=False)
    op.create_index(op.f("ix_recipes_review_status"), "recipes", ["review_status"], unique=False)
    op.create_index(op.f("ix_recipes_source_document_id"), "recipes", ["source_document_id"], unique=False)
    op.create_index(op.f("ix_recipes_source_segment_id"), "recipes", ["source_segment_id"], unique=False)

    op.create_table(
        "recipe_ingredients",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("raw_source_text", sa.Text(), nullable=False),
        sa.Column("quantity_text", sa.String(length=100), nullable=True),
        sa.Column("unit_text", sa.String(length=100), nullable=True),
        sa.Column("original_ingredient_name", sa.String(length=300), nullable=True),
        sa.Column("normalized_ingredient_name", sa.String(length=300), nullable=True),
        sa.Column("preparation", sa.Text(), nullable=True),
        sa.Column("optional", sa.Boolean(), nullable=False),
        sa.Column("source_start_line", sa.Integer(), nullable=True),
        sa.Column("source_end_line", sa.Integer(), nullable=True),
        sa.CheckConstraint("sequence > 0", name="ck_recipe_ingredients_sequence_positive"),
        sa.CheckConstraint(
            "source_start_line IS NULL OR source_end_line IS NULL OR source_end_line >= source_start_line",
            name="ck_recipe_ingredients_valid_range",
        ),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recipe_id", "sequence", name="uq_recipe_ingredients_recipe_sequence"),
    )
    op.create_index(op.f("ix_recipe_ingredients_normalized_ingredient_name"), "recipe_ingredients", ["normalized_ingredient_name"], unique=False)
    op.create_index(op.f("ix_recipe_ingredients_recipe_id"), "recipe_ingredients", ["recipe_id"], unique=False)

    op.create_table(
        "recipe_steps",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("original_step_text", sa.Text(), nullable=False),
        sa.Column("normalized_text", sa.Text(), nullable=True),
        sa.Column("source_start_line", sa.Integer(), nullable=True),
        sa.Column("source_end_line", sa.Integer(), nullable=True),
        sa.CheckConstraint("sequence > 0", name="ck_recipe_steps_sequence_positive"),
        sa.CheckConstraint(
            "source_start_line IS NULL OR source_end_line IS NULL OR source_end_line >= source_start_line",
            name="ck_recipe_steps_valid_range",
        ),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recipe_id", "sequence", name="uq_recipe_steps_recipe_sequence"),
    )
    op.create_index(op.f("ix_recipe_steps_recipe_id"), "recipe_steps", ["recipe_id"], unique=False)

    op.create_table(
        "review_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=True),
        sa.Column("source_segment_id", sa.Integer(), nullable=True),
        sa.Column("flag_type", sa.String(length=100), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("resolution_status", sa.String(length=50), nullable=False),
        sa.Column("reviewer_action", sa.String(length=100), nullable=True),
        sa.Column("reviewer_id", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("recipe_id IS NOT NULL OR source_segment_id IS NOT NULL", name="ck_review_events_has_subject"),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"]),
        sa.ForeignKeyConstraint(["source_segment_id"], ["source_segments.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_review_events_flag_type"), "review_events", ["flag_type"], unique=False)
    op.create_index(op.f("ix_review_events_recipe_id"), "review_events", ["recipe_id"], unique=False)
    op.create_index(op.f("ix_review_events_resolution_status"), "review_events", ["resolution_status"], unique=False)
    op.create_index(op.f("ix_review_events_source_segment_id"), "review_events", ["source_segment_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_review_events_source_segment_id"), table_name="review_events")
    op.drop_index(op.f("ix_review_events_resolution_status"), table_name="review_events")
    op.drop_index(op.f("ix_review_events_recipe_id"), table_name="review_events")
    op.drop_index(op.f("ix_review_events_flag_type"), table_name="review_events")
    op.drop_table("review_events")
    op.drop_index(op.f("ix_recipe_steps_recipe_id"), table_name="recipe_steps")
    op.drop_table("recipe_steps")
    op.drop_index(op.f("ix_recipe_ingredients_recipe_id"), table_name="recipe_ingredients")
    op.drop_index(op.f("ix_recipe_ingredients_normalized_ingredient_name"), table_name="recipe_ingredients")
    op.drop_table("recipe_ingredients")
    op.drop_index(op.f("ix_recipes_source_segment_id"), table_name="recipes")
    op.drop_index(op.f("ix_recipes_source_document_id"), table_name="recipes")
    op.drop_index(op.f("ix_recipes_review_status"), table_name="recipes")
    op.drop_index(op.f("ix_recipes_publication_status"), table_name="recipes")
    op.drop_index("ix_recipes_public_review", table_name="recipes")
    op.drop_index(op.f("ix_recipes_extraction_run_id"), table_name="recipes")
    op.drop_index(op.f("ix_recipes_display_title"), table_name="recipes")
    op.drop_index(op.f("ix_recipes_book_id"), table_name="recipes")
    op.drop_table("recipes")
    op.drop_index(op.f("ix_segment_extractions_source_segment_id"), table_name="segment_extractions")
    op.drop_index(op.f("ix_segment_extractions_response_status"), table_name="segment_extractions")
    op.drop_index(op.f("ix_segment_extractions_extraction_run_id"), table_name="segment_extractions")
    op.drop_table("segment_extractions")
    op.drop_index(op.f("ix_source_segments_source_document_id"), table_name="source_segments")
    op.drop_index(op.f("ix_source_segments_processing_status"), table_name="source_segments")
    op.drop_table("source_segments")
    op.drop_index(op.f("ix_extraction_runs_status"), table_name="extraction_runs")
    op.drop_index(op.f("ix_extraction_runs_source_document_id"), table_name="extraction_runs")
    op.drop_index(op.f("ix_extraction_runs_source_checksum"), table_name="extraction_runs")
    op.drop_table("extraction_runs")
    op.drop_index(op.f("ix_source_documents_processing_status"), table_name="source_documents")
    op.drop_index(op.f("ix_source_documents_book_id"), table_name="source_documents")
    op.drop_table("source_documents")
    op.drop_index(op.f("ix_books_gutenberg_id"), table_name="books")
    op.drop_table("books")
