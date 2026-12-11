"""Geracao de etiquetas Brother P-touch (.lbx) para o RackDoc.

O formato .lbx e um ZIP com dois XML: ``label.xml`` (layout) e ``prop.xml``
(metadados). Este modulo monta os dois com a biblioteca padrao do Python, sem
dependencias novas. O esquema segue o namespace publico
``http://schemas.brother.info/ptouch/2007/lbx/...`` (P-touch Editor 5.x/6.x).

Fita TZe suportada: 12, 18 e 24 mm (largura da etiqueta). O comprimento e livre
entre 30 e 100 mm; a geometria (QR, divisoria, texto e fonte) e recalculada em
milimetros para cada combinacao.

PONTOS DE AJUSTE QUANDO HOUVER UM MODELO REAL
---------------------------------------------
1. ``PRINTER_ID`` / ``PRINTER_NAME``: a rotuladora do usuario e a PT-E550W
   (180 dpi, fita TZe). O printerID abaixo e o da PT-P710BT, usado como
   referencia publica do formato; se o P-touch Editor reclamar do modelo, abra
   um .lbx salvo na PT-E550W e copie printerID/printerName/margens de
   ``style:paper`` para ``TAPES``/``_paper_xml``.
2. ``TAPES``: largura, margem e codigo ``format`` por fita. Confira com o molde
   real (261 = 24 mm, 260 = 18 mm, 259 = 12 mm).
3. ``GENERATOR``: algumas versoes do P-touch Editor rejeitam arquivos de
   terceiros. Mantemos o valor do proprio Brother por compatibilidade; nao e
   uma declaracao de autoria.
4. O QR e desenhado pelo P-touch Editor (objeto ``barcode:barcode`` com
   ``protocol="QRCODE"``); nao geramos imagem de QR no servidor.
"""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
import zipfile
from datetime import datetime, timezone
from urllib.parse import urlsplit
from xml.sax.saxutils import escape, quoteattr

MM_TO_PT = 72.0 / 25.4
PT_TO_MM = 25.4 / 72
TAPE_MARGIN_PT = 5.6
MIN_LENGTH_MM = 30.0
MAX_LENGTH_MM = 100.0
DEFAULT_TAPE = 24
DEFAULT_LENGTH = 45.0
DEFAULT_FONT = 5.0
DEFAULT_QR = 9.0
FONT_CHOICES = (5.0, 6.0, 6.5)
QR_CHOICES = (9.0, 10.0, 11.0)
MIN_FONT_PT = 2.0
# Respiro tecnico e folga minima do texto ate a linha da dobra, em milimetros.
# A MESMA conta esta em frontend/src/labelMetrics.js.
TEXT_SAFETY_MM = 0.05
TEXT_MIN_FOLD_MM = 2.2
LINE_HEIGHT_EM = 0.75

# Avanco da Arial/Helsinki Bold em 1/1000 em, ASCII 32..126.
# MESMA tabela de frontend/src/labelMetrics.js (LABEL_ADVANCES).
LABEL_ADVANCES = [
    278, 333, 474, 556, 556, 889, 722, 278, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
    975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
    333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
    611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584,
]
FALLBACK_ADVANCE = 556

# Fita TZe: largura da fita, margem lateral e codigo do formato no P-touch.
TAPES = {
    12: {"width_pt": 33.6, "margin_pt": 2.8, "format": 259},
    18: {"width_pt": 51.2, "margin_pt": 3.2, "format": 260},
    24: {"width_pt": 68.0, "margin_pt": 8.4, "format": 261},
}

# Rotuladora do usuario: Brother PT-E550W, fita TZe 24 mm, 180 dpi.
PRINTER_ID = 30256
PRINTER_NAME = "Brother PT-E550W"
GENERATOR = "com.brother.PtouchEditor"

NS = {
    "pt": "http://schemas.brother.info/ptouch/2007/lbx/main",
    "style": "http://schemas.brother.info/ptouch/2007/lbx/style",
    "text": "http://schemas.brother.info/ptouch/2007/lbx/text",
    "draw": "http://schemas.brother.info/ptouch/2007/lbx/draw",
    "image": "http://schemas.brother.info/ptouch/2007/lbx/image",
    "barcode": "http://schemas.brother.info/ptouch/2007/lbx/barcode",
    "database": "http://schemas.brother.info/ptouch/2007/lbx/database",
    "table": "http://schemas.brother.info/ptouch/2007/lbx/table",
    "cable": "http://schemas.brother.info/ptouch/2007/lbx/cable",
}


def _pt(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{text}pt"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize(tape, length) -> tuple[int, float]:
    """Snap da fita para 12/18/24 mm e limite do comprimento em 30..100 mm."""
    try:
        width = int(round(float(tape)))
    except (TypeError, ValueError):
        width = DEFAULT_TAPE
    if width not in TAPES:
        width = min(TAPES, key=lambda value: abs(value - width))
    try:
        size = float(length)
    except (TypeError, ValueError):
        size = DEFAULT_LENGTH
    size = max(MIN_LENGTH_MM, min(MAX_LENGTH_MM, size))
    return width, round(size, 2)


def _snap_choice(value, choices: tuple[float, ...], default: float) -> float:
    try:
        size = float(value)
    except (TypeError, ValueError):
        return default
    for choice in choices:
        if abs(size - choice) < 0.05:
            return choice
    return default


def normalize_font(value) -> float:
    """Aceita so 5, 6 ou 6,5 pt. Qualquer outro valor volta ao padrao de 5."""
    return _snap_choice(value, FONT_CHOICES, DEFAULT_FONT)


def normalize_qr(value) -> float:
    """Aceita so 9, 10 ou 11 mm. Qualquer outro valor volta ao padrao de 9."""
    return _snap_choice(value, QR_CHOICES, DEFAULT_QR)


def clean_origin(value: str) -> str:
    """Valida a origem usada no QR: somente http/https, sem caminho ou query.

    A origem entra na URL publica da etiqueta; aceitar texto livre permitiria
    ``javascript:``, quebra de linha ou redirecionamento para outro host. Devolve
    ``esquema://host[:porta]`` normalizado ou levanta ``ValueError``.
    """
    text = str(value or "")
    if "\\" in text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError("origem com caracteres invalidos")
    text = text.strip()
    if not text:
        raise ValueError("origem vazia")
    if len(text) > 255:
        raise ValueError("origem longa demais")
    parts = urlsplit(text)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("origem deve usar http ou https")
    if not parts.netloc or "@" in parts.netloc or " " in parts.netloc:
        raise ValueError("origem sem host valido")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("origem nao pode ter caminho, query ou fragmento")
    if not parts.hostname:
        raise ValueError("origem sem host valido")
    return f"{parts.scheme.lower()}://{parts.netloc}"


def text_width_mm(text: str, pt: float) -> float:
    """Largura real do texto em milimetros, pela tabela unica da Arial Bold."""
    units = 0
    for char in str(text or ""):
        code = ord(char)
        units += LABEL_ADVANCES[code - 32] if 32 <= code <= 126 else FALLBACK_ADVANCE
    return (units / 1000.0) * pt * PT_TO_MM


def font_cap_pt(tape: int, margin_mm: float, line_count: int = 5) -> float:
    """Teto da letra pela altura: as 5 linhas precisam caber na fita."""
    pitch_mm = (tape - margin_mm * 2) / max(1, line_count)
    return math.floor((pitch_mm / (LINE_HEIGHT_EM * PT_TO_MM)) * 10 + 1e-9) / 10


def _geometry(tape: int = DEFAULT_TAPE, length: float = DEFAULT_LENGTH,
              font: float = DEFAULT_FONT, qr: float = DEFAULT_QR) -> dict:
    tape, length = normalize(tape, length)
    font_pt = normalize_font(font)
    qr_mm = normalize_qr(qr)
    tape_cfg = TAPES[tape]
    tape_pt = tape_cfg["width_pt"]
    length_pt = length * MM_TO_PT
    # Etiqueta dobrada no meio, calibrada na regua do P-touch Editor:
    # divisoria em 50% e folga de ~2,7 mm (45 mm), 3,0 mm (50 mm), 3,3 mm (55 mm).
    margin_mm = 2.0
    divider_mm = length / 2
    fold_gap_mm = round(max(2.4, min(3.5, length * 0.06)), 2)
    half_inner_mm = max(4.0, divider_mm - margin_mm - fold_gap_mm)
    divider_pt = length_pt / 2
    fold_gap_pt = fold_gap_mm * MM_TO_PT
    # Texto com folga minima de 2,2 mm da dobra, como na previa web.
    text_left_pt = divider_pt + TEXT_MIN_FOLD_MM * MM_TO_PT
    text_right_pt = length_pt - margin_mm * MM_TO_PT
    return {
        "tape": tape,
        "length": length,
        "tape_pt": tape_pt,
        "length_pt": length_pt,
        "margin_mm": margin_mm,
        "margin_pt": tape_cfg["margin_pt"],
        "background_y_pt": tape_cfg["margin_pt"],
        "background_height_pt": tape_pt - tape_cfg["margin_pt"] * 2,
        "format": tape_cfg["format"],
        "fold_gap_mm": fold_gap_mm,
        "fold_gap_pt": fold_gap_pt,
        "half_inner_mm": half_inner_mm,
        "half_inner_pt": half_inner_mm * MM_TO_PT,
        "divider_pt": divider_pt,
        "text_left_pt": text_left_pt,
        "text_width_pt": text_right_pt - text_left_pt,
        # font_pt e o tamanho pedido (5 / 6 / 6,5), nao o teto antigo por fita.
        "font_pt": font_pt,
        "qr_mm": qr_mm,
        "max_font_pt": font_pt,
        "min_font_pt": MIN_FONT_PT,
        "height_cap_pt": font_cap_pt(tape, margin_mm),
    }


def _uniform_font_pt(geo: dict, lines: list[str]) -> float:
    """Uma fonte para as 5 linhas, igual a previa web.

    Parte do tamanho pedido (limitado pela altura da fita) e desce em passos
    de 0,1 pt ate a linha mais larga caber na metade direita. Este numero vai
    para o label.xml; a tela usa a mesma tabela e devolve o mesmo valor.
    """
    available = max(0.0, geo["text_width_pt"] * PT_TO_MM - TEXT_SAFETY_MM)
    cap = min(float(geo["font_pt"]), geo.get("height_cap_pt", geo["font_pt"]))
    pt = math.floor(cap * 10 + 1e-9) / 10
    while pt > float(geo["min_font_pt"]) and any(
        text_width_mm(line, pt) > available for line in lines if line
    ):
        pt = round(pt - 0.1, 1)
    return max(float(geo["min_font_pt"]), round(pt, 1))


def _lines(cable: dict) -> list[str]:
    source = cable.get("source") or {}
    destination = cable.get("destination") or {}
    return [
        source.get("device") or "—",
        source.get("port") or "—",
        "<=>",
        destination.get("device") or "—",
        destination.get("port") or "—",
    ]


def qr_url(cable: dict, origin: str) -> str:
    base = (origin or "").rstrip("/")
    return f"{base}/connection/{cable.get('public_token', '')}"


def _object_style(x: float, y: float, width: float, height: float, name: str,
                  pen_style: str = "NULL", pen_width: float = 0.5) -> str:
    return (
        f'<pt:objectStyle x={quoteattr(_pt(x))} y={quoteattr(_pt(y))} '
        f'width={quoteattr(_pt(width))} height={quoteattr(_pt(height))} '
        'backColor="#FFFFFF" backPrintColorNumber="0" ropMode="COPYPEN" '
        'angle="0" anchor="TOPLEFT" flip="NONE">'
        f'<pt:pen style="{pen_style}" widthX={quoteattr(_pt(pen_width))} '
        f'widthY={quoteattr(_pt(pen_width))} color="#000000" printColorNumber="1"/>'
        '<pt:brush style="NULL" color="#000000" printColorNumber="1" id="0"/>'
        f'<pt:expanded objectName={quoteattr(name)} ID="0" lock="0" '
        'templateMergeTarget="LABELLIST" templateMergeType="NONE" '
        'templateMergeID="0" linkStatus="NONE" linkID="0"/>'
        "</pt:objectStyle>"
    )


def _string_item(char_len: int, font_size: str, org_size: str) -> str:
    return (
        f'<text:stringItem charLen="{char_len}"><text:ptFontInfo>'
        '<text:logFont name="Helsinki" width="0" italic="false" weight="700" '
        'charSet="0" pitchAndFamily="2"/>'
        f'<text:fontExt effect="NOEFFECT" underline="0" strikeout="0" size="{font_size}" '
        f'orgSize="{org_size}" textColor="#000000" textPrintColorNumber="1"/>'
        "</text:ptFontInfo></text:stringItem>"
    )


def _text_object(geo: dict, lines: list[str]) -> str:
    font_pt = _uniform_font_pt(geo, lines)
    size = _pt(font_pt)
    org_size = _pt(font_pt * 3.6)
    # Um stringItem por linha, intercalado por um de quebra (1 caractere) —
    # mesma estrutura que o P-touch Editor grava.
    parts = []
    for index, line in enumerate(lines):
        parts.append(_string_item(len(line), size, org_size))
        if index < len(lines) - 1:
            parts.append(_string_item(1, size, org_size))
    items = "".join(parts)
    data = escape("\n".join(lines))
    return (
        "<text:text>"
        + _object_style(geo["text_left_pt"], geo["background_y_pt"], geo["text_width_pt"],
                        geo["background_height_pt"], "RackDoc texto")
        + '<text:ptFontInfo><text:logFont name="Helsinki" width="0" italic="false" '
        'weight="700" charSet="0" pitchAndFamily="2"/>'
        f'<text:fontExt effect="NOEFFECT" underline="0" strikeout="0" size="{size}" '
        f'orgSize="{org_size}" textColor="#000000" textPrintColorNumber="1"/>'
        "</text:ptFontInfo>"
        '<text:textControl control="FIXEDFRAME" clipFrame="false" aspectNormal="true" '
        'shrink="false" autoLF="false" avoidImage="false"/>'
        '<text:textAlign horizontalAlignment="CENTER" verticalAlignment="CENTER" '
        'inLineAlignment="BASELINE"/>'
        f'<text:textStyle vertical="false" nullBlock="false" charSpace="0" lineSpace="0" '
        f'orgPoint="{size}" combinedChars="false"/>'
        f"<pt:data>{data}</pt:data>"
        + items
        + "</text:text>"
    )


# Degraus de modulo na PT-E550W (180 dpi = 0,4 pt por ponto). O Editor ignora
# a caixa e arredonda cellSize para cima nesses degraus. 0,8 pt desenha o
# quadrado escuro de ~33 modulos em ~9 mm. 1,2 pt estourou a fita de 18 mm.
# A caixa posicionada inclui a margem branca (~41 celulas). So entra um degrau
# cujo quadrado escuro nao passa do pedido (com folga de 0,35 mm, para 0,8 pt
# contar como 9 mm) e cuja caixa cabe na fita e a esquerda da dobra.
_CELL_STEP = 0.4
_QR_BOX_CELLS = 41
_QR_DARK_CELLS = 33
_QR_DARK_SLACK_MM = 0.35


def _dark_mm(cell: float) -> float:
    return _QR_DARK_CELLS * cell / MM_TO_PT


def _cell_pt(geo: dict) -> float:
    left_start = max(TAPE_MARGIN_PT, geo["margin_mm"] * MM_TO_PT)
    left_end = geo["divider_pt"] - geo["fold_gap_pt"]
    limit = min(geo["background_height_pt"], max(0.0, left_end - left_start))
    requested = geo["qr_mm"]
    best = _CELL_STEP
    cell = _CELL_STEP
    while cell <= 2.0 + 1e-9:
        box = _QR_BOX_CELLS * cell
        if box <= limit + 0.05 and _dark_mm(cell) <= requested + _QR_DARK_SLACK_MM:
            best = round(cell, 1)
            cell = round(cell + _CELL_STEP, 1)
        else:
            break
    return best


def brother_qr_mm(tape: int = DEFAULT_TAPE, length: float = DEFAULT_LENGTH,
                  qr: float = DEFAULT_QR) -> int:
    """Milimetros do quadrado escuro que o P-touch Editor desenha de fato."""
    return round(_dark_mm(_cell_pt(_geometry(tape, length, qr=qr))))


def _qr_box(geo: dict) -> dict:
    cell = _cell_pt(geo)
    box = _QR_BOX_CELLS * cell
    left_start = max(TAPE_MARGIN_PT, geo["margin_mm"] * MM_TO_PT)
    left_end = geo["divider_pt"] - geo["fold_gap_pt"]
    left_center = (left_start + left_end) / 2
    return {
        "cell": cell,
        "box": box,
        "x": left_center - box / 2,
        "y": (geo["tape_pt"] - box) / 2,
    }


def _qr_object(geo: dict, url: str) -> str:
    box = _qr_box(geo)
    cell = _pt(box["cell"])
    return (
        "<barcode:barcode>"
        + _object_style(box["x"], box["y"], box["box"], box["box"], "RackDoc QR")
        + '<barcode:barcodeStyle protocol="QRCODE" lengths="'
        + str(len(url))
        + f'" zeroFill="false" barWidth="{cell}" barRatio="1:3" humanReadable="false" '
        'humanReadableAlignment="LEFT" checkDigit="true" autoLengths="false" '
        'margin="false" sameLengthBar="false" bearerBar="false"/>'
        + f'<barcode:qrcodeStyle model="2" eccLevel="15%" cellSize="{cell}" mbcs="932" '
        'removeCharKind="0" removeCharString="" joint="1" jointSpace="8" '
        'jointVertically="false" version="auto" changeVersionDrag="false"/>'
        f"<pt:data>{escape(url)}</pt:data>"
        "</barcode:barcode>"
    )


def _divider_object(geo: dict) -> str:
    x = geo["divider_pt"]
    top = geo["background_y_pt"] + 2.0
    bottom = geo["background_y_pt"] + geo["background_height_pt"] - 2.0
    points = f"{_pt(x)},{_pt(top)} {_pt(x)},{_pt(bottom)}"
    return (
        "<draw:poly>"
        + _object_style(x - 0.2, geo["background_y_pt"], 0.4, geo["background_height_pt"],
                        "RackDoc divisoria", pen_style="DOT", pen_width=0.3)
        + '<draw:polyStyle shape="LINE" arrowBegin="ROUND" arrowEnd="ROUND">'
        + f'<draw:polyOrgPos x={quoteattr(_pt(x - 0.2))} '
        f'y={quoteattr(_pt(geo["background_y_pt"]))} '
        f'width="0.4pt" height={quoteattr(_pt(geo["background_height_pt"]))}/>'
        + f'<draw:polyLinePoints points="{points}"/>'
        + "</draw:polyStyle></draw:poly>"
    )


def build_label_xml(cable: dict, tape: int = DEFAULT_TAPE, length: float = DEFAULT_LENGTH,
                    origin: str = "", font: float = DEFAULT_FONT,
                    qr: float = DEFAULT_QR) -> str:
    geo = _geometry(tape, length, font, qr)
    header = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<pt:document'
        + "".join(f' xmlns:{prefix}="{uri}"' for prefix, uri in NS.items())
        + f' version="1.10" generator="{GENERATOR}">'
    )
    paper = (
        '<pt:body currentSheet="Sheet 1" direction="LTR"><style:sheet name="Sheet 1">'
        f'<style:paper media="0" width="{_pt(geo["tape_pt"])}" '
        f'height={quoteattr(_pt(geo["length_pt"]))} '
        f'marginLeft="{_pt(geo["margin_pt"])}" marginTop="5.6pt" '
        f'marginRight="{_pt(geo["margin_pt"])}" marginBottom="5.6pt" '
        'orientation="landscape" autoLength="false" monochromeDisplay="true" '
        'printColorDisplay="false" printColorsID="0" paperColor="#FFFFFF" '
        f'paperInk="#000000" split="1" format="{geo["format"]}" backgroundTheme="0" '
        f'printerID="{PRINTER_ID}" printerName="{PRINTER_NAME}"/>'
        '<style:cutLine regularCut="0pt" freeCut=""/>'
        f'<style:backGround x="5.6pt" y="{_pt(geo["background_y_pt"])}" '
        f'width={quoteattr(_pt(geo["length_pt"] - TAPE_MARGIN_PT * 2))} '
        f'height="{_pt(geo["background_height_pt"])}" brushStyle="NULL" brushId="0" '
        'userPattern="NONE" userPatternId="0" color="#000000" printColorNumber="1" '
        'backColor="#FFFFFF" backPrintColorNumber="0"/>'
        "<pt:objects>"
    )
    body = (
        _qr_object(geo, qr_url(cable, origin))
        + _divider_object(geo)
        + _text_object(geo, _lines(cable))
        + "</pt:objects></style:sheet></pt:body></pt:document>"
    )
    return header + paper + body


def build_prop_xml(cable: dict) -> str:
    now = _now()
    title = cable.get("label") or f"Cabo {cable.get('id', '')}"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<meta:properties xmlns:meta="http://schemas.brother.info/ptouch/2007/lbx/meta" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/">'
        f"<meta:appName>{GENERATOR}</meta:appName>"
        f"<dc:title>{escape(str(title))}</dc:title>"
        "<dc:subject/><dc:creator>RackDoc</dc:creator><meta:keyword/>"
        "<dc:description/><meta:template/>"
        f"<dcterms:created>{now}</dcterms:created>"
        f"<dcterms:modified>{now}</dcterms:modified>"
        "<meta:lastPrinted/><meta:modifiedBy/>"
        "<meta:revision>1</meta:revision><meta:editTime>0</meta:editTime>"
        "<meta:numPages>1</meta:numPages><meta:numWords>0</meta:numWords>"
        "<meta:numChars>0</meta:numChars><meta:security>0</meta:security>"
        "</meta:properties>"
    )


def build_lbx(cable: dict, tape: int = DEFAULT_TAPE, length: float = DEFAULT_LENGTH,
              origin: str = "", font: float = DEFAULT_FONT, qr: float = DEFAULT_QR) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("label.xml", build_label_xml(cable, tape, length, origin, font, qr))
        archive.writestr("prop.xml", build_prop_xml(cable))
    return buffer.getvalue()


def slug(value: str, fallback: str = "cabo") -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-._")
    return text[:60] or fallback


def label_filename(cable: dict, tape: int = DEFAULT_TAPE, length: float = DEFAULT_LENGTH) -> str:
    tape, length = normalize(tape, length)
    end = cable.get("destination") or {}
    name = cable.get("label") or f"cabo-{cable.get('id', '')}"
    return (f"{slug(name, 'cabo')}-"
            f"{slug(end.get('device'), 'destino')}-{length:g}x{tape}mm.lbx")


_NUMERIC = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(value):
    """Neutraliza formula de planilha sem mexer em numeros reais.

    Células de texto que comecam com ``=``, ``+``, ``-``, ``@``, tab ou CR sao
    prefixadas com apostrofo, como o Excel/LibreOffice esperam para tratar o
    conteudo como texto. Valores numericos (inclusive negativos) passam intactos.
    """
    if value is None:
        return ""
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return value
    text = str(value)
    probe = text.lstrip()
    if probe and probe[0] in _FORMULA_PREFIXES and not _NUMERIC.fullmatch(probe):
        return "'" + text
    return text


def csv_bytes(cables: list[dict], origin: str, tape: int = DEFAULT_TAPE,
              length: float = DEFAULT_LENGTH) -> bytes:
    tape, length = normalize(tape, length)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([_csv_cell(header) for header in [
        "id", "label", "medium", "qr_url", "tape_mm", "length_mm",
        "source_device", "source_port",
        "destination_device", "destination_port",
        "label_text_5lines",
    ]])
    for cable in cables:
        writer.writerow([_csv_cell(cell) for cell in [
            cable.get("id", ""),
            cable.get("label", ""),
            cable.get("medium", ""),
            qr_url(cable, origin),
            tape,
            f"{length:g}",
            (cable.get("source") or {}).get("device", ""),
            (cable.get("source") or {}).get("port", ""),
            (cable.get("destination") or {}).get("device", ""),
            (cable.get("destination") or {}).get("port", ""),
            "\n".join(_lines(cable)),
        ]])
    # BOM para o Excel abrir os acentos corretamente; o P-touch Editor tambem lê.
    return out.getvalue().encode("utf-8-sig")


TEMPLATE_CABLE = {
    "id": 0,
    "label": "MODELO",
    "medium": "",
    "public_token": "00000000-0000-0000-0000-000000000000",
    "source": {"device": "<origem.equipamento>", "port": "<origem.porta>"},
    "destination": {"device": "<destino.equipamento>", "port": "<destino.porta>"},
}


def unique_label_names(cables: list[dict], tape: int = DEFAULT_TAPE,
                       length: float = DEFAULT_LENGTH) -> list[str]:
    """Nomes unicos dentro de ``etiquetas/`` para cabos com mesmo rotulo/destino."""
    used: set[str] = set()
    names: list[str] = []
    for index, cable in enumerate(cables):
        name = label_filename(cable, tape, length)
        if name in used:
            stem = name[:-4]
            suffix = cable.get("id") or index + 1
            name = f"{stem}-{suffix}.lbx"
            attempt = 2
            while name in used:
                name = f"{stem}-{suffix}-{attempt}.lbx"
                attempt += 1
        used.add(name)
        names.append(name)
    return names


def build_batch_zip(cables: list[dict], tape: int = DEFAULT_TAPE,
                    length: float = DEFAULT_LENGTH, origin: str = "",
                    font: float = DEFAULT_FONT, qr: float = DEFAULT_QR) -> bytes:
    tape, length = normalize(tape, length)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("conexoes-ptouch.csv", csv_bytes(cables, origin, tape, length))
        archive.writestr(f"modelo-etiqueta-{length:g}x{tape}mm.lbx",
                         build_lbx(TEMPLATE_CABLE, tape, length, origin, font, qr))
        for cable, name in zip(cables, unique_label_names(cables, tape, length)):
            archive.writestr(f"etiquetas/{name}", build_lbx(cable, tape, length, origin, font, qr))
        archive.writestr(
            "LEIA-ME.txt",
            "RackDoc - pacote P-touch\r\n"
            "=========================\r\n"
            f"Etiquetas: {length:g} x {tape} mm (fita TZe de {tape} mm).\r\n"
            "1. Abra o P-touch Editor e crie um novo layout para a fita TZe correspondente.\r\n"
            "2. Arquivo > Banco de dados > Conectar e escolha conexoes-ptouch.csv.\r\n"
            "3. Arraste os campos para a etiqueta, ou abra um arquivo de etiquetas/.\r\n"
            "4. O QR ja aponta para a pagina publica da conexao no RackDoc.\r\n"
            "5. Se a sua rotuladora nao for PT-E550W, ajuste PRINTER_ID/PRINTER_NAME\r\n"
            "   em backend/app/ptouch.py ou salve um .lbx como molde e copie os\r\n"
            "   atributos de style:paper.\r\n",
        )
    return buffer.getvalue()
