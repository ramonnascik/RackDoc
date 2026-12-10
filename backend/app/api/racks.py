from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models import Rack,AuditLog,Room
from app.schemas.rack import RackCreate,RackOut
from app.api.deps import get_current_user,require_csrf
router=APIRouter(prefix="/racks",tags=["Racks"])
def write_user(user):
    if user.role not in ("admin","operator"): raise HTTPException(403,"Seu perfil permite somente consulta")
@router.get("",response_model=list[RackOut])
def list_racks(db:Session=Depends(get_db),_user=Depends(get_current_user)):
    return db.query(Rack).order_by(Rack.room,Rack.name).all()
@router.post("",response_model=RackOut,status_code=201)
def create_rack(data:RackCreate,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    write_user(user)
    if data.room_id and not db.get(Room,data.room_id): raise HTTPException(404,"Sala não encontrada")
    if data.room_id: data.room = db.get(Room,data.room_id).name
    if db.query(Rack).filter_by(name=data.name,room=data.room).first(): raise HTTPException(409,"Já existe rack com esse nome nesta sala")
    obj=Rack(**data.model_dump());db.add(obj);db.flush()
    db.add(AuditLog(user_id=user.id,action="create",resource_type="rack",resource_id=str(obj.id)))
    db.commit();db.refresh(obj);return obj
@router.put("/{rack_id}",response_model=RackOut)
def update_rack(rack_id:int,data:RackCreate,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    write_user(user)
    obj=db.get(Rack,rack_id)
    if not obj: raise HTTPException(404,"Rack não encontrado")
    if data.room_id and not db.get(Room,data.room_id): raise HTTPException(404,"Sala não encontrada")
    if data.room_id: data.room = db.get(Room,data.room_id).name
    if db.query(Rack).filter(Rack.name==data.name,Rack.room==data.room,Rack.id!=rack_id).first(): raise HTTPException(409,"Já existe rack com esse nome nesta sala")
    for device in obj.devices:
        if device.u_position is not None and device.u_position + device.size_u - 1 > data.height_u:
            raise HTTPException(409,f"A nova altura deixaria o equipamento {device.name} fora do rack")
    for k,v in data.model_dump().items(): setattr(obj,k,v)
    db.add(AuditLog(user_id=user.id,action="update",resource_type="rack",resource_id=str(obj.id)))
    db.commit();db.refresh(obj);return obj
@router.post("/{rack_id}/duplicate",response_model=RackOut,status_code=201)
def duplicate_rack(rack_id:int,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    write_user(user)
    src=db.get(Rack,rack_id)
    if not src: raise HTTPException(404,"Rack não encontrado")
    base=f"{src.name}-COPIA";name=base;n=2
    while db.query(Rack).filter_by(name=name,room=src.room).first(): name=f"{base}-{n}";n+=1
    # Decisão de projeto: duplicar apenas a estrutura vazia, sem equipamentos.
    obj=Rack(name=name,room=src.room,height_u=src.height_u,power_capacity_w=src.power_capacity_w,notes=src.notes,room_id=src.room_id)
    db.add(obj);db.add(AuditLog(user_id=user.id,action="duplicate_empty_rack",resource_type="rack",resource_id=str(src.id)))
    db.commit();db.refresh(obj);return obj
@router.delete("/{rack_id}",status_code=204)
def delete_rack(rack_id:int,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    write_user(user)
    obj=db.get(Rack,rack_id)
    if not obj: raise HTTPException(404,"Rack não encontrado")
    if obj.devices: raise HTTPException(409,"Remova ou mova os equipamentos antes de excluir este rack")
    db.add(AuditLog(user_id=user.id,action="delete",resource_type="rack",resource_id=str(rack_id)));db.delete(obj);db.commit()
