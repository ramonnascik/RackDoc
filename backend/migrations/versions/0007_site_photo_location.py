"""V8: foto e localização do site

Revision ID: 0007_site_photo_location
Revises: 0006_ipam_yaml_catalog
"""
from alembic import op
import sqlalchemy as sa
revision = "0007_site_photo_location"
down_revision = "0006_ipam_yaml_catalog"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("sites", sa.Column("photo", sa.Text(), nullable=False, server_default=""))
    op.add_column("sites", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("sites", sa.Column("longitude", sa.Float(), nullable=True))

def downgrade():
    op.drop_column("sites", "longitude")
    op.drop_column("sites", "latitude")
    op.drop_column("sites", "photo")
