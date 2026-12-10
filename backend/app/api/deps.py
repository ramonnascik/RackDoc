import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.models import User
def get_current_user(request: Request, db: Session=Depends(get_db)):
    token=request.cookies.get("rackdoc_session")
    if not token: raise HTTPException(401,"Não autenticado")
    try: user_id=int(jwt.decode(token,settings.secret_key,algorithms=["HS256"])["sub"])
    except Exception: raise HTTPException(401,"Sessão inválida ou expirada")
    user=db.get(User,user_id)
    if not user or not user.is_active: raise HTTPException(401,"Usuário inativo")
    return user
def require_csrf(request: Request):
    if not request.cookies.get("rackdoc_csrf") or request.cookies.get("rackdoc_csrf") != request.headers.get("x-csrf-token"):
        raise HTTPException(403,"Validação CSRF falhou")
