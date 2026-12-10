from pydantic import BaseModel, ConfigDict, Field, IPvAnyAddress, model_validator
from typing import Optional

class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class DeviceIn(BaseModel):
    name: str = Field(min_length=1,max_length=120)
    device_type: str = Field(default='server',max_length=40)
    manufacturer: str = Field(default='',max_length=100)
    model: str = Field(default='',max_length=120)
    manufacturer_id: Optional[int] = None
    model_id: Optional[int] = None
    rack_id: Optional[int] = None
    u_position: Optional[int] = Field(default=None,ge=1,le=60)
    size_u: int = Field(default=1,ge=1,le=60)
    management_ip: str = Field(default='',max_length=64)
    ip_address_id: Optional[int] = None
    ip_block_id: Optional[int] = None
    vlan_id: Optional[int] = None
    vlan: str = Field(default='',max_length=120)
    power_w: float = Field(default=0,ge=0)
    operational_status: str = Field(default='unknown',max_length=20)
    administrative_status: str = Field(default='active',max_length=20)
    serial_number: str = Field(default='',max_length=120)
    notes: str = ''
class DeviceOut(DeviceIn,ORM): id:int

class InterfaceIn(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    interface_type: str = Field(default='ethernet',max_length=40)
    mac_address: str = Field(default='',max_length=32)
    description: str = Field(default='',max_length=255)
class InterfaceOut(InterfaceIn,ORM):
    id:int
    device_id:int
    parameters_json: str = '{}'

class VMIn(BaseModel):
    name: str = Field(min_length=1,max_length=120)
    host_device_id: Optional[int] = None
    operating_system: str = Field(default='',max_length=120)
    vcpu: int = Field(default=0,ge=0,le=1024)
    ram_gb: float = Field(default=0,ge=0)
    disk_gb: float = Field(default=0,ge=0)
    ip_address: str = Field(default='',max_length=64)
    ip_address_id: Optional[int] = None
    ip_block_id: Optional[int] = None
    vlan_id: Optional[int] = None
    vlan: str = Field(default='',max_length=120)
    purpose: str = Field(default='',max_length=255)
    power_state: str = Field(default='unknown',max_length=20)
class VMOut(VMIn,ORM): id:int

class ConnectionIn(BaseModel):
    source_interface_id:int
    destination_interface_id:int
    medium:str=Field(default='cat6',max_length=30)
    label:str=Field(default='',max_length=255)
    notes:str=''
    @model_validator(mode='after')
    def distinct_ends(self):
        if self.source_interface_id == self.destination_interface_id: raise ValueError('A origem e o destino devem ser diferentes')
        return self
class ConnectionOut(ConnectionIn,ORM): id:int; public_token:str
