import json, yaml
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.api.deps import get_current_user, require_csrf
from app.api.model_sync import sync_model_interfaces, natural_key
from app.models import (Site, Room, Rack, Manufacturer, DeviceModel, Device, DeviceInterface, VirtualMachine,
                        Connection, AuditLog, IPBlock, IPAddress, VLAN, DeviceModelInterface)

router = APIRouter(prefix='/bulk', tags=['Importação e exportação YAML'])
FORMAT = 'rackdoc-yaml-v1'
# Ordem de importação: dependências primeiro.
ORDER = ['sites', 'rooms', 'manufacturers', 'models', 'ip_blocks', 'vlans', 'racks', 'devices', 'vms', 'ip_addresses', 'connections']
GROUPS = {'ipam': ['ip_blocks', 'vlans', 'ip_addresses']}

class YamlPayload(BaseModel):
    yaml: str
    entity: str = 'all'

# ---------- utilidades ----------
def tobool(v):
    if isinstance(v, bool): return v
    if str(v).strip().lower() in ('true', '1', 'sim', 'yes'): return True
    if str(v).strip().lower() in ('false', '0', 'não', 'nao', 'no'): return False
    raise ValueError(f'valor booleano inválido: {v!r}')

def toint(v): return int(float(v))

def pick(item, key, cur, cast=str, nullable=False):
    if key not in item: return cur
    v = item[key]
    if v is None or v == '':
        if nullable: return None
        return '' if cast is str else cur
    try: return cast(v)
    except (TypeError, ValueError): raise ValueError(f"campo '{key}' inválido: {v!r}")

def fields(item, obj, spec):
    out = {}
    for s in spec:
        f, d = s[0], s[1]
        cast = s[2] if len(s) > 2 else str
        nullable = s[3] if len(s) > 3 else False
        out[f] = pick(item, f, getattr(obj, f) if obj is not None else d, cast, nullable)
    return out

def req(item, key):
    v = item.get(key)
    if v is None or str(v).strip() == '': raise ValueError(f"campo obrigatório ausente: '{key}'")
    return str(v).strip()

def apply(db, Model, obj, vals):
    if obj is None:
        obj = Model(**vals); db.add(obj); db.flush(); return obj, True
    for k, v in vals.items(): setattr(obj, k, v)
    db.flush(); return obj, False

class Ctx:
    def __init__(self): self.created = {}; self.updated = {}
    def count(self, sec, new):
        d = self.created if new else self.updated
        d[sec] = d.get(sec, 0) + 1

def by_name(db, Model, name, label):
    o = db.query(Model).filter_by(name=name).first()
    if not o: raise ValueError(f"{label} '{name}' não encontrado")
    return o

def block_by_cidr(db, cidr):
    b = db.query(IPBlock).filter_by(cidr=str(cidr)).first()
    if not b: raise ValueError(f"bloco IP '{cidr}' não encontrado")
    return b

def find_rack(db, name, room=None):
    q = db.query(Rack).filter_by(name=str(name))
    if room not in (None, ''): q = q.filter_by(room=str(room))
    rows = q.all()
    if not rows: raise ValueError(f"rack '{name}' não encontrado")
    if len(rows) > 1: raise ValueError(f"rack '{name}' é ambíguo; informe 'rack_room'")
    return rows[0]

def find_device_if(db, ref, label):
    if not isinstance(ref, dict): raise ValueError(f"'{label}' deve conter device e interface")
    dev = by_name(db, Device, req(ref, 'device'), 'equipamento')
    name = req(ref, 'interface')
    i = db.query(DeviceInterface).filter_by(device_id=dev.id, name=name).first()
    if not i: raise ValueError(f"interface '{name}' não encontrada em '{dev.name}'")
    return i

def assign_ip(db, owner, kind, block_cidr, address):
    fk = 'device_id' if kind == 'device' else 'vm_id'
    cur = db.query(IPAddress).filter(getattr(IPAddress, fk) == owner.id).first()
    if cur and cur.address != address:
        setattr(cur, fk, None); cur.status = 'available'
        owner.ip_address_id = None; owner.ip_block_id = None; db.flush()
    if not address or not block_cidr: return
    block = block_by_cidr(db, block_cidr)
    ipa = db.query(IPAddress).filter_by(block_id=block.id, address=address).first()
    if ipa:
        other = (ipa.device_id and (kind != 'device' or ipa.device_id != owner.id)) or (ipa.vm_id and (kind != 'vm' or ipa.vm_id != owner.id))
        if other or (ipa.status == 'reserved' and not getattr(ipa, fk)):
            raise ValueError(f'IP {address} indisponível para associação')
    else:
        ipa = IPAddress(block_id=block.id, address=address, status='used'); db.add(ipa); db.flush()
    setattr(ipa, fk, owner.id); ipa.status = 'used'
    owner.ip_address_id = ipa.id; owner.ip_block_id = block.id; db.flush()

def vlan_from(db, item, owner):
    if 'vlan_number' not in item: return
    if item['vlan_number'] is None: owner.vlan_id = None; return
    v = db.query(VLAN).filter_by(vlan_id=toint(item['vlan_number'])).first()
    if not v: raise ValueError(f"VLAN {item['vlan_number']} não encontrada")
    owner.vlan_id = v.id

# ---------- exportação ----------
def e_sites(db):
    out = []
    for x in db.query(Site).order_by(Site.name):
        d = {'name': x.name, 'code': x.code, 'address': x.address, 'description': x.description, 'is_active': x.is_active, 'latitude': x.latitude, 'longitude': x.longitude}
        if x.photo: d['photo'] = x.photo
        out.append(d)
    return out
def e_rooms(db):
    return [{'site': r.site.name, 'name': r.name, 'floor': r.floor, 'description': r.description} for r in sorted(db.query(Room).all(), key=lambda r: (r.site.name.lower(), natural_key(r.name)))]
def e_manufacturers(db):
    return [{'name': x.name, 'website': x.website, 'support_contact': x.support_contact, 'notes': x.notes} for x in db.query(Manufacturer).order_by(Manufacturer.name)]
def e_models(db):
    out = []
    for m in sorted(db.query(DeviceModel).all(), key=lambda m: (m.manufacturer.name.lower(), m.name.lower())):
        ifs = sorted(db.query(DeviceModelInterface).filter_by(model_id=m.id).all(), key=lambda i: natural_key(i.name))
        d = {'manufacturer': m.manufacturer.name, 'name': m.name, 'category': m.category, 'height_u': m.height_u, 'power_w': m.power_w, 'description': m.description}
        try: specs = json.loads(m.specifications_json or '{}')
        except ValueError: specs = {}
        if specs: d['specifications'] = specs
        d['interfaces'] = []
        for i in ifs:
            e = {'name': i.name, 'type': i.interface_type}
            if i.description: e['description'] = i.description
            try: p = json.loads(i.parameters_json or '{}')
            except ValueError: p = {}
            if p: e['parameters'] = p
            d['interfaces'].append(e)
        out.append(d)
    return out
def e_ip_blocks(db):
    return [{'cidr': b.cidr, 'name': b.name, 'gateway': b.gateway, 'netmask': b.netmask, 'description': b.description, 'purpose': b.purpose} for b in db.query(IPBlock).order_by(IPBlock.cidr)]
def e_vlans(db):
    out = []
    for v in db.query(VLAN).order_by(VLAN.vlan_id):
        d = {'vlan_id': v.vlan_id, 'name': v.name, 'description': v.description}
        b = db.get(IPBlock, v.block_id) if v.block_id else None
        d['block'] = b.cidr if b else None
        out.append(d)
    return out
def e_racks(db):
    out = []
    for r in db.query(Rack).order_by(Rack.name):
        ref = db.get(Room, r.room_id) if r.room_id else None
        d = {'name': r.name, 'room': r.room, 'height_u': r.height_u, 'power_capacity_w': r.power_capacity_w, 'notes': r.notes}
        if ref: d['site'] = ref.site.name
        out.append(d)
    return out
def e_devices(db):
    out = []
    for dv in db.query(Device).order_by(Device.name):
        d = {'name': dv.name}
        m = db.get(DeviceModel, dv.model_id) if dv.model_id else None
        if m: d['model'] = {'manufacturer': m.manufacturer.name, 'name': m.name}
        else: d.update({'manufacturer': dv.manufacturer, 'model': dv.model})
        d.update({'device_type': dv.device_type, 'size_u': dv.size_u, 'power_w': dv.power_w, 'serial_number': dv.serial_number})
        rk = db.get(Rack, dv.rack_id) if dv.rack_id else None
        d.update({'rack': rk.name if rk else None, 'rack_room': rk.room if rk else None, 'u_position': dv.u_position})
        blk = db.get(IPBlock, dv.ip_block_id) if dv.ip_block_id else None
        vl = db.get(VLAN, dv.vlan_id) if dv.vlan_id else None
        d.update({'ip_block': blk.cidr if blk else None, 'management_ip': dv.management_ip, 'vlan_number': vl.vlan_id if vl else None, 'vlan': dv.vlan,
                  'operational_status': dv.operational_status, 'administrative_status': dv.administrative_status, 'notes': dv.notes})
        d['interfaces'] = []
        for i in sorted(db.query(DeviceInterface).filter_by(device_id=dv.id).all(), key=lambda i: natural_key(i.name)):
            e = {'name': i.name, 'type': i.interface_type}
            if i.mac_address: e['mac_address'] = i.mac_address
            if i.description: e['description'] = i.description
            d['interfaces'].append(e)
        out.append(d)
    return out
def e_vms(db):
    out = []
    for v in db.query(VirtualMachine).order_by(VirtualMachine.name):
        host = db.get(Device, v.host_device_id) if v.host_device_id else None
        blk = db.get(IPBlock, v.ip_block_id) if v.ip_block_id else None
        vl = db.get(VLAN, v.vlan_id) if v.vlan_id else None
        out.append({'name': v.name, 'host': host.name if host else None, 'operating_system': v.operating_system, 'vcpu': v.vcpu, 'ram_gb': v.ram_gb, 'disk_gb': v.disk_gb,
                    'ip_block': blk.cidr if blk else None, 'ip_address': v.ip_address, 'vlan_number': vl.vlan_id if vl else None, 'vlan': v.vlan, 'purpose': v.purpose, 'power_state': v.power_state})
    return out
def e_ip_addresses(db):
    out = []
    for a in sorted(db.query(IPAddress).all(), key=lambda a: (a.block.cidr, natural_key(a.address))):
        d = {'block': a.block.cidr, 'address': a.address, 'status': a.status, 'description': a.description}
        if a.device_id and db.get(Device, a.device_id): d['device'] = db.get(Device, a.device_id).name
        if a.vm_id and db.get(VirtualMachine, a.vm_id): d['vm'] = db.get(VirtualMachine, a.vm_id).name
        out.append(d)
    return out
def e_connections(db):
    def ref(i):
        return {'device': db.get(Device, i.device_id).name, 'interface': i.name}
    out = []
    for c in db.query(Connection).order_by(Connection.id):
        s, t = db.get(DeviceInterface, c.source_interface_id), db.get(DeviceInterface, c.destination_interface_id)
        if s and t: out.append({'source': ref(s), 'destination': ref(t), 'medium': c.medium, 'label': c.label, 'notes': c.notes})
    return out

EXPORTERS = {'sites': e_sites, 'rooms': e_rooms, 'manufacturers': e_manufacturers, 'models': e_models, 'ip_blocks': e_ip_blocks, 'vlans': e_vlans,
             'racks': e_racks, 'devices': e_devices, 'vms': e_vms, 'ip_addresses': e_ip_addresses, 'connections': e_connections}

# ---------- importação (upsert por chave natural) ----------
def i_sites(db, it, ctx):
    name = req(it, 'name'); obj = db.query(Site).filter_by(name=name).first()
    vals = fields(it, obj, [('code', ''), ('address', ''), ('description', ''), ('is_active', True, tobool), ('photo', ''), ('latitude', None, float, True), ('longitude', None, float, True)])
    vals['name'] = name; _, new = apply(db, Site, obj, vals); ctx.count('sites', new)

def i_rooms(db, it, ctx):
    site = by_name(db, Site, req(it, 'site'), 'site'); name = req(it, 'name')
    obj = db.query(Room).filter_by(site_id=site.id, name=name).first()
    vals = fields(it, obj, [('floor', ''), ('description', '')]); vals.update(site_id=site.id, name=name)
    _, new = apply(db, Room, obj, vals); ctx.count('rooms', new)

def i_manufacturers(db, it, ctx):
    name = req(it, 'name'); obj = db.query(Manufacturer).filter_by(name=name).first()
    vals = fields(it, obj, [('website', ''), ('support_contact', ''), ('notes', '')]); vals['name'] = name
    _, new = apply(db, Manufacturer, obj, vals); ctx.count('manufacturers', new)

def i_models(db, it, ctx):
    mname = req(it, 'manufacturer'); name = req(it, 'name')
    man = db.query(Manufacturer).filter_by(name=mname).first()
    if not man:
        man = Manufacturer(name=mname); db.add(man); db.flush(); ctx.count('manufacturers', True)
    obj = db.query(DeviceModel).filter_by(manufacturer_id=man.id, name=name).first()
    vals = fields(it, obj, [('category', 'server'), ('height_u', 1, toint), ('power_w', 0, float), ('description', '')])
    vals.update(manufacturer_id=man.id, name=name)
    if isinstance(it.get('specifications'), dict): vals['specifications_json'] = json.dumps(it['specifications'], ensure_ascii=False, default=str)
    obj, new = apply(db, DeviceModel, obj, vals); ctx.count('models', new)
    for e in it.get('interfaces') or []:
        if isinstance(e, str): e = {'name': e}
        if not isinstance(e, dict): raise ValueError('interface inválida')
        iname = req(e, 'name'); typ = str(e.get('type') or e.get('interface_type') or 'ethernet')
        params = e.get('parameters') if isinstance(e.get('parameters'), dict) else {}
        cur = db.query(DeviceModelInterface).filter_by(model_id=obj.id, name=iname).first()
        if cur:
            cur.interface_type = typ; cur.description = str(e.get('description') or ''); cur.parameters_json = json.dumps(params, ensure_ascii=False, default=str)
        else:
            db.add(DeviceModelInterface(model_id=obj.id, name=iname, interface_type=typ, description=str(e.get('description') or ''), parameters_json=json.dumps(params, ensure_ascii=False, default=str)))
    db.flush(); sync_model_interfaces(db, obj.id)

def i_ip_blocks(db, it, ctx):
    cidr = req(it, 'cidr'); obj = db.query(IPBlock).filter_by(cidr=cidr).first()
    vals = fields(it, obj, [('name', ''), ('gateway', ''), ('netmask', ''), ('description', ''), ('purpose', '')]); vals['cidr'] = cidr
    _, new = apply(db, IPBlock, obj, vals); ctx.count('ip_blocks', new)

def i_vlans(db, it, ctx):
    vid = toint(req(it, 'vlan_id')); obj = db.query(VLAN).filter_by(vlan_id=vid).first()
    vals = fields(it, obj, [('name', ''), ('description', '')]); vals['vlan_id'] = vid
    if not vals['name']: vals['name'] = f'VLAN {vid}'
    if 'block' in it: vals['block_id'] = block_by_cidr(db, it['block']).id if it['block'] else None
    _, new = apply(db, VLAN, obj, vals); ctx.count('vlans', new)

def i_racks(db, it, ctx):
    name = req(it, 'name'); room = str(it.get('room') or '')
    obj = db.query(Rack).filter_by(name=name, room=room).first()
    vals = fields(it, obj, [('height_u', 42, toint), ('power_capacity_w', 0, float), ('notes', '')]); vals.update(name=name, room=room)
    if room:
        q = db.query(Room).filter_by(name=room)
        if it.get('site'): q = q.join(Site).filter(Site.name == str(it['site']))
        rows = q.all()
        if len(rows) == 1: vals['room_id'] = rows[0].id
    _, new = apply(db, Rack, obj, vals); ctx.count('racks', new)

def check_position(db, dev_id, rack, pos, size):
    if pos is None: return
    if pos < 1 or pos + size - 1 > rack.height_u: raise ValueError(f"posição U{pos} ({size}U) não cabe no rack '{rack.name}'")
    for o in db.query(Device).filter(Device.rack_id == rack.id, Device.u_position.isnot(None)).all():
        if o.id == dev_id: continue
        if pos <= o.u_position + (o.size_u or 1) - 1 and o.u_position <= pos + size - 1:
            raise ValueError(f"posição U{pos} conflita com '{o.name}' no rack '{rack.name}'")

def i_devices(db, it, ctx):
    name = req(it, 'name'); obj = db.query(Device).filter_by(name=name).first()
    mm = it.get('model'); m = None
    if isinstance(mm, dict): mf, mn = mm.get('manufacturer'), mm.get('name')
    else: mf, mn = it.get('manufacturer'), mm
    if mf and mn:
        m = db.query(DeviceModel).join(Manufacturer, Manufacturer.id == DeviceModel.manufacturer_id).filter(Manufacturer.name == str(mf), DeviceModel.name == str(mn)).first()
        if not m: raise ValueError(f"modelo '{mf} / {mn}' não encontrado; cadastre-o na seção models")
    base = fields({}, obj, [('device_type', 'server'), ('size_u', 1, toint), ('power_w', 0, float), ('manufacturer', ''), ('model', ''), ('serial_number', ''),
                            ('management_ip', ''), ('vlan', ''), ('operational_status', 'unknown'), ('administrative_status', 'active'), ('notes', '')])
    vals = dict(base)
    if m: vals.update(model_id=m.id, manufacturer_id=m.manufacturer_id, manufacturer=m.manufacturer.name, model=m.name, device_type=m.category, size_u=m.height_u, power_w=m.power_w)
    elif mf or mn: vals.update(manufacturer=str(mf or ''), model=str(mn or ''))
    for f, cast in [('device_type', str), ('size_u', toint), ('power_w', float), ('serial_number', str), ('management_ip', str), ('vlan', str), ('operational_status', str), ('administrative_status', str), ('notes', str)]:
        vals[f] = pick(it, f, vals[f], cast)
    vals['name'] = name
    rack = obj.rack_id and db.get(Rack, obj.rack_id) if obj else None
    pos = obj.u_position if obj else None
    if 'rack' in it:
        rack = find_rack(db, it['rack'], it.get('rack_room')) if it['rack'] else None
        vals['rack_id'] = rack.id if rack else None
        if not rack: vals['u_position'] = None
    if 'u_position' in it: pos = pick(it, 'u_position', None, toint, True); vals['u_position'] = pos
    if rack: check_position(db, obj.id if obj else None, rack, pos, vals['size_u'])
    obj, new = apply(db, Device, obj, vals); ctx.count('devices', new)
    vlan_from(db, it, obj)
    if 'management_ip' in it or 'ip_block' in it:
        assign_ip(db, obj, 'device', it.get('ip_block'), str(it.get('management_ip') or ''))
    if obj.model_id: sync_model_interfaces(db, obj.model_id); db.flush()
    for e in it.get('interfaces') or []:
        if isinstance(e, str): e = {'name': e}
        iname = req(e, 'name')
        cur = db.query(DeviceInterface).filter_by(device_id=obj.id, name=iname).first()
        if not cur:
            cur = DeviceInterface(device_id=obj.id, name=iname, interface_type='ethernet'); db.add(cur)
        if 'type' in e or 'interface_type' in e: cur.interface_type = str(e.get('type') or e.get('interface_type') or 'ethernet')
        if 'mac_address' in e: cur.mac_address = str(e['mac_address'] or '')
        if 'description' in e: cur.description = str(e['description'] or '')
    db.flush()

def i_vms(db, it, ctx):
    name = req(it, 'name'); obj = db.query(VirtualMachine).filter_by(name=name).first()
    vals = fields(it, obj, [('operating_system', ''), ('vcpu', 0, toint), ('ram_gb', 0, float), ('disk_gb', 0, float), ('ip_address', ''), ('vlan', ''), ('purpose', ''), ('power_state', 'unknown')])
    vals['name'] = name
    if 'host' in it: vals['host_device_id'] = by_name(db, Device, str(it['host']), 'host').id if it['host'] else None
    obj, new = apply(db, VirtualMachine, obj, vals); ctx.count('vms', new)
    vlan_from(db, it, obj)
    if 'ip_address' in it or 'ip_block' in it:
        assign_ip(db, obj, 'vm', it.get('ip_block'), str(it.get('ip_address') or ''))
    db.flush()

def i_ip_addresses(db, it, ctx):
    block = block_by_cidr(db, req(it, 'block')); addr = req(it, 'address')
    obj = db.query(IPAddress).filter_by(block_id=block.id, address=addr).first()
    vals = fields(it, obj, [('status', 'available'), ('description', '')]); vals.update(block_id=block.id, address=addr)
    if it.get('device') and it.get('vm'): raise ValueError('informe apenas device ou vm como dono do IP')
    dev = by_name(db, Device, str(it['device']), 'equipamento') if it.get('device') else None
    vm = by_name(db, VirtualMachine, str(it['vm']), 'máquina virtual') if it.get('vm') else None
    if dev: vals.update(device_id=dev.id, vm_id=None, status='used')
    if vm: vals.update(vm_id=vm.id, device_id=None, status='used')
    obj, new = apply(db, IPAddress, obj, vals); ctx.count('ip_addresses', new)
    for owner in (dev, vm):
        if owner is not None and owner.ip_address_id is None:
            owner.ip_address_id = obj.id; owner.ip_block_id = block.id
            if dev: dev.management_ip = addr
            else: vm.ip_address = addr
    db.flush()

def i_connections(db, it, ctx):
    a = find_device_if(db, it.get('source'), 'source'); b = find_device_if(db, it.get('destination'), 'destination')
    if a.id == b.id: raise ValueError('origem e destino não podem ser a mesma porta')
    obj = db.query(Connection).filter(((Connection.source_interface_id == a.id) & (Connection.destination_interface_id == b.id)) | ((Connection.source_interface_id == b.id) & (Connection.destination_interface_id == a.id))).first()
    vals = fields(it, obj, [('medium', 'cat6'), ('label', ''), ('notes', '')])
    if obj is None: vals.update(source_interface_id=a.id, destination_interface_id=b.id)
    _, new = apply(db, Connection, obj, vals); ctx.count('connections', new)

IMPORTERS = {'sites': i_sites, 'rooms': i_rooms, 'manufacturers': i_manufacturers, 'models': i_models, 'ip_blocks': i_ip_blocks, 'vlans': i_vlans,
             'racks': i_racks, 'devices': i_devices, 'vms': i_vms, 'ip_addresses': i_ip_addresses, 'connections': i_connections}

def sections_for(entity):
    if entity == 'all': return list(ORDER)
    if entity in GROUPS: return [s for s in ORDER if s in GROUPS[entity]]
    if entity in EXPORTERS: return [entity]
    raise HTTPException(422, 'Tipo não suportado: ' + entity)

@router.get('/export')
def export_yaml(entity: str = 'all', db: Session = Depends(get_db), user=Depends(get_current_user)):
    secs = sections_for(entity)
    doc = {'format': FORMAT, 'exported_at': datetime.utcnow().replace(microsecond=0).isoformat() + 'Z'}
    for s in secs: doc[s] = EXPORTERS[s](db)
    text = yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, default_flow_style=False, width=120)
    name = 'rackdoc-completo' if entity == 'all' else f'rackdoc-{entity}'
    return Response(text, media_type='application/x-yaml; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{name}.yaml"'})

@router.post('/import-yaml')
def import_yaml(payload: YamlPayload, db: Session = Depends(get_db), user=Depends(get_current_user), _csrf=Depends(require_csrf)):
    entity = payload.entity
    if entity == 'all':
        if user.role != 'admin': raise HTTPException(403, 'Somente administradores podem importar o YAML geral')
    elif user.role not in ('admin', 'support', 'operator'):
        raise HTTPException(403, 'Seu perfil permite somente consulta')
    secs = sections_for(entity)
    if not payload.yaml.strip(): raise HTTPException(422, 'Arquivo YAML vazio')
    try: doc = yaml.safe_load(payload.yaml)
    except yaml.YAMLError as exc: raise HTTPException(422, f'YAML inválido: {exc}')
    if isinstance(doc, list) and len(secs) == 1: doc = {secs[0]: doc}
    if not isinstance(doc, dict): raise HTTPException(422, 'O YAML deve ser um objeto com seções (ex.: devices:) ou uma lista')
    if entity == 'models' and 'models' not in doc and 'manufacturer' in doc and ('model' in doc or 'name' in doc):
        from app.api.infrastructure import import_model_yaml
        r = import_model_yaml({'yaml': payload.yaml}, db, user, None)
        return {'message': f"Modelo {r['model']} importado com sucesso. {r['interfaces_imported']} interface(s) nova(s).", 'created': {}, 'updated': {}}
    present = [s for s in secs if s in doc]
    if not present: raise HTTPException(422, 'O YAML não contém seção reconhecida para esta página: ' + ', '.join(secs))
    ctx = Ctx()
    try:
        for s in present:
            items = doc[s] or []
            if not isinstance(items, list): raise ValueError(f"seção '{s}' deve ser uma lista")
            for n, it in enumerate(items, 1):
                try:
                    if not isinstance(it, dict): raise ValueError('item deve ser um objeto')
                    IMPORTERS[s](db, it, ctx)
                except Exception as exc:
                    raise ValueError(f"{s}, item {n}: {exc}")
        db.add(AuditLog(user_id=user.id, action='yaml_import', resource_type=entity, resource_id=''))
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(422, f'Importação cancelada, nada foi gravado. {exc}')
    c, u = sum(ctx.created.values()), sum(ctx.updated.values())
    return {'message': f'Importação concluída: {c} registro(s) criado(s) e {u} atualizado(s).', 'created': ctx.created, 'updated': ctx.updated}
