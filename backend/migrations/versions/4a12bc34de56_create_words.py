"""Create personal words and active-word uniqueness."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "4a12bc34de56"
down_revision = "3d8eb06906db"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "words",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("term", sa.String(100), nullable=False),
        sa.Column("reading", sa.String(200)),
        sa.Column("meaning", sa.String(500), nullable=False),
        sa.Column("part_of_speech", sa.String(30)),
        sa.Column("example", sa.String(800)),
        sa.Column("notes", sa.String(800)),
        sa.Column("source", sa.String(100)),
        sa.Column("jlpt_level", sa.String(2)),
        sa.Column("tags", postgresql.JSONB(), nullable=False),
        sa.Column("normalized_term", sa.Text(), nullable=False),
        sa.Column("normalized_reading", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
    )
    op.create_index("uq_words_active", "words", ["user_id", "normalized_term", "normalized_reading"],
                    unique=True, postgresql_where=sa.text("archived_at IS NULL"))
    op.create_index("ix_words_user_created", "words", ["user_id", "created_at", "id"])


def downgrade():
    op.drop_table("words")
