from pydantic import BaseModel, Field, ConfigDict
class RackCreate(BaseModel):
    name: str = Field(min_length=1,max_length=100)
    room: str = Field(default="",max_length=120)
    room_id: int | None = None
    height_u: int = Field(default=42,ge=1,le=60)
    power_capacity_w: float = Field(default=0,ge=0)
    notes: str = ""
class RackOut(RackCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)
