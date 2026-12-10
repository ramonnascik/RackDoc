from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.security import verify_password,create_token,csrf_token
from app.models import User
from app.api.deps import get_current_user,require_csrf
router=APIRouter(prefix="/auth",tags=["Autenticação"])
class LoginInput(BaseModel):
    username: str=Field(min_length=1,max_length=80)
    password: str=Field(min_length=1,max_length=200)
@router.post("/login")
def login(data:LoginInput,response:Response,db:Session=Depends(get_db)):
    user=db.query(User).filter(User.username==data.username).first()
    if not user or not user.is_active or not verify_password(data.password,user.password_hash): raise HTTPException(401,"Usuário ou senha inválidos")
    token=create_token(user.id); csrf=csrf_token(); age=settings.access_token_minutes*60
    response.set_cookie("rackdoc_session",token,httponly=True,secure=settings.cookie_secure,samesite="strict",max_age=age,path="/")
    response.set_cookie("rackdoc_csrf",csrf,httponly=False,secure=settings.cookie_secure,samesite="strict",max_age=age,path="/")
    return {"id":user.id,"username":user.username,"email":user.email,"role":user.role}
@router.get("/me")
def me(user=Depends(get_current_user)):
    return {"id":user.id,"username":user.username,"email":user.email,"role":user.role}
@router.post("/logout")
def logout(response:Response,_user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    response.delete_cookie("rackdoc_session",path="/");response.delete_cookie("rackdoc_csrf",path="/")
    return {"ok":True}
