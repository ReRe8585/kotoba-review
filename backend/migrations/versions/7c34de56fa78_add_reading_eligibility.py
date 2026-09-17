"""Record reading eligibility without inferring historical word contents."""
from alembic import op
import sqlalchemy as sa

revision = "7c34de56fa78"
down_revision = "6b23cd45ef67"
branch_labels = None
depends_on = None


def upgrade():
    # No default or backfill: all pre-existing history keeps unknown eligibility.
    op.add_column("review_history", sa.Column("reading_eligible", sa.Boolean(), nullable=True))
    op.create_check_constraint(
        "ck_review_history_reading_eligibility", "review_history",
        "reading_eligible IS NULL OR "
        "(reading_eligible = true AND reading_recalled IS NOT NULL) OR "
        "(reading_eligible = false AND reading_recalled IS NULL)",
    )


def downgrade():
    op.drop_constraint("ck_review_history_reading_eligibility", "review_history", type_="check")
    op.drop_column("review_history", "reading_eligible")
