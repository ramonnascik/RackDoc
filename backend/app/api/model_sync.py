import re
from sqlalchemy.orm import Session
from app.models import Device, DeviceInterface, DeviceModelInterface

def natural_key(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', name or '')]

def sync_model_interfaces(db: Session, model_id: int):
    """Garante que todo equipamento do modelo possua as portas do modelo."""
    templates = db.query(DeviceModelInterface).filter_by(model_id=model_id).all()
    for dev in db.query(Device).filter_by(model_id=model_id).all():
        have = {i.name for i in db.query(DeviceInterface).filter_by(device_id=dev.id).all()}
        for t in templates:
            if t.name not in have:
                db.add(DeviceInterface(device_id=dev.id, name=t.name, interface_type=t.interface_type, description=t.description, parameters_json=t.parameters_json))
