"""Compatibility marker for databases previously stamped at 0002_change_items.

This revision is intentionally a no-op compatibility marker for databases that
already recorded the legacy change_items migration. Fresh installations build
the frozen base schema in 0001_initial and apply later changes in their own revisions.
"""
revision = "0002_change_items"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    pass

def downgrade():
    pass
