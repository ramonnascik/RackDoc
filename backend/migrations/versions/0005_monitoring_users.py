from alembic import op
import sqlalchemy as sa
revision="0005_monitoring_users"
down_revision="0004_connection_public_qr"
branch_labels=None
depends_on=None
def upgrade():
    op.add_column("devices",sa.Column("ping_latency_ms",sa.Float(),nullable=True))
    op.add_column("devices",sa.Column("last_ping_at",sa.DateTime(),nullable=True))
def downgrade():
    op.drop_column("devices","last_ping_at")
    op.drop_column("devices","ping_latency_ms")
