"""Add minimal review schedule and recall history."""
from alembic import op
import sqlalchemy as sa

revision = "6b23cd45ef67"
down_revision = "4a12bc34de56"
branch_labels = None
depends_on = None


def upgrade():
    # PostgreSQL supplies defaults to existing words without deleting their data.
    op.add_column("words", sa.Column("review_stage", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("words", sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column("words", sa.Column("last_reviewed_at", sa.DateTime(timezone=True)))
    op.create_check_constraint("ck_words_review_stage", "words", "review_stage BETWEEN 0 AND 6")
    op.create_index("ix_words_user_due", "words", ["user_id", "next_review_at", "id"],
                    postgresql_where=sa.text("archived_at IS NULL"))
    op.create_table(
        "review_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("word_id", sa.Integer(), sa.ForeignKey("words.id"), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("meaning_recalled", sa.Boolean(), nullable=False),
        sa.Column("reading_recalled", sa.Boolean(), nullable=True),
    )
    op.create_index("ix_review_history_user_word", "review_history", ["user_id", "word_id"])


def downgrade():
    op.drop_table("review_history")
    op.drop_index("ix_words_user_due", table_name="words")
    op.drop_constraint("ck_words_review_stage", "words", type_="check")
    op.drop_column("words", "last_reviewed_at")
    op.drop_column("words", "next_review_at")
    op.drop_column("words", "review_stage")
