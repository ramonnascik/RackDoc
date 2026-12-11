import React, { useMemo, useState } from 'react';
import {
  DEFAULT_FONT, DEFAULT_LENGTH, DEFAULT_QR, DEFAULT_TAPE, FONT_CHOICES, LENGTH_PRESETS,
  MAX_LENGTH, MIN_LENGTH, QR_CHOICES, TAPE_WIDTHS,
  buildLabelSVG, clampLength, downloadApiFile, downloadBlob, formatMeasure, labelFitNotes,
  labelGeometry, layoutLines, lbxUrl, printLabel, renderLabelPNG, svgDataUrl,
} from './label';

// Modal de etiqueta: previa em tema claro, QR local e exportacoes em 300 DPI.
// Largura da fita (12/18/24 mm) e comprimento (30 a 100 mm) valem para todas as
// saidas: tela, SVG, PNG 300 DPI, .lbx e impressao.
export default function LabelDialog({ cable, onClose }) {
  const [tape, setTape] = useState(DEFAULT_TAPE);
  const [length, setLength] = useState(DEFAULT_LENGTH);
  const [font, setFont] = useState(DEFAULT_FONT);
  const [qr, setQr] = useState(DEFAULT_QR);
  const [abbreviate, setAbbreviate] = useState(false);
  const [busy, setBusy] = useState(false);
  const geo = labelGeometry(tape, length, { font, qr });
  const payload = `${location.origin}/connection/${cable.public_token}`;
  const data = { source: cable.source, destination: cable.destination };

  const svgMm = useMemo(
    () => buildLabelSVG(data, { tape, length, abbreviate, payload, font, qr }),
    [tape, length, font, qr, abbreviate, payload, cable.source.device, cable.source.port,
      cable.destination.device, cable.destination.port],
  );
  const usedPt = useMemo(
    () => layoutLines(data, geo, { abbreviate }).pt,
    [tape, length, font, qr, abbreviate, cable.source.device, cable.source.port,
      cable.destination.device, cable.destination.port],
  );
  const fitNotes = labelFitNotes(geo, usedPt).join(' ');

  function toast(message) {
    window.dispatchEvent(new CustomEvent('rackdoc-toast', { detail: { text: message, type: 'error' } }));
  }

  async function downloadPng() {
    setBusy(true);
    try {
      const svgPx = buildLabelSVG(data, { tape, length, abbreviate, payload, unit: 'px', font, qr });
      downloadBlob(await renderLabelPNG(svgPx, geo),
        `cabo-${cable.id}-${geo.length}x${geo.tape}mm-300dpi.png`);
    } catch (error) {
      toast(error.message);
    } finally {
      setBusy(false);
    }
  }

  function downloadSvg() {
    downloadBlob(new Blob([svgMm], { type: 'image/svg+xml;charset=utf-8' }),
      `cabo-${cable.id}-${geo.length}x${geo.tape}mm.svg`);
  }

  async function downloadLbx() {
    setBusy(true);
    try {
      await downloadApiFile(lbxUrl(cable, tape, length, font, qr),
        `cabo-${cable.id}-${geo.length}x${geo.tape}mm.lbx`);
    } catch (error) {
      toast(error.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="overlay" onClick={onClose}>
      <div className="dialog label-dialog" onClick={(event) => event.stopPropagation()}>
        <div className="heading">
          <div>
            <small>ETIQUETA DE CABO</small>
            <h2>Cabo #{cable.id}</h2>
            <p>{cable.label || 'Sem identificação'}</p>
          </div>
          <button className="secondary" onClick={onClose}>Fechar</button>
        </div>

        <div className="label-toolbar">
          <label>
            Fita TZe
            <select value={tape} onChange={(event) => setTape(Number(event.target.value))}>
              {TAPE_WIDTHS.map((value) => <option value={value} key={value}>{value} mm</option>)}
            </select>
          </label>
          <label>
            Comprimento
            <select value={LENGTH_PRESETS.includes(length) ? length : 'custom'}
                    onChange={(event) => {
                      if (event.target.value !== 'custom') setLength(Number(event.target.value));
                    }}>
              {LENGTH_PRESETS.map((value) => <option value={value} key={value}>{value} mm</option>)}
              <option value="custom">Personalizado</option>
            </select>
          </label>
          <label>
            Medida (mm)
            <input type="number" min={MIN_LENGTH} max={MAX_LENGTH} value={length}
                   onChange={(event) => setLength(event.target.value)}
                   onBlur={() => setLength(clampLength(length))} />
          </label>
          <label>
            Letra
            <select value={font} onChange={(event) => setFont(Number(event.target.value))}>
              {FONT_CHOICES.map((value) => <option value={value} key={value}>{formatMeasure(value)} pt</option>)}
            </select>
          </label>
          <label>
            QR
            <select value={qr} onChange={(event) => setQr(Number(event.target.value))}>
              {QR_CHOICES.map((value) => <option value={value} key={value}>{value} mm</option>)}
            </select>
          </label>
          <label className="label-check">
            <input type="checkbox" checked={abbreviate} onChange={(event) => setAbbreviate(event.target.checked)} />
            Abreviar interfaces
          </label>
        </div>

        <div className="label-preview">
          <img src={svgDataUrl(svgMm)} alt={`Etiqueta do cabo ${cable.label || cable.id}`} />
        </div>

        <p className="label-hint">
          Impressão em fita de {geo.tape} mm: margens nenhuma, escala 100%.
          PNG em 300 DPI ({geo.pxW} × {geo.pxH} px), {geo.length} × {geo.tape} mm.
          {fitNotes ? ` ${fitNotes}` : ''}
        </p>

        <div className="actions label-actions">
          <button className="secondary" onClick={downloadSvg}>Baixar SVG</button>
          <button className="secondary" onClick={downloadPng} disabled={busy}>
            {busy ? 'Gerando…' : 'Baixar PNG (300 DPI)'}
          </button>
          <button className="secondary" onClick={downloadLbx} disabled={busy}>Baixar .LBX (P-touch)</button>
          <button className="primary" onClick={() => printLabel(svgMm, geo)}>Imprimir etiqueta</button>
        </div>

        <p><a target="_blank" rel="noreferrer" href={`/connection/${cable.public_token}`}>Abrir página pública</a></p>
      </div>
    </div>
  );
}
