from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.core.database import get_db
from app.models import Device, DeviceInterface, VirtualMachine, Connection, Rack, Room, Site, AuditLog, Manufacturer, DeviceModel, IPAddress, IPBlock, VLAN, DeviceModelInterface
from app.schemas.inventory import DeviceIn,DeviceOut,InterfaceIn,InterfaceOut,VMIn,VMOut,ConnectionIn,ConnectionOut
from app.api.deps import get_current_user,require_csrf
from app import ptouch
router=APIRouter(tags=['Inventário'])
def write_user(user):
    if user.role not in ('admin','support'): raise HTTPException(403,'Seu perfil permite somente consulta')
def audit(db,user,action,kind,obj_id): db.add(AuditLog(user_id=user.id,action=action,resource_type=kind,resource_id=str(obj_id)))
def unique_name(db,model,name,exclude=None):
    q=db.query(model).filter(model.name==name)
    if exclude is not None:q=q.filter(model.id!=exclude)
    if q.first(): raise HTTPException(409,'Já existe um registro com esse nome')
def validate_catalog_refs(db,data):
    if data.manufacturer_id:
        manufacturer=db.get(Manufacturer,data.manufacturer_id)
        if not manufacturer: raise HTTPException(404,'Fabricante não encontrado')
        data.manufacturer=manufacturer.name
    if data.model_id:
        model=db.get(DeviceModel,data.model_id)
        if not model: raise HTTPException(404,'Modelo não encontrado')
        if data.manufacturer_id and model.manufacturer_id != data.manufacturer_id: raise HTTPException(422,'O modelo não pertence ao fabricante selecionado')
        data.manufacturer_id=model.manufacturer_id
        data.manufacturer=db.get(Manufacturer,model.manufacturer_id).name
        data.model=model.name
        data.device_type=model.category
        data.size_u=model.height_u
        if not data.power_w: data.power_w=model.power_w

def validate_rack_position(db,data,exclude=None):
    if data.rack_id is None:
        if data.u_position is not None: raise HTTPException(422,'Informe um rack para definir a posição U')
        return
    rack=db.get(Rack,data.rack_id)
    if not rack: raise HTTPException(404,'Rack não encontrado')
    if data.u_position is None: raise HTTPException(422,'Informe a posição inicial em U')
    end=data.u_position+data.size_u-1
    if end>rack.height_u: raise HTTPException(422,f'O equipamento ultrapassa a altura do rack ({rack.height_u}U)')
    q=db.query(Device).filter(Device.rack_id==data.rack_id,Device.id!=exclude if exclude else True)
    for other in q.all():
        if other.u_position is None: continue
        other_end=other.u_position+other.size_u-1
        if data.u_position<=other_end and end>=other.u_position: raise HTTPException(409,f'Sobreposição com {other.name} (U{other.u_position}–U{other_end})')


def apply_ip_assignment(db,obj,data,owner_type):
    ip_id=data.get("ip_address_id")
    old_id=getattr(obj,"ip_address_id",None) if obj is not None else None
    if old_id and old_id != ip_id:
        old=db.get(IPAddress,old_id)
        if old:
            if owner_type=="device": old.device_id=None
            else: old.vm_id=None
            if old.status=="used": old.status="available"
            if not ip_id:
                if owner_type=="device": data["management_ip"]=""
                else: data["ip_address"]=""
    if ip_id:
        addr=db.get(IPAddress,ip_id)
        if not addr: raise HTTPException(404,"Endereço IP não encontrado")
        if addr.status=="reserved": raise HTTPException(409,"O endereço IP está reservado")
        if (addr.device_id and not (owner_type=="device" and obj and addr.device_id==obj.id)) or (addr.vm_id and not (owner_type=="vm" and obj and addr.vm_id==obj.id)):
            raise HTTPException(409,"Este endereço IP já está atribuído a outro dispositivo")
        if data.get("ip_block_id") and int(data["ip_block_id"])!=addr.block_id: raise HTTPException(422,"O IP não pertence ao bloco selecionado")
        addr.status="used"
        if owner_type=="device": addr.device_id=obj.id if obj else None
        else: addr.vm_id=obj.id if obj else None
        data["ip_block_id"]=addr.block_id
        if owner_type=="device": data["management_ip"]=addr.address
        else: data["ip_address"]=addr.address
    vlan_id=data.get("vlan_id")
    if vlan_id and not db.get(VLAN,vlan_id): raise HTTPException(404,"VLAN não encontrada")
    return data

@router.get('/devices',response_model=list[DeviceOut])
def devices(db:Session=Depends(get_db),user=Depends(get_current_user)): return db.query(Device).order_by(Device.name).all()
@router.post('/devices',response_model=DeviceOut,status_code=201)
def create_device(data:DeviceIn,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);unique_name(db,Device,data.name);validate_catalog_refs(db,data);validate_rack_position(db,data)
    payload=data.model_dump(); ipid=payload.get("ip_address_id")
    obj=Device(**payload);db.add(obj);db.flush()
    apply_ip_assignment(db,obj,payload,"device")
    obj.ip_address_id=ipid;obj.management_ip=payload.get("management_ip","");obj.ip_block_id=payload.get("ip_block_id");obj.vlan_id=payload.get("vlan_id")
    if obj.model_id:
        for t in db.query(DeviceModelInterface).filter_by(model_id=obj.model_id).all():
            if not db.query(DeviceInterface).filter_by(device_id=obj.id,name=t.name).first():
                db.add(DeviceInterface(device_id=obj.id,name=t.name,interface_type=t.interface_type,description=t.description,parameters_json=t.parameters_json))
    audit(db,user,'create','device',obj.id);db.commit();db.refresh(obj);return obj
@router.put('/devices/{oid}',response_model=DeviceOut)
def update_device(oid:int,data:DeviceIn,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);obj=db.get(Device,oid)
    if not obj:raise HTTPException(404,'Equipamento não encontrado')
    unique_name(db,Device,data.name,oid);validate_catalog_refs(db,data);validate_rack_position(db,data,oid)
    payload=data.model_dump();apply_ip_assignment(db,obj,payload,"device")
    for k,v in payload.items():setattr(obj,k,v)
    if obj.model_id:
        for t in db.query(DeviceModelInterface).filter_by(model_id=obj.model_id).all():
            if not db.query(DeviceInterface).filter_by(device_id=obj.id,name=t.name).first():
                db.add(DeviceInterface(device_id=obj.id,name=t.name,interface_type=t.interface_type,description=t.description,parameters_json=t.parameters_json))
    audit(db,user,'update','device',oid);db.commit();db.refresh(obj);return obj
@router.post('/devices/{oid}/duplicate',response_model=DeviceOut,status_code=201)
def duplicate_device(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);src=db.get(Device,oid)
    if not src:raise HTTPException(404,'Equipamento não encontrado')
    base=src.name+'-COPIA';name=base;n=2
    while db.query(Device).filter_by(name=name).first():name=f'{base}-{n}';n+=1
    data={c.name:getattr(src,c.name) for c in Device.__table__.columns if c.name not in ('id','name','ip_address_id','ip_block_id','vlan_id')};data.update(name=name,rack_id=None,u_position=None,ip_address_id=None,ip_block_id=None,vlan_id=None)
    obj=Device(**data);db.add(obj);db.flush()
    for i in src.interfaces:db.add(DeviceInterface(device_id=obj.id,name=i.name,interface_type=i.interface_type,mac_address='',description=i.description))
    audit(db,user,'duplicate_unplaced','device',obj.id);db.commit();db.refresh(obj);return obj
@router.delete('/devices/{oid}',status_code=204)
def delete_device(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);obj=db.get(Device,oid)
    if not obj:raise HTTPException(404,'Equipamento não encontrado')
    if any(db.query(Connection).filter(or_(Connection.source_interface_id==i.id,Connection.destination_interface_id==i.id)).first() for i in obj.interfaces): raise HTTPException(409,'Remova as conexões do equipamento antes de excluí-lo')
    if obj.ip_address_id:
        addr=db.get(IPAddress,obj.ip_address_id)
        if addr: addr.device_id=None; addr.status='available'
    audit(db,user,'delete','device',oid);db.delete(obj);db.commit()

import re as _re
def natural_key(name):
    return [int(t) if t.isdigit() else t.lower() for t in _re.split(r'(\d+)',name or '')]
@router.get('/interfaces',response_model=list[InterfaceOut])
def all_interfaces(db:Session=Depends(get_db),user=Depends(get_current_user)):
    return sorted(db.query(DeviceInterface).all(),key=lambda i:(i.device_id,natural_key(i.name)))
@router.get('/devices/{oid}/interfaces',response_model=list[InterfaceOut])
def interfaces(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user)):
    if not db.get(Device,oid):raise HTTPException(404,'Equipamento não encontrado')
    return sorted(db.query(DeviceInterface).filter_by(device_id=oid).all(),key=lambda i:natural_key(i.name))
@router.put('/interfaces/{oid}',response_model=InterfaceOut)
def update_interface(oid:int,data:InterfaceIn,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);obj=db.get(DeviceInterface,oid)
    if not obj:raise HTTPException(404,'Interface não encontrada')
    if db.query(DeviceInterface).filter(DeviceInterface.device_id==obj.device_id,DeviceInterface.name==data.name,DeviceInterface.id!=oid).first():raise HTTPException(409,'Essa interface já existe')
    for k,v in data.model_dump().items():setattr(obj,k,v)
    audit(db,user,'update','interface',oid);db.commit();db.refresh(obj);return obj

@router.get('/vms',response_model=list[VMOut])
def vms(db:Session=Depends(get_db),user=Depends(get_current_user)):return db.query(VirtualMachine).order_by(VirtualMachine.name).all()
@router.post('/vms',response_model=VMOut,status_code=201)
def create_vm(data:VMIn,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);unique_name(db,VirtualMachine,data.name)
    if data.host_device_id and not db.get(Device,data.host_device_id):raise HTTPException(404,'Host físico não encontrado')
    payload=data.model_dump(); ipid=payload.get("ip_address_id")
    obj=VirtualMachine(**payload);db.add(obj);db.flush()
    apply_ip_assignment(db,obj,payload,"vm")
    obj.ip_address_id=ipid;obj.ip_address=payload.get("ip_address","");obj.ip_block_id=payload.get("ip_block_id");obj.vlan_id=payload.get("vlan_id")
    audit(db,user,'create','vm',obj.id);db.commit();db.refresh(obj);return obj
@router.put('/vms/{oid}',response_model=VMOut)
def update_vm(oid:int,data:VMIn,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);obj=db.get(VirtualMachine,oid)
    if not obj:raise HTTPException(404,'VM não encontrada')
    unique_name(db,VirtualMachine,data.name,oid)
    if data.host_device_id and not db.get(Device,data.host_device_id):raise HTTPException(404,'Host físico não encontrado')
    payload=data.model_dump();apply_ip_assignment(db,obj,payload,"vm")
    for k,v in payload.items():setattr(obj,k,v)
    audit(db,user,'update','vm',oid);db.commit();db.refresh(obj);return obj
@router.post('/vms/{oid}/duplicate',response_model=VMOut,status_code=201)
def duplicate_vm(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);src=db.get(VirtualMachine,oid)
    if not src:raise HTTPException(404,'VM não encontrada')
    base=src.name+'-COPIA';name=base;n=2
    while db.query(VirtualMachine).filter_by(name=name).first():name=f'{base}-{n}';n+=1
    data={c.name:getattr(src,c.name) for c in VirtualMachine.__table__.columns if c.name not in ('id','name','ip_address_id','ip_block_id','vlan_id')};data.update(ip_address_id=None,ip_block_id=None,vlan_id=None);data['power_state']='stopped'
    obj=VirtualMachine(name=name,**data);db.add(obj);db.flush();audit(db,user,'duplicate','vm',obj.id);db.commit();db.refresh(obj);return obj
@router.delete('/vms/{oid}',status_code=204)
def delete_vm(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);obj=db.get(VirtualMachine,oid)
    if not obj:raise HTTPException(404,'VM não encontrada')
    if obj.ip_address_id:
        addr=db.get(IPAddress,obj.ip_address_id)
        if addr: addr.vm_id=None; addr.status='available'
    audit(db,user,'delete','vm',oid);db.delete(obj);db.commit()

def device_location(db,device):
    if not device: return {'site':None,'room':None,'rack':None,'u_position':None,'size_u':None}
    rack=db.get(Rack,device.rack_id) if device.rack_id else None
    room=db.get(Room,rack.room_id) if rack and rack.room_id else None
    site=db.get(Site,room.site_id) if room else None
    legacy_room=(rack.room or None) if rack else None
    return {'site':site.name if site else None,
            'room':room.name if room else legacy_room,
            'rack':rack.name if rack else None,
            'u_position':device.u_position,
            'size_u':device.size_u}

@router.get('/public/connections/{token}')
def public_connection(token:str,db:Session=Depends(get_db)):
    obj=db.query(Connection).filter_by(public_token=token).first()
    if not obj: raise HTTPException(404,'QR Code de conexão não encontrado')
    a=db.get(DeviceInterface,obj.source_interface_id); b=db.get(DeviceInterface,obj.destination_interface_id)
    da=db.get(Device,a.device_id) if a else None; dbb=db.get(Device,b.device_id) if b else None
    path=[{'device':da.name if da else '—','port':a.name if a else '—',**device_location(db,da)},
          {'device':dbb.name if dbb else '—','port':b.name if b else '—',**device_location(db,dbb)}]
    return {'id':obj.id,'label':obj.label,'medium':obj.medium,'notes':obj.notes,'path':path}

@router.get('/connections',response_model=list[ConnectionOut])
def connections(db:Session=Depends(get_db),user=Depends(get_current_user)):return db.query(Connection).order_by(Connection.id.desc()).all()

def _label_origin(request:Request,origin:str)->str:
    if origin:
        try: return ptouch.clean_origin(origin)
        except ValueError as exc: raise HTTPException(400,f'Origem inválida para a etiqueta: {exc}')
    return ptouch.clean_origin(str(request.base_url))

MAX_BATCH_CONNECTIONS=500

def _cables_for_labels(db:Session,objects:list[Connection])->list[dict]:
    """Monta os cabos com 3 consultas no total, sem 4 db.get por conexão."""
    if not objects: return []
    interface_ids={iid for obj in objects for iid in (obj.source_interface_id,obj.destination_interface_id)}
    interfaces={i.id:i for i in db.query(DeviceInterface).filter(DeviceInterface.id.in_(interface_ids)).all()}
    device_ids={i.device_id for i in interfaces.values()}
    devices={d.id:d for d in db.query(Device).filter(Device.id.in_(device_ids)).all()}
    def side(interface_id):
        interface=interfaces.get(interface_id)
        device=devices.get(interface.device_id) if interface else None
        return {'device':device.name if device else '—','port':interface.name if interface else '—'}
    return [{'id':obj.id,'label':obj.label,'medium':obj.medium,'public_token':obj.public_token,
             'source':side(obj.source_interface_id),'destination':side(obj.destination_interface_id)}
            for obj in objects]

def _cable_for_label(db:Session,obj:Connection)->dict:
    return _cables_for_labels(db,[obj])[0]

@router.get('/connections/{oid}/label.lbx')
def connection_label_lbx(oid:int,request:Request,width:float=24,length:float|None=None,size:str='',origin:str='',
                         font:float=5,qr:float=9,
                         db:Session=Depends(get_db),user=Depends(get_current_user)):
    obj=db.get(Connection,oid)
    if not obj: raise HTTPException(404,'Conexão não encontrada')
    cable=_cable_for_label(db,obj)
    tape,length_mm=ptouch.normalize(width,length if length is not None else (size or 45))
    data=ptouch.build_lbx(cable,tape,length_mm,_label_origin(request,origin),font,qr)
    filename=ptouch.label_filename(cable,tape,length_mm)
    return Response(data,media_type='application/octet-stream',
                    headers={'Content-Disposition':f'attachment; filename="{filename}"'})

@router.get('/connections/labels/ptouch-batch.zip')
def connection_labels_ptouch_batch(request:Request,ids:str='',q:str='',width:float=24,length:float|None=None,
                                   size:str='',origin:str='',font:float=5,qr:float=9,
                                   db:Session=Depends(get_db),user=Depends(get_current_user)):
    tape,length_mm=ptouch.normalize(width,length if length is not None else (size or 45))
    query=db.query(Connection)
    wanted={int(x) for x in ids.split(',') if x.strip().isdigit()}
    if wanted: query=query.filter(Connection.id.in_(wanted))
    cables=_cables_for_labels(db,query.order_by(Connection.id).all())
    term=(q or '').strip().lower()
    if term:
        cables=[c for c in cables if term in ' '.join(str(v) for side in ('source','destination')
                for v in (c[side]['device'],c[side]['port'])).lower()
                or term in str(c['label']).lower() or term in str(c['medium']).lower()]
    if not cables: raise HTTPException(404,'Nenhuma conexão encontrada para as etiquetas')
    if len(cables)>MAX_BATCH_CONNECTIONS:
        raise HTTPException(400,f'O lote aceita no máximo {MAX_BATCH_CONNECTIONS} conexões por requisição; refine a busca ou selecione menos cabos')
    data=ptouch.build_batch_zip(cables,tape,length_mm,_label_origin(request,origin),font,qr)
    return Response(data,media_type='application/zip',
                    headers={'Content-Disposition':f'attachment; filename="rackdoc-ptouch-lote-{length_mm:g}x{tape}mm.zip"'})

@router.post('/connections',response_model=ConnectionOut,status_code=201)
def create_connection(data:ConnectionIn,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user)
    for iid in (data.source_interface_id,data.destination_interface_id):
        if not db.get(DeviceInterface,iid):raise HTTPException(404,'Interface de origem ou destino não encontrada')
    if db.query(Connection).filter(or_(Connection.source_interface_id.in_([data.source_interface_id,data.destination_interface_id]),Connection.destination_interface_id.in_([data.source_interface_id,data.destination_interface_id]))).first():raise HTTPException(409,'Uma das portas já está conectada')
    obj=Connection(**data.model_dump());db.add(obj);db.flush();audit(db,user,'create','connection',obj.id);db.commit();db.refresh(obj);return obj
@router.put('/connections/{oid}',response_model=ConnectionOut)
def update_connection(oid:int,data:ConnectionIn,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);obj=db.get(Connection,oid)
    if not obj:raise HTTPException(404,'Conexão não encontrada')
    for iid in (data.source_interface_id,data.destination_interface_id):
        if not db.get(DeviceInterface,iid):raise HTTPException(404,'Interface não encontrada')
    conflict=db.query(Connection).filter(Connection.id!=oid,or_(Connection.source_interface_id.in_([data.source_interface_id,data.destination_interface_id]),Connection.destination_interface_id.in_([data.source_interface_id,data.destination_interface_id]))).first()
    if conflict:raise HTTPException(409,'Uma das portas já está conectada')
    for k,v in data.model_dump().items():setattr(obj,k,v)
    audit(db,user,'update','connection',oid);db.commit();db.refresh(obj);return obj
@router.delete('/connections/{oid}',status_code=204)
def delete_connection(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user),_:None=Depends(require_csrf)):
    write_user(user);obj=db.get(Connection,oid)
    if not obj:raise HTTPException(404,'Conexão não encontrada')
    audit(db,user,'delete','connection',oid);db.delete(obj);db.commit()
