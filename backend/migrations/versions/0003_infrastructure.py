from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
revision = "0003_infrastructure"
down_revision = "0002_change_items"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "sites" not in tables:
      op.create_table("sites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("code", sa.String(40), nullable=False, server_default=""),
        sa.Column("address", sa.String(255), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    if "ix_sites_name" not in {i["name"] for i in inspect(bind).get_indexes("sites")}: op.create_index("ix_sites_name", "sites", ["name"], unique=False)
    if "rooms" not in tables:
      op.create_table("rooms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("floor", sa.String(40), nullable=False, server_default=""),
        sa.UniqueConstraint("site_id", "name", name="uq_room_site_name"))
    if "ix_rooms_site_id" not in {i["name"] for i in inspect(bind).get_indexes("rooms")}: op.create_index("ix_rooms_site_id", "rooms", ["site_id"])
    if "manufacturers" not in tables:
      op.create_table("manufacturers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("website", sa.String(255), nullable=False, server_default=""),
        sa.Column("support_contact", sa.String(255), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""))
    if "ix_manufacturers_name" not in {i["name"] for i in inspect(bind).get_indexes("manufacturers")}: op.create_index("ix_manufacturers_name", "manufacturers", ["name"])
    if "device_models" not in tables:
      op.create_table("device_models",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("manufacturer_id", sa.Integer(), sa.ForeignKey("manufacturers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("category", sa.String(40), nullable=False, server_default="server"),
        sa.Column("height_u", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("power_w", sa.Float(), nullable=False, server_default="0"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.UniqueConstraint("manufacturer_id", "name", name="uq_model_manufacturer_name"))
    if "ix_device_models_manufacturer_id" not in {i["name"] for i in inspect(bind).get_indexes("device_models")}: op.create_index("ix_device_models_manufacturer_id", "device_models", ["manufacturer_id"])
    for table, column in (("racks", "room_id"), ("devices", "manufacturer_id"), ("devices", "model_id")):
        if column not in {c["name"] for c in inspect(bind).get_columns(table)}:
            op.add_column(table, sa.Column(column, sa.Integer(), nullable=True))
    fk_specs = [
        ("racks", "fk_racks_room_id_rooms", "rooms", "room_id"),
        ("devices", "fk_devices_manufacturer_id_manufacturers", "manufacturers", "manufacturer_id"),
        ("devices", "fk_devices_model_id_device_models", "device_models", "model_id"),
    ]
    for table, name, target, column in fk_specs:
        existing = inspect(bind).get_foreign_keys(table)
        already = any(f.get("referred_table") == target and f.get("constrained_columns") == [column] for f in existing)
        if not already:
            if bind.dialect.name == "sqlite":
                with op.batch_alter_table(table) as batch:
                    batch.create_foreign_key(name, target, [column], ["id"], ondelete="SET NULL")
            else:
                op.create_foreign_key(name, table, target, [column], ["id"], ondelete="SET NULL")
    for table, name, column in (("racks", "ix_racks_room_id", "room_id"), ("devices", "ix_devices_manufacturer_id", "manufacturer_id"), ("devices", "ix_devices_model_id", "model_id")):
        if name not in {i["name"] for i in inspect(bind).get_indexes(table)}: op.create_index(name, table, [column])

def downgrade():
    op.drop_index("ix_devices_model_id", table_name="devices")
    op.drop_index("ix_devices_manufacturer_id", table_name="devices")
    op.drop_constraint("fk_devices_model_id_device_models", "devices", type_="foreignkey")
    op.drop_constraint("fk_devices_manufacturer_id_manufacturers", "devices", type_="foreignkey")
    op.drop_column("devices", "model_id")
    op.drop_column("devices", "manufacturer_id")
    op.drop_index("ix_racks_room_id", table_name="racks")
    op.drop_constraint("fk_racks_room_id_rooms", "racks", type_="foreignkey")
    op.drop_column("racks", "room_id")
    op.drop_index("ix_device_models_manufacturer_id", table_name="device_models")
    op.drop_table("device_models")
    op.drop_index("ix_manufacturers_name", table_name="manufacturers")
    op.drop_table("manufacturers")
    op.drop_index("ix_rooms_site_id", table_name="rooms")
    op.drop_table("rooms")
    op.drop_index("ix_sites_name", table_name="sites")
    op.drop_table("sites")
