from pydantic import BaseModel, ConfigDict, Field

class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class SiteIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=255)
    description: str = ""
    is_active: bool = True
    photo: str = ""
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
class SiteOut(SiteIn, ORM): id: int

class RoomIn(BaseModel):
    site_id: int
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    floor: str = Field(default="", max_length=40)
class RoomOut(RoomIn, ORM): id: int

class ManufacturerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    website: str = Field(default="", max_length=255)
    support_contact: str = Field(default="", max_length=255)
    notes: str = ""
class ManufacturerOut(ManufacturerIn, ORM): id: int

class DeviceModelIn(BaseModel):
    manufacturer_id: int
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="server", max_length=40)
    height_u: int = Field(default=1, ge=1, le=60)
    power_w: float = Field(default=0, ge=0)
    description: str = ""
class DeviceModelOut(DeviceModelIn, ORM):
    id: int
    specifications_json: str = '{}'
