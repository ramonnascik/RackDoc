from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import hash_password
from app.models import User, AuditLog
from app.api.deps import get_current_user, require_csrf

router=APIRouter(prefix="/users",tags=["Usuários"])
def admin(user):
    if user.role != "admin": raise HTTPException(403,"Somente administradores podem gerenciar usuários")
class UserIn(BaseModel):
    username:str=Field(min_length=3,max_length=80)
    email:str=Field(min_length=3,max_length=255)
    password:str=Field(min_length=8,max_length=200)
    role:str=Field(pattern="^(admin|support)$")
    is_active:bool=True
class UserUpdate(BaseModel):
    password:str|None=Field(default=None,min_length=8,max_length=200)
    username:str=Field(min_length=3,max_length=80)
    email:str=Field(min_length=3,max_length=255)
    role:str=Field(pattern="^(admin|support)$")
    is_active:bool=True
@router.get("")
def list_users(db:Session=Depends(get_db),user=Depends(get_current_user)):
    admin(user);return [{"id":u.id,"username":u.username,"email":u.email,"role":u.role,"is_active":u.is_active,"created_at":u.created_at} for u in db.query(User).order_by(User.username).all()]
@router.post("",status_code=201)
def create_user(data:UserIn,db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    admin(user)
    if db.query(User).filter((User.username==data.username)|(User.email==data.email)).first(): raise HTTPException(409,"Usuário ou e-mail já cadastrado")
    obj=User(username=data.username,email=data.email,password_hash=hash_password(data.password),role=data.role,is_active=data.is_active);db.add(obj);db.flush();db.add(AuditLog(user_id=user.id,action="create",resource_type="user",resource_id=str(obj.id)));db.commit();return {"id":obj.id,"username":obj.username,"email":obj.email,"role":obj.role,"is_active":obj.is_active}
@router.put("/{uid}")
def update_user(uid:int,data:UserUpdate,db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    admin(user);obj=db.get(User,uid)
    if not obj: raise HTTPException(404,"Usuário não encontrado")
    if obj.id==user.id and (not data.is_active or data.role!="admin"): raise HTTPException(400,"Não é permitido remover seu próprio acesso de administrador")
    if db.query(User).filter(((User.username==data.username)|(User.email==data.email)),User.id!=uid).first(): raise HTTPException(409,"Usuário ou e-mail já cadastrado")
    values=data.model_dump(exclude={"password"})
    for k,v in values.items():setattr(obj,k,v)
    if data.password: obj.password_hash=hash_password(data.password)
    db.add(AuditLog(user_id=user.id,action="update",resource_type="user",resource_id=str(uid)));db.commit();return {"id":obj.id,"username":obj.username,"email":obj.email,"role":obj.role,"is_active":obj.is_active}
@router.delete("/{uid}",status_code=204)
def delete_user(uid:int,db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    admin(user);obj=db.get(User,uid)
    if not obj: raise HTTPException(404,"Usuário não encontrado")
    if obj.id==user.id: raise HTTPException(400,"Não é permitido excluir o próprio usuário")
    db.add(AuditLog(user_id=user.id,action="delete",resource_type="user",resource_id=str(uid)));db.delete(obj);db.commit()
