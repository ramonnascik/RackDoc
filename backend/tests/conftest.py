"""Fixtures dos testes de API do RackDoc.

Cria um banco SQLite temporario pelo metadata atual (sem Alembic) e autentica
com o mesmo JWT do app, sem passar pelo formulario de login.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="rackdoc-tests-"))
os.environ.setdefault("SECRET_KEY", "rackdoc-test-secret")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(TMP / 'rackdoc.db').as_posix()}")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-password")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker, Session  # noqa: E402

from app.core.database import Base, get_db  # noqa: E402
from app.core.security import create_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    Connection, Device, DeviceInterface, Rack, Room, Site, User,
)

engine = create_engine(
    f"sqlite:///{(TMP / 'rackdoc.db').as_posix()}",
    connect_args={"check_same_thread": False},
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(engine)


def seed() -> dict:
    db: Session = TestingSession()
    try:
        user = User(username="tester", email="tester@rackdoc.local",
                    password_hash="not-used", role="admin", is_active=True)
        site = Site(name="LDC OSA", code="LDC")
        db.add_all([user, site])
        db.flush()
        room = Room(site_id=site.id, name="Sala Tecnica", floor="1")
        db.add(room)
        db.flush()
        rack = Rack(name="R01", room_id=room.id, room="Sala Tecnica", height_u=42)
        db.add(rack)
        db.flush()
        firewall = Device(name="ldc-osa-fw01", rack_id=rack.id, u_position=40, size_u=1)
        switch = Device(name="ldc-osa-mbt-sw05", rack_id=rack.id, u_position=42, size_u=2)
        db.add_all([firewall, switch])
        db.flush()
        source = DeviceInterface(device_id=firewall.id, name="sfp-sfpplus7", interface_type="fiber")
        destination = DeviceInterface(device_id=switch.id, name="XGigabitEthernet0/0/1", interface_type="ethernet")
        db.add_all([source, destination])
        db.flush()
        connection = Connection(source_interface_id=source.id,
                                destination_interface_id=destination.id,
                                medium="fiber", label="CAB-0007",
                                public_token="11111111-2222-3333-4444-555555555555")
        db.add(connection)
        db.commit()
        return {"user_id": user.id, "connection_id": connection.id,
                "token": connection.public_token, "device_id": switch.id,
                "source_interface_id": source.id}
    finally:
        db.close()


@pytest.fixture(scope="session")
def client():
    info = seed()

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    test_client = TestClient(app)
    test_client.cookies.set("rackdoc_session", create_token(info["user_id"]))
    test_client.info = info
    yield test_client
    app.dependency_overrides.clear()
