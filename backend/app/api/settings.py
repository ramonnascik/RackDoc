from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.api.deps import get_current_user, require_csrf
from app.models import Setting, AuditLog

router = APIRouter(tags=["Configurações"])

class SettingsIn(BaseModel):
    site_name: str = Field(default="RackDoc", max_length=120)
    organization: str = Field(default="", max_length=160)
    timezone: str = Field(default="America/Sao_Paulo", max_length=80)
    support_email: str = Field(default="", max_length=255)
    default_location: str = Field(default="", max_length=160)
    topology_animation: bool = True

@router.get("/settings")
def get_settings(db: Session = Depends(get_db), user=Depends(get_current_user)):
    values = {x.key:x.value for x in db.query(Setting).all()}
    defaults = SettingsIn().model_dump()
    for key, value in values.items():
        if key in defaults:
            if key == "topology_animation": defaults[key] = value.lower() == "true"
            else: defaults[key] = value
    return defaults

@router.put("/settings")
def put_settings(data: SettingsIn, db: Session = Depends(get_db), user=Depends(get_current_user), _=Depends(require_csrf)):
    if user.role != "admin": raise HTTPException(403, "Somente administradores podem alterar as configurações")
    for key, value in data.model_dump().items():
        row = db.query(Setting).filter_by(key=key).first()
        encoded = str(value).lower() if isinstance(value, bool) else str(value)
        if row: row.value = encoded
        else: db.add(Setting(key=key, value=encoded))
    db.add(AuditLog(user_id=user.id, action="update", resource_type="settings", resource_id="global"))
    db.commit()
    return data.model_dump()
