import asyncio, platform, time, re, ipaddress
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.api.deps import get_current_user, require_csrf
from app.models import Device
router=APIRouter(prefix="/monitoring",tags=["Monitoramento"])
async def ping(ip):
    if not ip:return None
    try: ipaddress.ip_address(ip)
    except ValueError: return None
    args=["ping","-c","1","-W","1",ip] if platform.system()!="Windows" else ["ping","-n","1","-w","1000",ip]
    start=time.perf_counter()
    try:
        proc=await asyncio.create_subprocess_exec(*args,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        output,_=await asyncio.wait_for(proc.communicate(),timeout=2.5)
        if proc.returncode!=0:return None
        match=re.search(rb"time[=<]([0-9.]+)\s*ms",output)
        return float(match.group(1)) if match else round((time.perf_counter()-start)*1000,1)
    except Exception:return None
def result(d):return {"id":d.id,"name":d.name,"ip":d.management_ip,"status":"inactive" if d.administrative_status=="inactive" else d.operational_status,"administrative_status":d.administrative_status,"ping_ms":d.ping_latency_ms,"last_check":d.last_ping_at}
async def check_all(db):
    for d in db.query(Device).all():
        if d.administrative_status=="inactive":
            d.operational_status="inactive";d.ping_latency_ms=None;continue
        if not d.management_ip:
            d.operational_status="unknown";d.ping_latency_ms=None;continue
        latency=await ping(d.management_ip);d.operational_status="online" if latency is not None else "offline";d.ping_latency_ms=latency;d.last_ping_at=datetime.utcnow()
    db.commit()
@router.get("/devices")
def devices(db:Session=Depends(get_db),user=Depends(get_current_user)):
    return [result(d) for d in db.query(Device).order_by(Device.name).all()]
@router.post("/check")
async def check(db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    if user.role not in ("admin","support"):raise HTTPException(403,"Acesso negado")
    await check_all(db);return [result(d) for d in db.query(Device).order_by(Device.name).all()]
