from contextlib import asynccontextmanager
import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User, Device
from app.api.monitoring import check_all
from app.api.users import router as users_router
from app.api.monitoring import router as monitoring_router
from app.api.auth import router as auth_router
from app.api.racks import router as racks_router
from app.api.inventory import router as inventory_router
from app.api.infrastructure import router as infrastructure_router
from app.api.settings import router as settings_router
from app.api.bulk import router as bulk_router
from app.api.ipam import router as ipam_router
@asynccontextmanager
async def lifespan(app):
    db=SessionLocal()
    try:
        if db.query(User).count()==0:
            db.add(User(username=settings.bootstrap_admin_username,email=settings.bootstrap_admin_email,password_hash=hash_password(settings.bootstrap_admin_password),role="admin",is_active=True));db.commit()
    finally: db.close()
    async def monitor_loop():
        while True:
            session=SessionLocal()
            try: await check_all(session)
            except Exception: session.rollback()
            finally: session.close()
            await asyncio.sleep(30)
    task=asyncio.create_task(monitor_loop())
    try: yield
    finally:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
app=FastAPI(title=settings.app_name,version="0.8.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=settings.allowed_origins,allow_credentials=True,allow_methods=["GET","POST","PUT","PATCH","DELETE","OPTIONS"],allow_headers=["Content-Type","X-CSRF-Token"])
@app.get("/api/health")
def health(): return {"status":"ok","app":settings.app_name}
app.include_router(auth_router,prefix="/api")
app.include_router(users_router,prefix="/api")
app.include_router(monitoring_router,prefix="/api")
app.include_router(racks_router,prefix="/api")
app.include_router(inventory_router,prefix="/api")
app.include_router(infrastructure_router,prefix="/api")
app.include_router(settings_router,prefix="/api")
app.include_router(bulk_router,prefix="/api")
app.include_router(ipam_router,prefix="/api")
