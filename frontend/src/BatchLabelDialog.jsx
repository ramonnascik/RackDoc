import React, { useMemo, useState } from 'react';
import {
  DEFAULT_FONT, DEFAULT_LENGTH, DEFAULT_QR, DEFAULT_TAPE, FONT_CHOICES, LENGTH_PRESETS,
  MAX_LENGTH, MIN_LENGTH, QR_CHOICES, TAPE_WIDTHS,
  buildLabelSVG, clampLength, downloadApiFile, formatMeasure, labelFitNotes, labelGeometry,
  layoutLines, lbxBatchUrl, printBatchLabels, svgDataUrl,
} from './label';

function endPoint(side) {
  return `${side?.device || '—'} ${side?.port || ''}`.trim();
}

// Lote: a pessoa marca quais cabos entram na previa, na impressao e no zip.
// Letra, QR, fita e corte valem para todas as saidas dos cabos marcados.
export default function BatchLabelDialog({ cables, onClose }) {
  const [tape, setTape] = useState(DEFAULT_TAPE);
  const [length, setLength] = useState(DEFAULT_LENGTH);
  const [font, setFont] = useState(DEFAULT_FONT);
  const [qr, setQr] = useState(DEFAULT_QR);
  const [copies, setCopies] = useState(1);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState(() => new Set(cables.map((cable) => cable.id)));
  const geo = labelGeometry(tape, length, { font, qr });
  const chosen = useMemo(
    () => cables.filter((cable) => selected.has(cable.id)),
    [cables, selected],
  );

  const svgs = useMemo(() => {
    const list = [];
    for (const cable of chosen) {
      const payload = `${location.origin}/connection/${cable.public_token}`;
      const svg = buildLabelSVG(cable, { tape, length, font, qr, payload });
      for (let copy = 0; copy < copies; copy += 1) list.push(svg);
    }
    return list;
  }, [chosen, tape, length, font, qr, copies]);

  const usedPt = useMemo(() => {
    if (!chosen.length) return font;
    return Math.min(...chosen.map((cable) => layoutLines(cable, geo).pt));
  }, [chosen, tape, length, font, qr]);
  const fitNotes = chosen.length ? labelFitNotes(geo, usedPt).join(' ') : '';

  function toggle(id) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function downloadBatch() {
    if (!chosen.length) return;
    setBusy(true);
    try {
      await downloadApiFile(
        lbxBatchUrl(chosen.map((cable) => cable.id), tape, length, font, qr),
        `rackdoc-ptouch-lote-${geo.length}x${geo.tape}mm.zip`,
      );
    } catch (error) {
      window.dispatchEvent(new CustomEvent('rackdoc-toast', { detail: { text: error.message, type: 'error' } }));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="overlay" onClick={onClose}>
      <div className="dialog label-dialog batch-dialog" onClick={(event) => event.stopPropagation()}>
        <div className="heading">
          <div>
            <small>ETIQUETAS EM LOTE</small>
            <h2>{chosen.length} de {cables.length} cabo{cables.length === 1 ? '' : 's'}</h2>
            <p>{svgs.length} etiqueta{svgs.length === 1 ? '' : 's'} de {geo.length} × {geo.tape} mm</p>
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
          <label>
            Vias por cabo
            <select value={copies} onChange={(event) => setCopies(Number(event.target.value))}>
              <option value={1}>1 via</option>
              <option value={2}>2 vias (uma por ponta)</option>
            </select>
          </label>
        </div>

        <div className="label-actions">
          <button type="button" className="secondary" onClick={() => setSelected(new Set(cables.map((cable) => cable.id)))}>
            Marcar todas
          </button>
          <button type="button" className="secondary" onClick={() => setSelected(new Set())}>Limpar</button>
        </div>
        <ul className="label-picks">
          {cables.map((cable) => (
            <li key={cable.id}>
              <label className="label-check">
                <input type="checkbox" checked={selected.has(cable.id)} onChange={() => toggle(cable.id)} />
                <span>#{cable.id} {cable.label || 'Sem identificação'} · {endPoint(cable.source)} → {endPoint(cable.destination)}</span>
              </label>
            </li>
          ))}
        </ul>

        <div className="batch-grid">
          {svgs.slice(0, 12).map((svg, index) => (
            <div className="batch-card" key={index}>
              <img src={svgDataUrl(svg)} alt={`Etiqueta ${index + 1}`} />
            </div>
          ))}
        </div>
        {svgs.length > 12 && <p className="label-hint">Prévia das 12 primeiras. A impressão inclui todas as {svgs.length}.</p>}
        {chosen.length === 0 && <p className="label-hint">Marque ao menos um cabo para imprimir ou baixar o lote.</p>}

        <p className="label-hint">
          “Lote P-touch” baixa um .zip com o CSV para o banco de dados do P-touch Editor e um .lbx por cabo marcado,
          todos com {geo.length} × {geo.tape} mm.
          {fitNotes ? ` ${fitNotes}` : ''}
        </p>

        <div className="actions label-actions">
          <button className="secondary" onClick={downloadBatch} disabled={busy || chosen.length === 0}>
            {busy ? 'Gerando…' : 'Lote P-touch (.LBX + .CSV)'}
          </button>
          <button className="primary" onClick={() => printBatchLabels(svgs, geo)} disabled={chosen.length === 0}>
            Imprimir {svgs.length} etiqueta{svgs.length === 1 ? '' : 's'}
          </button>
        </div>
      </div>
    </div>
  );
}
