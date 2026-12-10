import ipaddress
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.api.deps import get_current_user, require_csrf
from app.models import IPBlock, IPAddress, VLAN, Device, VirtualMachine, AuditLog
router=APIRouter(prefix="/ipam",tags=["IPAM"])
def writer(user):
    if user.role not in ("admin","support"): raise HTTPException(403,"Seu perfil permite somente consulta")
def audit(db,user,action,kind,obj):
    db.add(AuditLog(user_id=user.id,action=action,resource_type=kind,resource_id=str(obj.id)))
def block_data(b):
    net=ipaddress.ip_network(b.cidr)
    total=net.num_addresses-(2 if net.version==4 and net.prefixlen<31 else 0)
    if net.version==6 and net.prefixlen<127: total-=1
    registered=len(b.addresses)
    used=sum(1 for a in b.addresses if a.status=="used" or a.device_id or a.vm_id)
    reserved=sum(1 for a in b.addresses if a.status=="reserved")
    return {"id":b.id,"name":b.name,"cidr":b.cidr,"gateway":b.gateway,"netmask":b.netmask,"description":b.description,"purpose":b.purpose,"total":total,"registered":registered,"used":used,"reserved":reserved,"available":max(0,total-used-reserved),"utilization":round((used+reserved)*100/total,1) if total else 0}
@router.get("/blocks")
def list_blocks(db:Session=Depends(get_db),_=Depends(get_current_user)):
    return [block_data(b) for b in db.query(IPBlock).order_by(IPBlock.cidr).all()]
@router.post("/blocks",status_code=201)
def create_block(data:dict=Body(...),db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    writer(user)
    try: net=ipaddress.ip_network(data["cidr"],strict=False)
    except Exception: raise HTTPException(422,"CIDR inválido")
    if db.query(IPBlock).filter_by(cidr=str(net)).first(): raise HTTPException(409,"Bloco CIDR já cadastrado")
    for existing in db.query(IPBlock).all():
        if ipaddress.ip_network(existing.cidr).version==net.version and ipaddress.ip_network(existing.cidr).overlaps(net):
            raise HTTPException(409,f"O bloco se sobrepõe à rede já cadastrada {existing.cidr}")
    gateway=data.get("gateway","")
    if gateway:
        try:
            if ipaddress.ip_address(gateway) not in net: raise HTTPException(422,"Gateway fora do bloco CIDR")
        except (ValueError,TypeError): raise HTTPException(422,"Gateway inválido")
    b=IPBlock(name=data.get("name",""),cidr=str(net),gateway=data.get("gateway",""),netmask=str(net.netmask),description=data.get("description",""),purpose=data.get("purpose",""))
    db.add(b);db.flush()
    hosts=list(net.hosts()) if net.num_addresses<=65536 else []
    for ip in hosts: db.add(IPAddress(block_id=b.id,address=str(ip)))
    audit(db,user,"create","ip_block",b);db.commit();db.refresh(b);return block_data(b)
@router.get("/addresses")
def list_addresses(block_id:int|None=None,status:str|None=None,db:Session=Depends(get_db),_=Depends(get_current_user)):
    q=db.query(IPAddress)
    if block_id:q=q.filter_by(block_id=block_id)
    if status:q=q.filter_by(status=status)
    return [{"id":a.id,"block_id":a.block_id,"address":a.address,"status":"used" if a.device_id or a.vm_id else a.status,"description":a.description,"device_id":a.device_id,"vm_id":a.vm_id} for a in q.order_by(IPAddress.address).all()]
@router.post("/addresses",status_code=201)
def create_address(data:dict=Body(...),db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    writer(user); block=db.get(IPBlock,data.get("block_id"))
    if not block: raise HTTPException(404,"Bloco não encontrado")
    try: ip=ipaddress.ip_address(data["address"])
    except Exception: raise HTTPException(422,"Endereço IP inválido")
    if ip not in ipaddress.ip_network(block.cidr): raise HTTPException(422,"O endereço não pertence ao bloco selecionado")
    if db.query(IPAddress).filter_by(address=str(ip)).first(): raise HTTPException(409,"Endereço IP já cadastrado em outro bloco ou neste bloco")
    status=data.get("status","available")
    if status not in ("available","reserved"): raise HTTPException(422,"Status deve ser available ou reserved")
    a=IPAddress(block_id=block.id,address=str(ip),status=status,description=data.get("description",""));db.add(a);db.flush();audit(db,user,"create","ip_address",a);db.commit();db.refresh(a);return {"id":a.id,"block_id":a.block_id,"address":a.address,"status":a.status,"description":a.description}
@router.put("/addresses/{oid}")
def update_address(oid:int,data:dict=Body(...),db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    writer(user);a=db.get(IPAddress,oid)
    if not a:raise HTTPException(404,"Endereço não encontrado")
    if a.device_id or a.vm_id:raise HTTPException(409,"Endereço em uso não pode ser alterado")
    if data.get("status") not in ("available","reserved"):raise HTTPException(422,"Status deve ser available ou reserved")
    a.status=data["status"];a.description=data.get("description",a.description);audit(db,user,"update","ip_address",a);db.commit()
    return {"id":a.id,"block_id":a.block_id,"address":a.address,"status":a.status,"description":a.description}
@router.get("/vlans")
def list_vlans(db:Session=Depends(get_db),_=Depends(get_current_user)):
    return [{"id":v.id,"vlan_id":v.vlan_id,"name":v.name,"description":v.description,"block_id":v.block_id} for v in db.query(VLAN).order_by(VLAN.vlan_id).all()]
@router.post("/vlans",status_code=201)
def create_vlan(data:dict=Body(...),db:Session=Depends(get_db),user=Depends(get_current_user),_=Depends(require_csrf)):
    writer(user)
    if int(data["vlan_id"])<1 or int(data["vlan_id"])>4094: raise HTTPException(422,"VLAN deve estar entre 1 e 4094")
    if db.query(VLAN).filter_by(vlan_id=data["vlan_id"]).first():raise HTTPException(409,"VLAN já cadastrada")
    if data.get("block_id") and not db.get(IPBlock,data["block_id"]):raise HTTPException(404,"Bloco IP não encontrado")
    v=VLAN(vlan_id=data["vlan_id"],name=data["name"],description=data.get("description",""),block_id=data.get("block_id"));db.add(v);db.flush();audit(db,user,"create","vlan",v);db.commit();db.refresh(v)
    return {"id":v.id,"vlan_id":v.vlan_id,"name":v.name,"description":v.description,"block_id":v.block_id}
