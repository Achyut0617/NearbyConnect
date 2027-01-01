"""Add one optional recovery code per account without changing existing logins."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("recovery_hash", sa.String(64), nullable=True))
    op.add_column("users", sa.Column("recovery_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_users_recovery_hash", "users", ["recovery_hash"], unique=True)


def downgrade():
    op.drop_index("ix_users_recovery_hash", table_name="users")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("recovery_expires_at")
        batch.drop_column("recovery_hash")
