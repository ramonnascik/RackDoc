"""Testes dos endpoints de etiqueta e da localizacao fisica publica."""
from __future__ import annotations

import csv
import io
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest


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


# ---------------------------------------------------------------------------
# Geometria simetrica para dobrar a etiqueta no meio
# ---------------------------------------------------------------------------

PT = "{http://schemas.brother.info/ptouch/2007/lbx/main}"
STYLE = "{http://schemas.brother.info/ptouch/2007/lbx/style}"
TEXT = "{http://schemas.brother.info/ptouch/2007/lbx/text}"


def _pt_number(value: str) -> float:
    return float(value.replace("pt", ""))


def _object_style(root, name: str):
    for style in root.iter(f"{PT}objectStyle"):
        expanded = style.find(f"{PT}expanded")
        if expanded is not None and expanded.get("objectName") == name:
            return style
    raise AssertionError(f"objeto {name!r} nao encontrado")


BARCODE = "{http://schemas.brother.info/ptouch/2007/lbx/barcode}"

# QR padrao de 9 mm: 0,8 pt cabe em 24 e 18 mm; 12 mm desce para 0,4 pt.
_CELL_FOR_TAPE = {24: "0.8pt", 18: "0.8pt", 12: "0.4pt"}


def _fold_gap_mm(length: float) -> float:
    return round(max(2.4, min(3.5, length * 0.06)), 2)


def test_fold_geometry_is_symmetric_for_all_sizes(client):
    info = client.info
    url = f"/api/connections/{info['connection_id']}/label.lbx"
    cases = ((24, 45), (24, 50), (18, 50), (12, 65))
    for tape, length in cases:
        response = client.get(url, params={"width": tape, "length": length,
                                           "origin": "https://rackdoc.local"})
        assert response.status_code == 200, (tape, length)
        root = ET.fromstring(_open_lbx(response.content).read("label.xml"))
        paper = root.find(f".//{STYLE}paper")
        length_pt = _pt_number(paper.get("height"))
        tape_pt = _pt_number(paper.get("width"))
        tape_margin = _pt_number(paper.get("marginLeft"))

        divider = _object_style(root, "RackDoc divisoria")
        center = _pt_number(divider.get("x")) + _pt_number(divider.get("width")) / 2
        assert abs(center - length_pt / 2) <= 0.05, (tape, length, center)
        assert abs(center / length_pt - 0.5) <= 0.001

        gap_pt = _fold_gap_mm(length) * (72 / 25.4)
        margin_pt = 2.0 * (72 / 25.4)

        style = root.find(f".//{BARCODE}barcodeStyle")
        qr_style = root.find(f".//{BARCODE}qrcodeStyle")
        assert style.get("barWidth") == _CELL_FOR_TAPE[tape], (tape, length)
        assert qr_style.get("cellSize") == _CELL_FOR_TAPE[tape], (tape, length)

        qr = _object_style(root, "RackDoc QR")
        qr_left = _pt_number(qr.get("x"))
        qr_top = _pt_number(qr.get("y"))
        qr_size = _pt_number(qr.get("width"))
        qr_right = qr_left + qr_size
        qr_bottom = qr_top + _pt_number(qr.get("height"))
        assert abs(qr_size - _pt_number(qr.get("height"))) <= 0.05
        # Caixa do QR (com a margem branca do Editor) cabe na metade esquerda.
        assert qr_left >= 0
        assert qr_right <= center - gap_pt + 0.05, (tape, length, qr_right, center - gap_pt)
        left_start = max(5.6, margin_pt)
        left_center = (left_start + (center - gap_pt)) / 2
        assert abs((qr_left + qr_right) / 2 - left_center) <= 0.08
        # Nao vaza a area imprimivel da fita.
        assert qr_top >= tape_margin - 0.05
        assert qr_bottom <= tape_pt - tape_margin + 0.05

        text = _object_style(root, "RackDoc texto")
        text_left = _pt_number(text.get("x"))
        text_right = text_left + _pt_number(text.get("width"))
        # Folga minima do texto ate a dobra: 2,2 mm, igual a previa web.
        assert text_left >= center + 2.2 * (72 / 25.4) - 0.05
        assert abs(text_right - (length_pt - margin_pt)) <= 0.08
        assert qr_right <= center <= text_left
        assert text_right <= length_pt + 0.05
        assert tape_pt > 0


def test_ruler_font_is_5pt_on_24mm_tape():
    from app import ptouch

    geo = ptouch._geometry(24, 45)
    assert geo["font_pt"] == 5.0
    assert geo["max_font_pt"] == 5.0
    assert geo["qr_mm"] == 9.0
    # O tamanho pedido vale em qualquer fita. O teto antigo de 3,8 / 2,8 nao volta.
    assert ptouch._geometry(18, 50, font=6.5)["font_pt"] == 6.5
    assert ptouch._geometry(12, 50, font=6.5)["font_pt"] == 6.5
    # Nomes curtos cabem nos 5 pt pedidos.
    cable = _sample_cable(
        source={"device": "fw01", "port": "ens192"},
        destination={"device": "sw05", "port": "eth0"},
    )
    root = ET.fromstring(ptouch.build_label_xml(cable, 24, 45, "https://rackdoc.local"))
    font = root.find(f".//{TEXT}fontExt")
    assert _pt_number(font.get("size")) == 5.0
    # 30 mm: a caixa de 0,8 pt nao cabe a esquerda da dobra e desce para 0,4.
    assert ptouch._cell_pt(ptouch._geometry(24, 30)) == 0.4


def test_long_names_fit_without_ellipsis_and_keep_fold_gap():
    from app import ptouch

    cable = _sample_cable(
        source={"device": "ldc-osa-srv-vmhost01", "port": "TenGigabitEthernet1/0/1"},
        destination={"device": "ldc-osa-mbt-sw05", "port": "FortyGigabitEthernet1/1/1"},
    )
    root = ET.fromstring(ptouch.build_label_xml(cable, 24, 45, "https://rackdoc.local"))
    text = "".join(root.itertext())
    for name in ("ldc-osa-srv-vmhost01", "TenGigabitEthernet1/0/1",
                 "ldc-osa-mbt-sw05", "FortyGigabitEthernet1/1/1"):
        assert name in text
    assert "…" not in text
    font = root.find(f".//{TEXT}fontExt")
    size = _pt_number(font.get("size"))
    assert 3.6 <= size <= 5.0
    text_style = _object_style(root, "RackDoc texto")
    # 45 mm: meio em 22,5 mm e folga minima de 2,2 mm, texto em 24,7 mm.
    assert abs(_pt_number(text_style.get("x")) - 24.7 * (72 / 25.4)) <= 0.1


METRICS_JS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "labelMetrics.js"


def _js_eval(body: str) -> dict:
    """Roda a conta da previa (labelMetrics.js) no node e devolve o resultado."""
    node = shutil.which("node")
    if node is None or not METRICS_JS.exists():
        pytest.skip("node ou frontend/src/labelMetrics.js indisponivel")
    script = (
        f"const m = await import({json.dumps(METRICS_JS.as_uri())});\n"
        "const out = {};\n"
        f"{body}\n"
        "console.log(JSON.stringify(out));"
    )
    result = subprocess.run([node, "--input-type=module", "-e", script],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_text_metrics_table_matches_frontend():
    from app import ptouch

    data = _js_eval(
        "out.advances = m.LABEL_ADVANCES;"
        "out.width = m.textWidthMm('ldc-osa-mbt-sw05', 6);"
    )
    assert data["advances"] == ptouch.LABEL_ADVANCES
    assert abs(data["width"] - ptouch.text_width_mm("ldc-osa-mbt-sw05", 6)) < 1e-9


def test_short_cable_same_font_pt_on_screen_and_lbx():
    from app import ptouch

    cable = _sample_cable(
        source={"device": "ldc-osa-fw01", "port": "Gi0/1"},
        destination={"device": "ldc-osa-mbt-sw05", "port": "Gi0/2"},
    )
    lines = ptouch._lines(cable)
    assert lines == ["ldc-osa-fw01", "Gi0/1", "<=>", "ldc-osa-mbt-sw05", "Gi0/2"]

    geo = ptouch._geometry(24, 45)
    width_mm = geo["text_width_pt"] * ptouch.PT_TO_MM
    data = _js_eval(
        f"const lines = {json.dumps(lines)};"
        f"const width = {width_mm!r};"
        "out.pts = [5, 6, 6.5].map((f) => m.fitFontPt("
        "lines, width, f, 2, m.fontCapPt(24, 2)));"
        "out.width6 = m.textWidthMm('ldc-osa-mbt-sw05', 6);"
    )
    screen = data["pts"]
    assert screen == [5, 6, 6.1]

    xml_pts = []
    for font in (5, 6, 6.5):
        root = ET.fromstring(ptouch.build_label_xml(
            cable, 24, 45, "https://rackdoc.local", font=font, qr=9))
        xml_pts.append(_pt_number(root.find(f".//{TEXT}fontExt").get("size")))
        # A Brother nao pode encolher por cima do nosso numero.
        assert root.find(f".//{TEXT}textControl").get("shrink") == "false"

    assert xml_pts == screen
    assert xml_pts == [5.0, 6.0, 6.1]

    # Folga real do texto ate a linha tracejada em 45 x 24 mm: 2,2 mm de caixa
    # mais o respiro que sobra na caixa (nunca menos que 2,2 mm).
    fold6 = 2.2 + (width_mm - data["width6"]) / 2
    assert fold6 >= 2.2


def _csv_rows(payload: bytes) -> list[dict]:
    archive = zipfile.ZipFile(io.BytesIO(payload))
    text = archive.read("conexoes-ptouch.csv").decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def test_font_65_and_qr_11_stay_on_a_safe_cell(client):
    from app import ptouch

    info = client.info
    url = f"/api/connections/{info['connection_id']}/label.lbx"
    response = client.get(url, params={
        "width": 24, "length": 45, "font": 6.5, "qr": 11,
        "origin": "https://rackdoc.local",
    })
    assert response.status_code == 200
    root = ET.fromstring(_open_lbx(response.content).read("label.xml"))
    qr_style = root.find(f".//{BARCODE}qrcodeStyle")
    bar = root.find(f".//{BARCODE}barcodeStyle")
    cell = qr_style.get("cellSize")
    assert cell == bar.get("barWidth")
    cell_pt = _pt_number(cell)
    assert abs(cell_pt / 0.4 - round(cell_pt / 0.4)) < 1e-6
    # 1,2 pt estoura a fita. 10 e 11 mm ficam no degrau de 0,8 pt (~9 mm).
    assert cell == "0.8pt"
    assert ptouch.brother_qr_mm(24, 45, 11) == 9
    assert ptouch.brother_qr_mm(24, 45, 10) == 9
    assert ptouch.brother_qr_mm(18, 45, 11) == 9
    assert ptouch._cell_pt(ptouch._geometry(12, 45, qr=11)) == 0.4
    # A porta longa do cabo de exemplo pode encolher a letra abaixo de 6,5.
    assert _pt_number(root.find(f".//{TEXT}fontExt").get("size")) <= 6.5

    short = _sample_cable(
        source={"device": "fw01", "port": "ens192"},
        destination={"device": "sw05", "port": "eth0"},
    )
    exact = ET.fromstring(ptouch.build_label_xml(
        short, 24, 45, "https://rackdoc.local", font=6.5, qr=9))
    assert _pt_number(exact.find(f".//{TEXT}fontExt").get("size")) == 6.5
    assert exact.find(f".//{BARCODE}qrcodeStyle").get("cellSize") == "0.8pt"
    # Fita de 12 mm: 6,5 pt nao cabe na altura das 5 linhas, desce para 6,0.
    narrow = ET.fromstring(ptouch.build_label_xml(
        short, 12, 45, "https://rackdoc.local", font=6.5, qr=11))
    assert _pt_number(narrow.find(f".//{TEXT}fontExt").get("size")) == 6.0
    assert narrow.find(f".//{BARCODE}qrcodeStyle").get("cellSize") == "0.4pt"

    qr = _object_style(root, "RackDoc QR")
    divider = _object_style(root, "RackDoc divisoria")
    center = _pt_number(divider.get("x")) + _pt_number(divider.get("width")) / 2
    gap_pt = _fold_gap_mm(45) * (72 / 25.4)
    qr_right = _pt_number(qr.get("x")) + _pt_number(qr.get("width"))
    paper = root.find(f".//{STYLE}paper")
    tape_pt = _pt_number(paper.get("width"))
    tape_margin = _pt_number(paper.get("marginLeft"))
    qr_top = _pt_number(qr.get("y"))
    qr_bottom = qr_top + _pt_number(qr.get("height"))
    assert qr_right <= center - gap_pt + 0.05
    assert qr_top >= tape_margin - 0.05
    assert qr_bottom <= tape_pt - tape_margin + 0.05


def test_batch_zip_includes_only_requested_ids(client):
    from app.models import Connection, DeviceInterface
    from tests.conftest import TestingSession

    db = TestingSession()
    extra_id = None
    try:
        device_id = client.info["device_id"]
        left = DeviceInterface(device_id=device_id, name="eth-lote-a", interface_type="ethernet")
        right = DeviceInterface(device_id=device_id, name="eth-lote-b", interface_type="ethernet")
        db.add_all([left, right])
        db.flush()
        extra = Connection(
            source_interface_id=left.id,
            destination_interface_id=right.id,
            medium="copper",
            label="SOMENTE-EXTRA",
            public_token="99999999-9999-9999-9999-999999999999",
        )
        db.add(extra)
        db.commit()
        extra_id = extra.id
        wanted = client.info["connection_id"]
        one = client.get("/api/connections/labels/ptouch-batch.zip", params={
            "ids": str(wanted), "width": 24, "length": 45, "font": 6.5, "qr": 9,
            "origin": "https://rackdoc.local",
        })
        assert one.status_code == 200
        rows = _csv_rows(one.content)
        assert [row["id"] for row in rows] == [str(wanted)]
        assert all(row["label"] != "SOMENTE-EXTRA" for row in rows)
        label = zipfile.ZipFile(io.BytesIO(one.content))
        sample = next(name for name in label.namelist() if name.startswith("etiquetas/"))
        root = ET.fromstring(zipfile.ZipFile(io.BytesIO(label.read(sample))).read("label.xml"))
        assert root.find(f".//{BARCODE}qrcodeStyle").get("cellSize") == "0.8pt"

        both = client.get("/api/connections/labels/ptouch-batch.zip", params={
            "ids": f"{wanted},{extra_id}", "origin": "https://rackdoc.local",
        })
        assert {row["id"] for row in _csv_rows(both.content)} == {str(wanted), str(extra_id)}
    finally:
        if extra_id is not None:
            obj = db.get(Connection, extra_id)
            if obj is not None:
                db.delete(obj)
                db.commit()
            for name in ("eth-lote-a", "eth-lote-b"):
                iface = db.query(DeviceInterface).filter_by(
                    device_id=client.info["device_id"], name=name).one_or_none()
                if iface is not None:
                    db.delete(iface)
            db.commit()
        db.close()

