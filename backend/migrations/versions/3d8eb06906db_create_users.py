"""Create users with a unique normalized email and UTC timestamps."""
from alembic import op
import sqlalchemy as sa

revision = "3d8eb06906db"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="Asia/Taipei", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="users_email_key"),
    )


def downgrade():
    op.drop_table("users")
