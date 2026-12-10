import json, yaml
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.api.deps import get_current_user, require_csrf
from pydantic import BaseModel
from app.models import Site, Room, Rack, Manufacturer, DeviceModel, Device, DeviceInterface, Connection, AuditLog, DeviceModelInterface
from app.api.model_sync import sync_model_interfaces, natural_key
from app.schemas.infrastructure import SiteIn, SiteOut, RoomIn, RoomOut, ManufacturerIn, ManufacturerOut, DeviceModelIn, DeviceModelOut

router = APIRouter(prefix="/infrastructure", tags=["Infrastructure"])

def writer(user):
    if user.role not in ("admin", "support"):
        raise HTTPException(403, "Seu perfil permite somente consulta")

def audit(db, user, action, kind, obj):
    db.add(AuditLog(user_id=user.id, action=action, resource_type=kind, resource_id=str(obj.id)))

def crud_routes(path, model, schema, output, kind, order):
    # Routes are declared explicitly below to keep OpenAPI schemas stable.
    pass

@router.get("/sites", response_model=list[SiteOut])
def sites(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return db.query(Site).order_by(Site.name).all()
@router.post("/sites", response_model=SiteOut, status_code=201)
def create_site(data: SiteIn, db: Session = Depends(get_db), user=Depends(get_current_user), _csrf=Depends(require_csrf)):
    writer(user)
    if db.query(Site).filter(Site.name == data.name).first(): raise HTTPException(409, "Já existe um site com esse nome")
    if data.code and db.query(Site).filter(Site.code == data.code).first(): raise HTTPException(409, "Código de site já cadastrado")
    obj=Site(**data.model_dump()); db.add(obj); db.flush(); audit(db,user,"create","site",obj); db.commit(); db.refresh(obj); return obj
@router.get("/sites/{item_id}/overview")
def site_overview(item_id:int,db:Session=Depends(get_db),_=Depends(get_current_user)):
    obj=db.get(Site,item_id)
    if not obj: raise HTTPException(404,"Site não encontrado")
    rooms=[]
    total_racks=0
    for r in sorted(obj.rooms,key=lambda x:x.name):
        racks=sorted(r.racks,key=lambda x:x.name)
        total_racks+=len(racks)
        rooms.append({"id":r.id,"name":r.name,"floor":r.floor,"description":r.description,"rack_count":len(racks),"racks":[{"id":k.id,"name":k.name,"height_u":k.height_u,"device_count":len(k.devices)} for k in racks]})
    return {"site":SiteOut.model_validate(obj).model_dump(),"room_count":len(rooms),"rack_count":total_racks,"rooms":rooms}
@router.put("/sites/{item_id}", response_model=SiteOut)
def update_site(item_id:int,data:SiteIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user); obj=db.get(Site,item_id)
    if not obj: raise HTTPException(404,"Site não encontrado")
    dup=db.query(Site).filter(Site.name==data.name,Site.id!=item_id).first()
    if dup: raise HTTPException(409,"Já existe um site com esse nome")
    if data.code and db.query(Site).filter(Site.code==data.code,Site.id!=item_id).first(): raise HTTPException(409,"Código de site já cadastrado")
    for k,v in data.model_dump().items(): setattr(obj,k,v)
    audit(db,user,"update","site",obj); db.commit(); db.refresh(obj); return obj
@router.delete("/sites/{item_id}",status_code=204)
def delete_site(item_id:int,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user); obj=db.get(Site,item_id)
    if not obj: raise HTTPException(404,"Site não encontrado")
    if obj.rooms: raise HTTPException(409,"Remova as salas do site antes de excluí-lo")
    audit(db,user,"delete","site",obj); db.delete(obj); db.commit()

@router.get("/rooms",response_model=list[RoomOut])
def rooms(db:Session=Depends(get_db),_ = Depends(get_current_user)):
    return db.query(Room).order_by(Room.name).all()
@router.post("/rooms",response_model=RoomOut,status_code=201)
def create_room(data:RoomIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user)
    if not db.get(Site,data.site_id): raise HTTPException(404,"Site não encontrado")
    if db.query(Room).filter_by(site_id=data.site_id,name=data.name).first(): raise HTTPException(409,"Já existe uma sala com esse nome no site")
    obj=Room(**data.model_dump());db.add(obj);db.flush();audit(db,user,"create","room",obj);db.commit();db.refresh(obj);return obj
@router.put("/rooms/{item_id}",response_model=RoomOut)
def update_room(item_id:int,data:RoomIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(Room,item_id)
    if not obj: raise HTTPException(404,"Sala não encontrada")
    if not db.get(Site,data.site_id): raise HTTPException(404,"Site não encontrado")
    if db.query(Room).filter(Room.site_id==data.site_id,Room.name==data.name,Room.id!=item_id).first(): raise HTTPException(409,"Já existe uma sala com esse nome no site")
    for k,v in data.model_dump().items():setattr(obj,k,v)
    audit(db,user,"update","room",obj);db.commit();db.refresh(obj);return obj
@router.delete("/rooms/{item_id}",status_code=204)
def delete_room(item_id:int,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(Room,item_id)
    if not obj: raise HTTPException(404,"Sala não encontrada")
    if obj.racks: raise HTTPException(409,"Mova os racks desta sala antes de excluí-la")
    audit(db,user,"delete","room",obj);db.delete(obj);db.commit()

@router.get("/manufacturers",response_model=list[ManufacturerOut])
def manufacturers(db:Session=Depends(get_db),_=Depends(get_current_user)):
    return db.query(Manufacturer).order_by(Manufacturer.name).all()
@router.post("/manufacturers",response_model=ManufacturerOut,status_code=201)
def create_manufacturer(data:ManufacturerIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user)
    if db.query(Manufacturer).filter_by(name=data.name).first():raise HTTPException(409,"Fabricante já cadastrado")
    obj=Manufacturer(**data.model_dump());db.add(obj);db.flush();audit(db,user,"create","manufacturer",obj);db.commit();db.refresh(obj);return obj
@router.put("/manufacturers/{item_id}",response_model=ManufacturerOut)
def update_manufacturer(item_id:int,data:ManufacturerIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(Manufacturer,item_id)
    if not obj:raise HTTPException(404,"Fabricante não encontrado")
    if db.query(Manufacturer).filter(Manufacturer.name==data.name,Manufacturer.id!=item_id).first():raise HTTPException(409,"Fabricante já cadastrado")
    for k,v in data.model_dump().items():setattr(obj,k,v)
    audit(db,user,"update","manufacturer",obj);db.commit();db.refresh(obj);return obj
@router.delete("/manufacturers/{item_id}",status_code=204)
def delete_manufacturer(item_id:int,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(Manufacturer,item_id)
    if not obj:raise HTTPException(404,"Fabricante não encontrado")
    if db.query(DeviceModel).filter_by(manufacturer_id=item_id).first():raise HTTPException(409,"Exclua ou transfira os modelos deste fabricante primeiro")
    audit(db,user,"delete","manufacturer",obj);db.delete(obj);db.commit()

@router.get("/models",response_model=list[DeviceModelOut])
def models(db:Session=Depends(get_db),_=Depends(get_current_user)):
    return db.query(DeviceModel).order_by(DeviceModel.name).all()
@router.post("/models",response_model=DeviceModelOut,status_code=201)
def create_model(data:DeviceModelIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user)
    if not db.get(Manufacturer,data.manufacturer_id):raise HTTPException(404,"Fabricante não encontrado")
    if db.query(DeviceModel).filter_by(manufacturer_id=data.manufacturer_id,name=data.name).first():raise HTTPException(409,"Modelo já cadastrado para este fabricante")
    obj=DeviceModel(**data.model_dump());db.add(obj);db.flush();audit(db,user,"create","device_model",obj);db.commit();db.refresh(obj);return obj
@router.put("/models/{item_id}",response_model=DeviceModelOut)
def update_model(item_id:int,data:DeviceModelIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(DeviceModel,item_id)
    if not obj:raise HTTPException(404,"Modelo não encontrado")
    if not db.get(Manufacturer,data.manufacturer_id):raise HTTPException(404,"Fabricante não encontrado")
    if db.query(DeviceModel).filter(DeviceModel.manufacturer_id==data.manufacturer_id,DeviceModel.name==data.name,DeviceModel.id!=item_id).first():raise HTTPException(409,"Modelo já cadastrado para este fabricante")
    for k,v in data.model_dump().items():setattr(obj,k,v)
    audit(db,user,"update","device_model",obj);db.commit();db.refresh(obj);return obj
@router.delete("/models/{item_id}",status_code=204)
def delete_model(item_id:int,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(DeviceModel,item_id)
    if not obj:raise HTTPException(404,"Modelo não encontrado")
    if db.query(Device).filter_by(model_id=item_id).first():raise HTTPException(409,"Há equipamentos utilizando este modelo")
    audit(db,user,"delete","device_model",obj);db.delete(obj);db.commit()


@router.post("/models/import-yaml")
def import_model_yaml(data: dict = Body(...), db: Session = Depends(get_db), user=Depends(get_current_user), _csrf=Depends(require_csrf)):
    writer(user)
    raw=data.get("yaml","")
    if not isinstance(raw,str) or not raw.strip(): raise HTTPException(422,"Envie o conteúdo YAML no campo yaml")
    try: doc=yaml.safe_load(raw)
    except yaml.YAMLError as exc: raise HTTPException(422,f"YAML inválido: {exc}")
    if not isinstance(doc,dict): raise HTTPException(422,"O YAML deve conter um objeto de Device Type")
    manufacturer_data=doc.get("manufacturer","")
    manufacturer_name=(manufacturer_data.get("name") or manufacturer_data.get("slug") or "") if isinstance(manufacturer_data,dict) else (str(manufacturer_data) if manufacturer_data is not None else "")
    model_name=str(doc.get("model") or doc.get("name") or "").strip()
    if not manufacturer_name.strip() or not model_name: raise HTTPException(422,"Informe manufacturer e model no YAML")
    manufacturer=db.query(Manufacturer).filter(Manufacturer.name.ilike(manufacturer_name.strip())).first()
    created_manufacturer=False
    if not manufacturer:
        manufacturer=Manufacturer(name=manufacturer_name.strip(),website=(manufacturer_data.get("url","") if isinstance(manufacturer_data,dict) else ""));db.add(manufacturer);db.flush();created_manufacturer=True
    model=db.query(DeviceModel).filter(DeviceModel.manufacturer_id==manufacturer.id,DeviceModel.name.ilike(model_name)).first()
    created_model=False
    if not model:
        model=DeviceModel(manufacturer_id=manufacturer.id,name=model_name);db.add(model);db.flush();created_model=True
    custom_fields=doc.get("custom_fields") if isinstance(doc.get("custom_fields"),dict) else {}
    category=doc.get("category") or doc.get("device_type") or doc.get("role") or custom_fields.get("category") or "other"
    if isinstance(category,dict): category=category.get("slug") or category.get("name") or "other"
    height=doc.get("u_height",doc.get("height_u",1))
    try: height=max(1,min(60,int(height or 1)))
    except (ValueError,TypeError): height=1
    model.category=str(category)[:40];model.height_u=height
    try: model.power_w=float(doc.get("power_w",doc.get("power_consumption",model.power_w)) or 0)
    except (ValueError,TypeError): pass
    model.description=str(doc.get("description") or model.description or "")
    specs={k:v for k,v in doc.items() if k not in ("manufacturer","model","name","category","device_type","role","u_height","height_u","interfaces","console-ports","console_ports","power-ports","power_ports","front-ports","front_ports","rear-ports","rear_ports","module-bays","module_bays","device-bays","device_bays")}
    model.specifications_json=json.dumps(specs,ensure_ascii=False,default=str)
    sections=[("interfaces","ethernet"),("console-ports","console"),("console_ports","console"),("power-ports","power"),("power_ports","power"),("front-ports","front"),("front_ports","front"),("rear-ports","rear"),("rear_ports","rear"),("module-bays","module_bay"),("module_bays","module_bay"),("device-bays","device_bay"),("device_bays","device_bay")]
    imported=0
    for section,default_type in sections:
        entries=doc.get(section) or []
        if not isinstance(entries,list): continue
        for entry in entries:
            if not isinstance(entry,dict) or not entry.get("name"): continue
            name=str(entry["name"])
            typ=str(entry.get("type") or default_type)
            params={k:v for k,v in entry.items() if k not in ("name","type","description")}
            existing=db.query(DeviceModelInterface).filter(DeviceModelInterface.model_id==model.id,DeviceModelInterface.name.ilike(name)).first()
            if existing:
                existing.name=name;existing.interface_type=typ;existing.description=str(entry.get("description",""));existing.parameters_json=json.dumps(params,ensure_ascii=False,default=str)
            else:
                db.add(DeviceModelInterface(model_id=model.id,name=name,interface_type=typ,description=str(entry.get("description","")),parameters_json=json.dumps(params,ensure_ascii=False,default=str)));imported+=1
    db.commit()
    return {"manufacturer_id":manufacturer.id,"manufacturer":manufacturer.name,"model_id":model.id,"model":model.name,"category":model.category,"created_manufacturer":created_manufacturer,"created_model":created_model,"interfaces_imported":imported,"specifications":specs}


@router.get("/models/{model_id}/interfaces")
def model_interfaces(model_id:int,db:Session=Depends(get_db),_=Depends(get_current_user)):
    if not db.get(DeviceModel,model_id): raise HTTPException(404,"Modelo não encontrado")
    rows=sorted(db.query(DeviceModelInterface).filter_by(model_id=model_id).all(),key=lambda x:natural_key(x.name))
    return [{"id":x.id,"model_id":x.model_id,"name":x.name,"interface_type":x.interface_type,"description":x.description,"parameters":json.loads(x.parameters_json or "{}")} for x in rows]


class ModelInterfaceIn(BaseModel):
    name: str
    interface_type: str = "ethernet"
    description: str = ""
    range_start: int | None = None
    range_end: int | None = None

def model_if_out(x):
    return {"id":x.id,"model_id":x.model_id,"name":x.name,"interface_type":x.interface_type,"description":x.description,"parameters":json.loads(x.parameters_json or "{}")}

@router.post("/models/{model_id}/interfaces",status_code=201)
def create_model_interfaces(model_id:int,data:ModelInterfaceIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user)
    if not db.get(DeviceModel,model_id): raise HTTPException(404,"Modelo não encontrado")
    base=data.name.strip()
    if not base: raise HTTPException(422,"Informe o nome da interface")
    if data.range_start is not None or data.range_end is not None:
        if data.range_start is None or data.range_end is None or data.range_end<data.range_start: raise HTTPException(422,"Intervalo inválido: informe De e Até (Até >= De)")
        if data.range_end-data.range_start+1>512: raise HTTPException(422,"Limite de 512 interfaces por lote")
        names=[f"{base}{n}" for n in range(data.range_start,data.range_end+1)]
    else: names=[base]
    created=skipped=0
    for n in names:
        if db.query(DeviceModelInterface).filter_by(model_id=model_id,name=n).first():
            if len(names)==1: raise HTTPException(409,"Essa interface já existe no modelo")
            skipped+=1;continue
        db.add(DeviceModelInterface(model_id=model_id,name=n,interface_type=data.interface_type,description=data.description,parameters_json="{}"));created+=1
    db.flush();sync_model_interfaces(db,model_id)
    db.add(AuditLog(user_id=user.id,action="create",resource_type="model_interface",resource_id=str(model_id)))
    db.commit()
    return {"created":created,"skipped":skipped}

@router.put("/model-interfaces/{item_id}")
def update_model_interface(item_id:int,data:ModelInterfaceIn,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(DeviceModelInterface,item_id)
    if not obj: raise HTTPException(404,"Interface não encontrada")
    name=data.name.strip()
    if not name: raise HTTPException(422,"Informe o nome da interface")
    if db.query(DeviceModelInterface).filter(DeviceModelInterface.model_id==obj.model_id,DeviceModelInterface.name==name,DeviceModelInterface.id!=item_id).first(): raise HTTPException(409,"Essa interface já existe no modelo")
    old=obj.name
    for dev in db.query(Device).filter_by(model_id=obj.model_id).all():
        di=db.query(DeviceInterface).filter_by(device_id=dev.id,name=old).first()
        if di and not db.query(DeviceInterface).filter_by(device_id=dev.id,name=name).first():
            di.name=name;di.interface_type=data.interface_type
    obj.name=name;obj.interface_type=data.interface_type;obj.description=data.description
    db.add(AuditLog(user_id=user.id,action="update",resource_type="model_interface",resource_id=str(item_id)))
    db.commit();db.refresh(obj);return model_if_out(obj)

@router.delete("/model-interfaces/{item_id}",status_code=204)
def delete_model_interface(item_id:int,db:Session=Depends(get_db),user=Depends(get_current_user),_csrf=Depends(require_csrf)):
    writer(user);obj=db.get(DeviceModelInterface,item_id)
    if not obj: raise HTTPException(404,"Interface não encontrada")
    targets=[]
    for dev in db.query(Device).filter_by(model_id=obj.model_id).all():
        di=db.query(DeviceInterface).filter_by(device_id=dev.id,name=obj.name).first()
        if di:
            if db.query(Connection).filter((Connection.source_interface_id==di.id)|(Connection.destination_interface_id==di.id)).first():
                raise HTTPException(409,f"A porta {obj.name} possui conexão em '{dev.name}'. Exclua a conexão primeiro")
            targets.append(di)
    for di in targets: db.delete(di)
    db.add(AuditLog(user_id=user.id,action="delete",resource_type="model_interface",resource_id=str(item_id)))
    db.delete(obj);db.commit()
