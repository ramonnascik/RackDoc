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
