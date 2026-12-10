from datetime import datetime
from uuid import uuid4
from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, Text, Float, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

class User(Base):
    __tablename__="users"
    id: Mapped[int]=mapped_column(primary_key=True)
    username: Mapped[str]=mapped_column(String(80),unique=True,index=True)
    email: Mapped[str]=mapped_column(String(255),unique=True)
    password_hash: Mapped[str]=mapped_column(String(255))
    role: Mapped[str]=mapped_column(String(30),default="viewer")
    is_active: Mapped[bool]=mapped_column(Boolean,default=True)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class Rack(Base):
    __tablename__="racks"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(100),index=True)
    room: Mapped[str]=mapped_column(String(120),default="")
    height_u: Mapped[int]=mapped_column(Integer,default=42)
    power_capacity_w: Mapped[float]=mapped_column(Float,default=0)
    notes: Mapped[str]=mapped_column(Text,default="")
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    devices: Mapped[list["Device"]]=relationship(back_populates="rack",cascade="all, delete-orphan")
    __table_args__=(UniqueConstraint("name","room",name="uq_rack_name_room"),)

class Device(Base):
    __tablename__="devices"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120),unique=True,index=True)
    device_type: Mapped[str]=mapped_column(String(40),default="server")
    manufacturer: Mapped[str]=mapped_column(String(100),default="")
    model: Mapped[str]=mapped_column(String(120),default="")
    rack_id: Mapped[int|None]=mapped_column(ForeignKey("racks.id",ondelete="SET NULL"))
    u_position: Mapped[int|None]=mapped_column(Integer)
    size_u: Mapped[int]=mapped_column(Integer,default=1)
    management_ip: Mapped[str]=mapped_column(String(64),default="")
    vlan: Mapped[str]=mapped_column(String(120),default="")
    power_w: Mapped[float]=mapped_column(Float,default=0)
    operational_status: Mapped[str]=mapped_column(String(20),default="unknown")
    ping_latency_ms: Mapped[float | None]=mapped_column(Float, nullable=True)
    last_ping_at: Mapped[datetime | None]=mapped_column(DateTime, nullable=True)
    administrative_status: Mapped[str]=mapped_column(String(20),default="active")
    serial_number: Mapped[str]=mapped_column(String(120),default="")
    notes: Mapped[str]=mapped_column(Text,default="")
    rack: Mapped[Rack|None]=relationship(back_populates="devices")
    interfaces: Mapped[list["DeviceInterface"]]=relationship(back_populates="device",cascade="all, delete-orphan")

class DeviceInterface(Base):
    __tablename__="device_interfaces"
    id: Mapped[int]=mapped_column(primary_key=True)
    device_id: Mapped[int]=mapped_column(ForeignKey("devices.id",ondelete="CASCADE"),index=True)
    name: Mapped[str]=mapped_column(String(80))
    interface_type: Mapped[str]=mapped_column(String(40),default="ethernet")
    mac_address: Mapped[str]=mapped_column(String(32),default="")
    description: Mapped[str]=mapped_column(String(255),default="")
    parameters_json: Mapped[str]=mapped_column(Text,default="{}")
    device: Mapped[Device]=relationship(back_populates="interfaces")
    __table_args__=(UniqueConstraint("device_id","name",name="uq_device_interface"),)

class VirtualMachine(Base):
    __tablename__="virtual_machines"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120),unique=True,index=True)
    host_device_id: Mapped[int|None]=mapped_column(ForeignKey("devices.id",ondelete="SET NULL"))
    operating_system: Mapped[str]=mapped_column(String(120),default="")
    vcpu: Mapped[int]=mapped_column(Integer,default=0)
    ram_gb: Mapped[float]=mapped_column(Float,default=0)
    disk_gb: Mapped[float]=mapped_column(Float,default=0)
    ip_address: Mapped[str]=mapped_column(String(64),default="")
    vlan: Mapped[str]=mapped_column(String(120),default="")
    purpose: Mapped[str]=mapped_column(String(255),default="")
    power_state: Mapped[str]=mapped_column(String(20),default="unknown")

class Connection(Base):
    __tablename__="connections"
    id: Mapped[int]=mapped_column(primary_key=True)
    public_token: Mapped[str]=mapped_column(String(36), unique=True, index=True, default=lambda: str(uuid4()))
    source_interface_id: Mapped[int]=mapped_column(ForeignKey("device_interfaces.id",ondelete="CASCADE"))
    destination_interface_id: Mapped[int]=mapped_column(ForeignKey("device_interfaces.id",ondelete="CASCADE"))
    medium: Mapped[str]=mapped_column(String(30),default="cat6")
    label: Mapped[str]=mapped_column(String(255),default="")
    notes: Mapped[str]=mapped_column(Text,default="")

class Topology(Base):
    __tablename__="topologies"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120),unique=True)
    description: Mapped[str]=mapped_column(Text,default="")
    layout_json: Mapped[str]=mapped_column(Text,default="{}")

class Change(Base):
    __tablename__="changes"
    id: Mapped[int]=mapped_column(primary_key=True)
    title: Mapped[str]=mapped_column(String(180))
    description: Mapped[str]=mapped_column(Text,default="")
    change_type: Mapped[str]=mapped_column(String(50),default="network")
    status: Mapped[str]=mapped_column(String(30),default="open")
    priority: Mapped[str]=mapped_column(String(20),default="normal")
    assigned_user_id: Mapped[int|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"))
    created_by_id: Mapped[int|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"))
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    due_at: Mapped[datetime|None]=mapped_column(DateTime)
    completed_at: Mapped[datetime|None]=mapped_column(DateTime)

class ChangeHistory(Base):
    __tablename__="change_history"
    id: Mapped[int]=mapped_column(primary_key=True)
    change_id: Mapped[int]=mapped_column(ForeignKey("changes.id",ondelete="CASCADE"),index=True)
    user_id: Mapped[int|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"))
    action: Mapped[str]=mapped_column(String(80))
    details: Mapped[str]=mapped_column(Text,default="")
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class Setting(Base):
    __tablename__="settings"
    id: Mapped[int]=mapped_column(primary_key=True)
    key: Mapped[str]=mapped_column(String(120),unique=True)
    value: Mapped[str]=mapped_column(Text,default="")

class AuditLog(Base):
    __tablename__="audit_logs"
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"))
    action: Mapped[str]=mapped_column(String(100))
    resource_type: Mapped[str]=mapped_column(String(80))
    resource_id: Mapped[str]=mapped_column(String(80),default="")
    details: Mapped[str]=mapped_column(Text,default="")
    created_at: Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class Site(Base):
    __tablename__ = "sites"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    code: Mapped[str] = mapped_column(String(40), default="")
    address: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    photo: Mapped[str] = mapped_column(Text, default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    rooms: Mapped[list["Room"]] = relationship(back_populates="site", cascade="all, delete-orphan")

class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    floor: Mapped[str] = mapped_column(String(40), default="")
    site: Mapped["Site"] = relationship(back_populates="rooms")
    racks: Mapped[list["Rack"]] = relationship(back_populates="room_ref")
    __table_args__ = (UniqueConstraint("site_id", "name", name="uq_room_site_name"),)

class Manufacturer(Base):
    __tablename__ = "manufacturers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    website: Mapped[str] = mapped_column(String(255), default="")
    support_contact: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")

class DeviceModel(Base):
    __tablename__ = "device_models"
    id: Mapped[int] = mapped_column(primary_key=True)
    manufacturer_id: Mapped[int] = mapped_column(ForeignKey("manufacturers.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(40), default="server")
    height_u: Mapped[int] = mapped_column(Integer, default=1)
    power_w: Mapped[float] = mapped_column(Float, default=0)
    description: Mapped[str] = mapped_column(Text, default="")
    specifications_json: Mapped[str] = mapped_column(Text, default="{}")
    manufacturer: Mapped["Manufacturer"] = relationship()
    __table_args__ = (UniqueConstraint("manufacturer_id", "name", name="uq_model_manufacturer_name"),)

# Optional normalized references; legacy text fields remain for compatibility.
Rack.room_id = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True, index=True)
Rack.room_ref = relationship("Room", back_populates="racks")
Device.manufacturer_id = mapped_column(ForeignKey("manufacturers.id", ondelete="SET NULL"), nullable=True, index=True)
Device.model_id = mapped_column(ForeignKey("device_models.id", ondelete="SET NULL"), nullable=True, index=True)
Device.manufacturer_ref = relationship("Manufacturer")
Device.model_ref = relationship("DeviceModel")


class IPBlock(Base):
    __tablename__="ip_blocks"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120),default="")
    cidr: Mapped[str]=mapped_column(String(64),unique=True,index=True)
    gateway: Mapped[str]=mapped_column(String(64),default="")
    netmask: Mapped[str]=mapped_column(String(64),default="")
    description: Mapped[str]=mapped_column(Text,default="")
    purpose: Mapped[str]=mapped_column(String(120),default="")
    addresses: Mapped[list["IPAddress"]]=relationship(back_populates="block",cascade="all, delete-orphan")
class VLAN(Base):
    __tablename__="vlans"
    id: Mapped[int]=mapped_column(primary_key=True)
    vlan_id: Mapped[int]=mapped_column(Integer,unique=True,index=True)
    name: Mapped[str]=mapped_column(String(120))
    description: Mapped[str]=mapped_column(Text,default="")
    block_id: Mapped[int|None]=mapped_column(ForeignKey("ip_blocks.id",ondelete="SET NULL"),nullable=True)
class IPAddress(Base):
    __tablename__="ip_addresses"
    id: Mapped[int]=mapped_column(primary_key=True)
    block_id: Mapped[int]=mapped_column(ForeignKey("ip_blocks.id",ondelete="CASCADE"),index=True)
    address: Mapped[str]=mapped_column(String(64),index=True)
    status: Mapped[str]=mapped_column(String(20),default="available")
    description: Mapped[str]=mapped_column(String(255),default="")
    device_id: Mapped[int|None]=mapped_column(ForeignKey("devices.id",ondelete="SET NULL"),nullable=True,unique=True)
    vm_id: Mapped[int|None]=mapped_column(ForeignKey("virtual_machines.id",ondelete="SET NULL"),nullable=True,unique=True)
    block: Mapped["IPBlock"]=relationship(back_populates="addresses")
    __table_args__=(UniqueConstraint("block_id","address",name="uq_ip_block_address"),UniqueConstraint("address",name="uq_ip_address_global"),CheckConstraint("device_id IS NULL OR vm_id IS NULL",name="ck_ip_single_owner"))
class DeviceModelInterface(Base):
    __tablename__="device_model_interfaces"
    id: Mapped[int]=mapped_column(primary_key=True)
    model_id: Mapped[int]=mapped_column(ForeignKey("device_models.id",ondelete="CASCADE"),index=True)
    name: Mapped[str]=mapped_column(String(80))
    interface_type: Mapped[str]=mapped_column(String(40),default="ethernet")
    description: Mapped[str]=mapped_column(String(255),default="")
    parameters_json: Mapped[str]=mapped_column(Text,default="{}")
    __table_args__=(UniqueConstraint("model_id","name",name="uq_model_interface_name"),)

Device.ip_address_id = mapped_column(ForeignKey("ip_addresses.id", ondelete="SET NULL"), nullable=True, unique=True)
Device.ip_block_id = mapped_column(ForeignKey("ip_blocks.id", ondelete="SET NULL"), nullable=True)
Device.vlan_id = mapped_column(ForeignKey("vlans.id", ondelete="SET NULL"), nullable=True)
VirtualMachine.ip_address_id = mapped_column(ForeignKey("ip_addresses.id", ondelete="SET NULL"), nullable=True, unique=True)
VirtualMachine.ip_block_id = mapped_column(ForeignKey("ip_blocks.id", ondelete="SET NULL"), nullable=True)
VirtualMachine.vlan_id = mapped_column(ForeignKey("vlans.id", ondelete="SET NULL"), nullable=True)
