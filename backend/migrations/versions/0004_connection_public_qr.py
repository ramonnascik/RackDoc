from alembic import op
import sqlalchemy as sa
revision = "0004_connection_public_qr"
down_revision = "0003_infrastructure"
branch_labels = None
depends_on = None
def upgrade():
    op.add_column("connections", sa.Column("public_token", sa.String(length=36), nullable=True))
    op.create_index("ix_connections_public_token", "connections", ["public_token"], unique=True)
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("UPDATE connections SET public_token = gen_random_uuid()::text WHERE public_token IS NULL")
    else:
        rows = bind.execute(sa.text("SELECT id FROM connections WHERE public_token IS NULL")).fetchall()
        for row in rows:
            bind.execute(sa.text("UPDATE connections SET public_token = :token WHERE id = :id"), {"token": str(uuid4()), "id": row.id})
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("connections") as batch:
            batch.alter_column("public_token", nullable=False)
    else:
        op.alter_column("connections", "public_token", nullable=False)
def downgrade():
    op.drop_index("ix_connections_public_token", table_name="connections")
    op.drop_column("connections", "public_token")
