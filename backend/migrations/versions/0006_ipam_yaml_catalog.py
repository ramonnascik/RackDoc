"""Fase 7: catálogo YAML e IPAM

Revision ID: 0006_ipam_yaml_catalog
Revises: 0005_monitoring_users
"""
from alembic import op
import sqlalchemy as sa
revision = "0006_ipam_yaml_catalog"
down_revision = "0005_monitoring_users"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("device_interfaces", sa.Column("parameters_json", sa.Text(), nullable=False, server_default="{}"))
    op.add_column("device_models", sa.Column("specifications_json", sa.Text(), nullable=False, server_default="{}"))
    op.create_table("device_model_interfaces",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("model_id", sa.Integer(), sa.ForeignKey("device_models.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("interface_type", sa.String(40), nullable=False, server_default="ethernet"),
        sa.Column("description", sa.String(255), nullable=False, server_default=""),
        sa.Column("parameters_json", sa.Text(), nullable=False, server_default="{}"),
        sa.UniqueConstraint("model_id", "name", name="uq_model_interface_name"))
    op.create_index("ix_device_model_interfaces_model_id","device_model_interfaces",["model_id"])
    op.create_table("ip_blocks",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("name",sa.String(120),nullable=False,server_default=""),
        sa.Column("cidr",sa.String(64),nullable=False),sa.Column("gateway",sa.String(64),nullable=False,server_default=""),
        sa.Column("netmask",sa.String(64),nullable=False,server_default=""),sa.Column("description",sa.Text(),nullable=False,server_default=""),
        sa.Column("purpose",sa.String(120),nullable=False,server_default=""))
    op.create_index("ix_ip_blocks_cidr","ip_blocks",["cidr"],unique=True)
    op.create_table("vlans",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("vlan_id",sa.Integer(),nullable=False),
        sa.Column("name",sa.String(120),nullable=False),sa.Column("description",sa.Text(),nullable=False,server_default=""),
        sa.Column("block_id",sa.Integer(),sa.ForeignKey("ip_blocks.id",ondelete="SET NULL")))
    op.create_index("ix_vlans_vlan_id","vlans",["vlan_id"],unique=True)
    op.create_table("ip_addresses",sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("block_id",sa.Integer(),sa.ForeignKey("ip_blocks.id",ondelete="CASCADE"),nullable=False),
        sa.Column("address",sa.String(64),nullable=False),sa.Column("status",sa.String(20),nullable=False,server_default="available"),
        sa.Column("description",sa.String(255),nullable=False,server_default=""),
        sa.Column("device_id",sa.Integer(),sa.ForeignKey("devices.id",ondelete="SET NULL"),unique=True),
        sa.Column("vm_id",sa.Integer(),sa.ForeignKey("virtual_machines.id",ondelete="SET NULL"),unique=True),
        sa.UniqueConstraint("block_id","address",name="uq_ip_block_address"),sa.UniqueConstraint("address",name="uq_ip_address_global"),sa.CheckConstraint("device_id IS NULL OR vm_id IS NULL",name="ck_ip_single_owner"))
    op.create_index("ix_ip_addresses_block_id","ip_addresses",["block_id"])
    op.create_index("ix_ip_addresses_address","ip_addresses",["address"])
    for table in ("devices","virtual_machines"):
        columns=[
            sa.Column("ip_address_id",sa.Integer(),sa.ForeignKey("ip_addresses.id",ondelete="SET NULL",name=f"fk_{table}_ip_address"),nullable=True),
            sa.Column("ip_block_id",sa.Integer(),sa.ForeignKey("ip_blocks.id",ondelete="SET NULL",name=f"fk_{table}_ip_block"),nullable=True),
            sa.Column("vlan_id",sa.Integer(),sa.ForeignKey("vlans.id",ondelete="SET NULL",name=f"fk_{table}_vlan"),nullable=True)]
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table(table) as batch:
                for column in columns: batch.add_column(column)
                batch.create_unique_constraint(f"uq_{table}_ip_address_id",["ip_address_id"])
        else:
            for column in columns: op.add_column(table,column)
            op.create_unique_constraint(f"uq_{table}_ip_address_id",table,["ip_address_id"])

def downgrade():
    op.drop_column("device_interfaces","parameters_json")
    for table in ("devices","virtual_machines"):
        op.drop_column(table,"vlan_id");op.drop_column(table,"ip_block_id");op.drop_column(table,"ip_address_id")
    op.drop_table("ip_addresses");op.drop_index("ix_vlans_vlan_id",table_name="vlans");op.drop_table("vlans")
    op.drop_index("ix_ip_blocks_cidr",table_name="ip_blocks");op.drop_table("ip_blocks")
    op.drop_index("ix_device_model_interfaces_model_id",table_name="device_model_interfaces");op.drop_table("device_model_interfaces")
    op.drop_column("device_models","specifications_json")
