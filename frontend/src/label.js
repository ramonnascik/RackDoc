// Etiqueta de cabo do RackDoc: geometria em milimetros, QR vetorial e ajuste de texto.
// Sem dependencia de servico externo: o QR vem do pacote `qrcode` (matriz de modulos).
import QRCode from 'qrcode';
import {
  PT_TO_MM, TEXT_MIN_FOLD_MM, TEXT_SAFETY_MM,
  fitFontPt, fontCapPt, textWidthMm,
} from './labelMetrics.js';

export { PT_TO_MM, TEXT_MIN_FOLD_MM, TEXT_SAFETY_MM, fitFontPt, fontCapPt, textWidthMm };

export const TAPE_WIDTHS = [12, 18, 24];
export const LENGTH_PRESETS = [45, 50, 55, 65];
export const FONT_CHOICES = [5, 6, 6.5];
export const QR_CHOICES = [9, 10, 11];
export const DEFAULT_TAPE = 24;
export const DEFAULT_LENGTH = 45;
export const DEFAULT_FONT = 5;
export const DEFAULT_QR = 9;
export const MIN_LENGTH = 30;
export const MAX_LENGTH = 100;

const PT_PER_MM = 72 / 25.4;
// Altura imprimivel da fita, em pontos Brother (width_pt - 2 * margin_pt).
const TAPE_PRINTABLE_PT = { 12: 28, 18: 44.8, 24: 51.2 };
const QR_BOX_CELLS = 41;
const QR_DARK_CELLS = 33;
const QR_DARK_SLACK_MM = 0.35;

// Prefixos longos primeiro: TenGigabitEthernet nao pode casar como GigabitEthernet.
export const INTERFACE_ABBREVIATIONS = [
  ['TwentyFiveGigE', 'Twe'],
  ['HundredGigE', 'Hu'],
  ['FortyGigabitEthernet', 'Fo'],
  ['TenGigabitEthernet', 'Te'],
  ['XGigabitEthernet', 'XGi'],
  ['GigabitEthernet', 'Gi'],
  ['FastEthernet', 'Fa'],
];

export function abbreviateInterface(name) {
  if (!name) return name;
  for (const [from, to] of INTERFACE_ABBREVIATIONS) {
    if (name.startsWith(from)) return to + name.slice(from.length);
  }
  return name;
}

export function clampLength(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return DEFAULT_LENGTH;
  return Math.min(MAX_LENGTH, Math.max(MIN_LENGTH, Math.round(number)));
}

export function normalizeTape(value) {
  const number = Number(value);
  return TAPE_WIDTHS.includes(number) ? number : DEFAULT_TAPE;
}

function snapChoice(value, choices, fallback) {
  const number = Number(value);
  const match = choices.find((choice) => Math.abs(choice - number) < 0.05);
  return match ?? fallback;
}

export function normalizeFont(value) {
  return snapChoice(value, FONT_CHOICES, DEFAULT_FONT);
}

export function normalizeQr(value) {
  return snapChoice(value, QR_CHOICES, DEFAULT_QR);
}

function printableMm(tape) {
  return TAPE_PRINTABLE_PT[tape] / PT_PER_MM;
}

function leftWidthPt(length) {
  const foldGap = Math.max(2.4, Math.min(3.5, Number((length * 0.06).toFixed(2))));
  const leftStart = Math.max(5.6, 2 * PT_PER_MM);
  const leftEnd = (length * PT_PER_MM) / 2 - foldGap * PT_PER_MM;
  return Math.max(0, leftEnd - leftStart);
}

// Maior degrau de 0,4 pt cujo QR do P-touch (modulos + margem branca) cabe
// na fita e a esquerda da dobra, sem passar do tamanho pedido.
export function lbxCellPt(tapeMm, lengthMm, qrMm = DEFAULT_QR) {
  const tape = normalizeTape(tapeMm);
  const length = clampLength(lengthMm);
  const requested = normalizeQr(qrMm);
  const limit = Math.min(TAPE_PRINTABLE_PT[tape], leftWidthPt(length));
  let best = 0.4;
  let cell = 0.4;
  while (cell <= 2.01) {
    const box = QR_BOX_CELLS * cell;
    const dark = (QR_DARK_CELLS * cell) / PT_PER_MM;
    if (box <= limit + 0.05 && dark <= requested + QR_DARK_SLACK_MM) {
      best = cell;
      cell = Math.round((cell + 0.4) * 10) / 10;
    } else {
      break;
    }
  }
  return best;
}

export function brotherQrMm(tapeMm, lengthMm, qrMm = DEFAULT_QR) {
  return Math.round((QR_DARK_CELLS * lbxCellPt(tapeMm, lengthMm, qrMm)) / PT_PER_MM);
}

export function formatMeasure(value) {
  const rounded = Math.round(Number(value) * 10) / 10;
  const text = Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
  return text.replace('.', ',');
}

// Geometria unica para tela, SVG, PNG 300 DPI e impressao.
// `tape` e a largura da fita TZe; `length` e o corte. A divisoria fica em 50%.
// A letra e o QR partem do que a pessoa escolheu. So encolhem se nao cabem
// na metade direita (texto) ou na metade esquerda / altura imprimivel (QR).
export function labelGeometry(tapeMm = DEFAULT_TAPE, lengthMm = DEFAULT_LENGTH, options = {}) {
  const tape = normalizeTape(tapeMm);
  const length = clampLength(lengthMm);
  const fontPt = normalizeFont(options.font ?? DEFAULT_FONT);
  const qrRequested = normalizeQr(options.qr ?? DEFAULT_QR);
  const margin = 2.0;
  const divider = length / 2;
  const foldGap = Math.max(2.4, Math.min(3.5, Number((length * 0.06).toFixed(2))));
  const halfInner = Math.max(4, divider - margin - foldGap);
  const availableW = Math.max(0, divider - foldGap - margin);
  const qr = Math.min(qrRequested, availableW, printableMm(tape));
  const qrCenterX = (margin + (divider - foldGap)) / 2;
  // Texto com folga minima de 2,2 mm da dobra e 2,0 mm da borda direita:
  // e a largura inteira disponivel, sem a folga de 0,8 mm que colava na linha.
  const textLeft = divider + TEXT_MIN_FOLD_MM;
  const textRight = length - margin;
  return {
    tape, length, margin, divider, foldGap, halfInner,
    qrRequested, qr,
    qrX: qrCenterX - qr / 2, qrY: (tape - qr) / 2,
    textLeft, textRight, textWidth: textRight - textLeft,
    fontPt, maxPt: fontPt, minPt: 2,
    heightCapPt: fontCapPt(tape, margin),
    pxW: Math.round((length / 25.4) * 300),
    pxH: Math.round((tape / 25.4) * 300),
  };
}

export function labelLines(cable, { abbreviate = false } = {}) {
  const src = cable?.source || {};
  const dst = cable?.destination || {};
  const port = (value) => (abbreviate ? abbreviateInterface(value) : value);
  return [
    src.device || '—',
    port(src.port) || '—',
    '<=>',
    dst.device || '—',
    port(dst.port) || '—',
  ];
}

// Largura do texto pela tabela unica da Arial/Helsinki Bold. A tela, o PNG,
// a impressao e o .lbx usam exatamente esta conta, em passos de 0,1 pt.
function measure(text, pt) {
  return textWidthMm(text, pt);
}

// Reduz so a linha que nao cabe, ate o piso legivel; depois aplica reticencias.
export function fitLine(text, availMm, { minPt = 3.6, maxPt = 5 } = {}) {
  const limit = Math.max(0, availMm - TEXT_SAFETY_MM);
  for (let pt = maxPt; pt >= minPt; pt -= 0.1) {
    if (measure(text, pt) <= limit) return { text, pt: Number(pt.toFixed(1)) };
  }
  let cut = text;
  while (cut.length > 4 && measure(cut + '…', minPt) > limit) cut = cut.slice(0, -1);
  return { text: cut === text ? text : cut + '…', pt: minPt };
}

// Uma unica fonte para as 5 linhas, partindo do tamanho pedido. A altura da
// fita limita o ponto de partida (5 linhas dentro da area imprimivel) e a
// largura encolhe em passos de 0,1 pt so o necessario. O mesmo numero vai para
// a dica, o SVG, o PNG, a impressao e o label.xml da Brother.
export function layoutLines(cable, geo, options = {}) {
  const lines = labelLines(cable, options);
  const pitchMm = (geo.tape - geo.margin * 2) / Math.max(1, lines.length);
  const capPt = geo.heightCapPt ?? fontCapPt(geo.tape, geo.margin, lines.length);
  const pt = fitFontPt(lines, geo.textWidth, geo.fontPt, geo.minPt, capPt);
  const limit = Math.max(0, geo.textWidth - TEXT_SAFETY_MM);
  return {
    pt: Math.round(pt * 10) / 10,
    pitchMm,
    lines: lines.map((line) => {
      if (measure(line, pt) <= limit) return line;
      let cut = line;
      while (cut.length > 4 && measure(cut + '…', pt) > limit) cut = cut.slice(0, -1);
      return cut === line ? line : `${cut}…`;
    }),
  };
}

export function fittedLines(cable, geo, options = {}) {
  const { pt, lines } = layoutLines(cable, geo, options);
  return lines.map((text) => ({ text, pt }));
}

function qrGroup(payload, geo) {
  const qr = QRCode.create(payload || 'rackdoc', { errorCorrectionLevel: 'M' });
  const size = qr.modules.size;
  const data = qr.modules.data;
  // geo.qr e o quadrado escuro, sem a quiet zone. A margem branca fica
  // no fundo da etiqueta; entra-la na escala encolheria o QR abaixo da regua.
  const scale = geo.qr / size;
  let d = '';
  for (let row = 0; row < size; row += 1) {
    for (let col = 0; col < size; col += 1) {
      if (data[row * size + col]) d += `M${col} ${row}h1v1h-1z`;
    }
  }
  const x = geo.qrX;
  const y = geo.qrY;
  return `<g transform="translate(${x.toFixed(3)} ${y.toFixed(3)}) scale(${scale.toFixed(4)})" `
    + `shape-rendering="crispEdges"><path d="${d}" fill="#000000"/></g>`;
}

export function buildLabelSVG(cable, {
  tape = DEFAULT_TAPE, length = DEFAULT_LENGTH, abbreviate = false,
  payload = '', unit = 'mm', font = DEFAULT_FONT, qr = DEFAULT_QR,
} = {}) {
  const geo = labelGeometry(tape, length, { font, qr });
  const layout = layoutLines(cable, geo, { abbreviate });
  const fontMm = layout.pt * PT_TO_MM;

  const texts = layout.lines.map((line, index) => {
    const y = geo.margin + layout.pitchMm * (index + 0.5);
    const escaped = line.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return `<text x="${((geo.textLeft + geo.textRight) / 2).toFixed(3)}" y="${y.toFixed(3)}" `
      + `font-family="Arial, Helvetica, sans-serif" font-weight="700" font-size="${fontMm.toFixed(3)}" `
      + `text-anchor="middle" dominant-baseline="central" fill="#000000">${escaped}</text>`;
  }).join('');

  const width = unit === 'px' ? geo.pxW : `${geo.length}mm`;
  const height = unit === 'px' ? geo.pxH : `${geo.tape}mm`;

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" `
    + `viewBox="0 0 ${geo.length} ${geo.tape}">`
    + `<rect width="${geo.length}" height="${geo.tape}" fill="#FFFFFF"/>`
    + qrGroup(payload, geo)
    + `<line x1="${geo.divider.toFixed(2)}" y1="${(geo.margin + 0.4).toFixed(2)}" `
    + `x2="${geo.divider.toFixed(2)}" y2="${(geo.tape - geo.margin - 0.4).toFixed(2)}" `
    + 'stroke="#000000" stroke-width="0.25" stroke-dasharray="0.6 0.55"/>'
    + texts
    + '</svg>';
}

export function svgDataUrl(svg) {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export function pngSizeFor(geo) {
  return { width: geo.pxW, height: geo.pxH };
}

// Rasteriza o mesmo SVG em 300 DPI (ex.: 531x283 para 45x24 mm) para importar
// no P-touch Editor.
export function renderLabelPNG(svg, geo) {
  const { width, height } = pngSizeFor(geo);
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml;charset=utf-8' }));
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(0, 0, width, height);
      ctx.drawImage(img, 0, 0, width, height);
      URL.revokeObjectURL(url);
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(Error('Falha ao gerar PNG'))), 'image/png');
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(Error('Falha ao renderizar a etiqueta')); };
    img.src = url;
  });
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Baixa um arquivo gerado pela API (auth por cookie) e mostra o erro do backend.
export async function downloadApiFile(url, filename) {
  const response = await fetch(url, { credentials: 'include' });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw Error(detail.detail || 'Falha ao gerar o arquivo');
  }
  downloadBlob(await response.blob(), filename);
}

function labelQuery(tape, length, font, qr) {
  return `width=${normalizeTape(tape)}&length=${clampLength(length)}`
    + `&font=${normalizeFont(font)}&qr=${normalizeQr(qr)}`
    + `&origin=${encodeURIComponent(location.origin)}`;
}

// URL do .lbx individual. O backend devolve o ZIP Brother com label.xml/prop.xml.
export function lbxUrl(cable, tape, length, font = DEFAULT_FONT, qr = DEFAULT_QR) {
  return `/api/connections/${cable.id}/label.lbx?${labelQuery(tape, length, font, qr)}`;
}

export function lbxBatchUrl(ids, tape, length, font = DEFAULT_FONT, qr = DEFAULT_QR) {
  return `/api/connections/labels/ptouch-batch.zip?ids=${ids.join(',')}&${labelQuery(tape, length, font, qr)}`;
}

export function labelFitNotes(geo, usedPt) {
  const notes = [];
  if (Number(usedPt) + 0.05 < geo.fontPt) {
    notes.push(`letra usada: ${formatMeasure(usedPt)} pt`);
  }
  const brother = brotherQrMm(geo.tape, geo.length, geo.qrRequested);
  const screen = geo.qr;
  if (Math.abs(brother - screen) >= 0.45) {
    notes.push(`na tela ${formatMeasure(screen)} mm; no .lbx a Brother fica em ${formatMeasure(brother)} mm`);
  } else if (Math.abs(screen - geo.qrRequested) >= 0.05) {
    notes.push(`QR usado: ${formatMeasure(screen)} mm`);
  }
  return notes;
}

// A PT-E550W usa a largura da fita como largura da pagina e o comprimento
// como avanco. O SVG continua deitado (QR a esquerda). O bloco .turn gira
// 90 graus para o comprimento descer pela pagina: QR na metade de cima,
// texto na metade de baixo, sem faixa em branco.
export function printDocument(svgs, geo) {
  const pages = svgs.map((svg) => `<div class="page"><div class="turn">${svg}</div></div>`).join('');
  return `<!doctype html><html><head><meta charset="utf-8"><style>
    @page{size:${geo.tape}mm ${geo.length}mm;margin:0}
    html,body{margin:0;padding:0;background:#fff}
    .page{width:${geo.tape}mm;height:${geo.length}mm;break-after:page;overflow:hidden}
    .page:last-child{break-after:auto}
    .turn{width:${geo.length}mm;height:${geo.tape}mm;transform-origin:top left;transform:rotate(90deg) translateY(-${geo.tape}mm)}
    svg{display:block;width:${geo.length}mm;height:${geo.tape}mm}
  </style></head><body>${pages}</body></html>`;
}

// Impressao limpa: um iframe so com a etiqueta, no tamanho fisico exato.
export function printLabel(svg, geo) {
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden';
  document.body.appendChild(frame);
  const doc = frame.contentDocument;
  doc.open();
  doc.write(printDocument([svg], geo));
  doc.close();
  const run = () => {
    try { frame.contentWindow.focus(); frame.contentWindow.print(); } finally {
      setTimeout(() => frame.remove(), 1500);
    }
  };
  if (doc.readyState === 'complete') run();
  else frame.onload = run;
}

// Impressao de varias etiquetas, uma pagina por copia.
export function printBatchLabels(svgs, geo) {
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden';
  document.body.appendChild(frame);
  const doc = frame.contentDocument;
  doc.open();
  doc.write(printDocument(svgs, geo));
  doc.close();
  const run = () => {
    try { frame.contentWindow.focus(); frame.contentWindow.print(); } finally {
      setTimeout(() => frame.remove(), 1500);
    }
  };
  if (doc.readyState === 'complete') run();
  else frame.onload = run;
}
