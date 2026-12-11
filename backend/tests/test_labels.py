"""Testes dos endpoints de etiqueta e da localizacao fisica publica."""
from __future__ import annotations

import csv
import io
import xml.etree.ElementTree as ET
import zipfile


def test_interfaces_single_call(client):
    response = client.get("/api/interfaces")
    assert response.status_code == 200
    rows = response.json()
    assert [row["device_id"] for row in rows] == sorted(row["device_id"] for row in rows)
    assert {row["name"] for row in rows} >= {"sfp-sfpplus7", "XGigabitEthernet0/0/1"}


def test_interfaces_requires_login(client):
    saved = client.cookies.get("rackdoc_session")
    client.cookies.clear()
    try:
        assert client.get("/api/interfaces").status_code == 401
    finally:
        client.cookies.set("rackdoc_session", saved)


def test_public_connection_has_physical_location(client):
    info = client.info
    response = client.get(f"/api/public/connections/{info['token']}")
    assert response.status_code == 200
    path = response.json()["path"]
    assert path[0]["device"] == "ldc-osa-fw01"
    assert path[0]["port"] == "sfp-sfpplus7"
    assert path[1]["device"] == "ldc-osa-mbt-sw05"
    assert path[0]["site"] == "LDC OSA"
    assert path[0]["room"] == "Sala Tecnica"
    assert path[0]["rack"] == "R01"
    assert path[0]["u_position"] == 40
    assert path[1]["size_u"] == 2


def _open_lbx(payload: bytes) -> zipfile.ZipFile:
    archive = zipfile.ZipFile(io.BytesIO(payload))
    assert set(archive.namelist()) == {"label.xml", "prop.xml"}
    return archive


def test_single_label_lbx_is_valid_zip_with_well_formed_xml(client):
    info = client.info
    response = client.get(f"/api/connections/{info['connection_id']}/label.lbx",
                          params={"size": "45", "origin": "https://rackdoc.local"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/octet-stream")
    archive = _open_lbx(response.content)
    root = ET.fromstring(archive.read("label.xml"))
    assert root.tag.endswith("document")
    paper = root.find(".//{http://schemas.brother.info/ptouch/2007/lbx/style}paper")
    assert paper.get("format") == "261"
    assert paper.get("width") == "68pt"
    assert paper.get("height") == "127.56pt"
    barcode = root.find(".//{http://schemas.brother.info/ptouch/2007/lbx/barcode}barcode")
    data = barcode.find("{http://schemas.brother.info/ptouch/2007/lbx/main}data")
    assert data.text == f"https://rackdoc.local/connection/{info['token']}"
    text = "".join(root.itertext())
    assert "ldc-osa-fw01" in text
    assert "XGigabitEthernet0/0/1" in text
    ET.fromstring(archive.read("prop.xml"))


def test_label_lbx_55mm_and_404(client):
    info = client.info
    response = client.get(f"/api/connections/{info['connection_id']}/label.lbx",
                          params={"size": "55", "origin": "https://rackdoc.local"})
    root = ET.fromstring(_open_lbx(response.content).read("label.xml"))
    paper = root.find(".//{http://schemas.brother.info/ptouch/2007/lbx/style}paper")
    assert paper.get("height") == "155.91pt"
    assert client.get("/api/connections/999999/label.lbx").status_code == 404


def test_label_tape_widths_and_custom_length(client):
    info = client.info
    for width, fmt, tape_pt in ((12, "259", "33.6pt"), (18, "260", "51.2pt"), (24, "261", "68pt")):
        response = client.get(f"/api/connections/{info['connection_id']}/label.lbx",
                              params={"width": width, "length": 60,
                                      "origin": "https://rackdoc.local"})
        assert response.status_code == 200
        root = ET.fromstring(_open_lbx(response.content).read("label.xml"))
        paper = root.find(".//{http://schemas.brother.info/ptouch/2007/lbx/style}paper")
        assert paper.get("format") == fmt
        assert paper.get("width") == tape_pt
        assert paper.get("height") == "170.08pt"
        assert "Brother PT-E550W" in paper.get("printerName")


def test_label_length_is_clamped(client):
    info = client.info
    response = client.get(f"/api/connections/{info['connection_id']}/label.lbx",
                          params={"width": 18, "length": 500, "origin": "https://rackdoc.local"})
    root = ET.fromstring(_open_lbx(response.content).read("label.xml"))
    paper = root.find(".//{http://schemas.brother.info/ptouch/2007/lbx/style}paper")
    assert paper.get("height") == "283.46pt"  # 100 mm


def test_batch_package_has_csv_template_and_each_label(client):
    info = client.info
    response = client.get("/api/connections/labels/ptouch-batch.zip",
                          params={"ids": str(info["connection_id"]), "width": 18, "length": 65,
                                  "origin": "https://rackdoc.local"})
    assert response.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = archive.namelist()
    assert "conexoes-ptouch.csv" in names
    assert "modelo-etiqueta-65x18mm.lbx" in names
    assert any(name.startswith("etiquetas/") and name.endswith(".lbx") for name in names)

    csv_text = archive.read("conexoes-ptouch.csv").decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 1
    assert rows[0]["source_device"] == "ldc-osa-fw01"
    assert rows[0]["destination_port"] == "XGigabitEthernet0/0/1"
    assert rows[0]["qr_url"] == f"https://rackdoc.local/connection/{info['token']}"
    assert rows[0]["tape_mm"] == "18"
    assert rows[0]["length_mm"] == "65"

    for name in names:
        if name.endswith(".lbx"):
            ET.fromstring(zipfile.ZipFile(io.BytesIO(archive.read(name))).read("label.xml"))


def test_batch_search_filter_and_empty_result(client):
    info = client.info
    found = client.get("/api/connections/labels/ptouch-batch.zip",
                       params={"q": "sw05", "origin": "https://rackdoc.local"})
    assert found.status_code == 200
    missing = client.get("/api/connections/labels/ptouch-batch.zip",
                         params={"q": "nao-existe", "origin": "https://rackdoc.local"})
    assert missing.status_code == 404


# ---------------------------------------------------------------------------
# Ajustes da revisão de código e segurança (M1, B1, B2, B3, B5)
# ---------------------------------------------------------------------------

def test_label_endpoints_require_login(client):
    saved = client.cookies.get("rackdoc_session")
    client.cookies.clear()
    try:
        assert client.get("/api/interfaces").status_code == 401
        assert client.get(
            f"/api/connections/{client.info['connection_id']}/label.lbx").status_code == 401
        assert client.get("/api/connections/labels/ptouch-batch.zip").status_code == 401
    finally:
        client.cookies.set("rackdoc_session", saved)


def _paper_height(response) -> str:
    root = ET.fromstring(_open_lbx(response.content).read("label.xml"))
    paper = root.find(".//{http://schemas.brother.info/ptouch/2007/lbx/style}paper")
    return paper.get("height")


def test_label_size_parameter_and_origin_validation(client):
    info = client.info
    url = f"/api/connections/{info['connection_id']}/label.lbx"
    custom = client.get(url, params={"size": "60", "origin": "https://rackdoc.local/"})
    assert custom.status_code == 200
    assert _paper_height(custom) == "170.08pt"  # 60 mm
    fallback = client.get(url, params={"size": "abc"})
    assert fallback.status_code == 200
    assert _paper_height(fallback) == "127.56pt"  # volta ao padrao de 45 mm
    for bad in ("javascript:alert(1)", "https://rackdoc.local/etiqueta",
                "ftp://rackdoc.local", "https://rackdoc.local/?a=1",
                "https://rackdoc.local/\n"):
        response = client.get(url, params={"origin": bad})
        assert response.status_code == 400, bad
        assert "Origem inválida" in response.json()["detail"]


def test_batch_limit_returns_clear_error(client, monkeypatch):
    from app.api import inventory

    monkeypatch.setattr(inventory, "MAX_BATCH_CONNECTIONS", 0)
    response = client.get("/api/connections/labels/ptouch-batch.zip")
    assert response.status_code == 400
    assert "máximo" in response.json()["detail"]


def _sample_cable(**overrides) -> dict:
    cable = {
        "id": 1, "label": "CAB-X", "medium": "fiber", "public_token": "token",
        "source": {"device": "fw01", "port": "p1"},
        "destination": {"device": "sw02", "port": "p2"},
    }
    cable.update(overrides)
    return cable


def test_batch_label_names_are_unique():
    from app import ptouch

    cables = [_sample_cable(id=1), _sample_cable(id=2)]
    payload = ptouch.build_batch_zip(cables, 24, 45, "https://rackdoc.local")
    archive = zipfile.ZipFile(io.BytesIO(payload))
    names = [name for name in archive.namelist() if name.startswith("etiquetas/")]
    assert len(names) == 2
    assert len(set(names)) == 2
    for name in names:
        ET.fromstring(zipfile.ZipFile(io.BytesIO(archive.read(name))).read("label.xml"))


def test_csv_neutralizes_formula_injection():
    from app import ptouch

    cables = [_sample_cable(
        label="=cmd|' /C calc'!A0", medium="+x",
        source={"device": "@SUM(1)", "port": "-2"},
        destination={"device": "normal", "port": "p3"},
    )]
    text = ptouch.csv_bytes(cables, "https://rackdoc.local").decode("utf-8-sig")
    row = list(csv.DictReader(io.StringIO(text)))[0]
    assert row["label"].startswith("'=")
    assert row["medium"].startswith("'+")
    assert row["source_device"].startswith("'@")
    assert row["label_text_5lines"].startswith("'@")
    assert row["source_port"] == "-2"  # numero negativo real continua numero
    assert row["destination_device"] == "normal"
    assert row["tape_mm"] == "24"
    assert row["length_mm"] == "45"


def test_lbx_escapes_xml_special_characters():
    from app import ptouch

    cable = _sample_cable(
        label='A & B <x> "q"',
        source={"device": "fw<01>", "port": 'p&"1"'},
        destination={"device": "sw>02", "port": "q'2"},
    )
    archive = zipfile.ZipFile(io.BytesIO(
        ptouch.build_lbx(cable, 24, 45, "https://rackdoc.local")))
    label_raw = archive.read("label.xml").decode("utf-8")
    assert "fw&lt;01&gt;" in label_raw
    assert "p&amp;" in label_raw
    root = ET.fromstring(label_raw)
    ET.fromstring(archive.read("prop.xml"))
    text = "".join(root.itertext())
    assert "fw<01>" in text
    assert 'p&"1"' in text
    assert "sw>02" in text
    assert "A & B <x>" in "".join(ET.fromstring(archive.read("prop.xml")).itertext())
