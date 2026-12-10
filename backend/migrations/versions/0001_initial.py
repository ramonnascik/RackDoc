"""Initial RackDoc schema, frozen to the original inventory tables.

Later schema additions belong to their own migrations. Do not use Base.metadata
create_all() here: the ORM metadata evolves over time and would pre-create
columns/tables that later migrations need to add.
"""
from alembic import op
from sqlalchemy import MetaData
from app.core.database import Base
from app import models

revision="0001_initial"
down_revision=None
branch_labels=None
depends_on=None

BASE_TABLES=("users","racks","devices","device_interfaces","virtual_machines",
             "connections","topologies","changes","change_history","settings","audit_logs")
LATER_COLUMNS={
    "racks":{"room_id"},
    "devices":{"manufacturer_id","model_id","ping_latency_ms","last_ping_at","ip_address_id","ip_block_id","vlan_id"},
    "device_interfaces":{"parameters_json"},
    "virtual_machines":{"ip_address_id","ip_block_id","vlan_id"},
    "connections":{"public_token"},
}

def base_metadata():
    metadata=MetaData()
    for name in BASE_TABLES:
        table=Base.metadata.tables[name].to_metadata(metadata)
        for column_name in LATER_COLUMNS.get(name,set()):
            if column_name not in table.c:
                continue
            for index in list(table.indexes):
                if column_name in index.columns.keys():
                    table.indexes.remove(index)
            for constraint in list(table.constraints):
                if column_name in constraint.columns.keys():
                    table.constraints.remove(constraint)
            column=table.c[column_name]
            for foreign_key in list(table.foreign_keys):
                if foreign_key.parent is column:
                    table.foreign_keys.remove(foreign_key)
            table._columns.remove(column)
    return metadata

def upgrade():
    base_metadata().create_all(bind=op.get_bind())

def downgrade():
    base_metadata().drop_all(bind=op.get_bind())
