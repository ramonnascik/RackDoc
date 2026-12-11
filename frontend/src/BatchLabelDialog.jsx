import React, { useMemo, useState } from 'react';
import {
  DEFAULT_LENGTH, DEFAULT_TAPE, LENGTH_PRESETS, MAX_LENGTH, MIN_LENGTH, TAPE_WIDTHS,
  buildLabelSVG, clampLength, downloadApiFile, labelGeometry, lbxBatchUrl, printBatchLabels,
  svgDataUrl,
} from './label';

// Lote: previa de todas as conexoes listadas (ja filtradas pela busca da tabela)
// e impressao limpa, uma pagina por etiqueta, na fita e no corte escolhidos.
export default function BatchLabelDialog({ cables, onClose }) {
  const [tape, setTape] = useState(DEFAULT_TAPE);
  const [length, setLength] = useState(DEFAULT_LENGTH);
  const [copies, setCopies] = useState(1);
  const [busy, setBusy] = useState(false);
  const geo = labelGeometry(tape, length);

  const svgs = useMemo(() => {
    const list = [];
    for (const cable of cables) {
      const payload = `${location.origin}/connection/${cable.public_token}`;
      const svg = buildLabelSVG(cable, { tape, length, payload });
      for (let copy = 0; copy < copies; copy += 1) list.push(svg);
    }
    return list;
  }, [cables, tape, length, copies]);

  async function downloadBatch() {
    setBusy(true);
    try {
      await downloadApiFile(lbxBatchUrl(cables.map((cable) => cable.id), tape, length),
        `rackdoc-ptouch-lote-${geo.length}x${geo.tape}mm.zip`);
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
            <h2>{cables.length} cabo{cables.length === 1 ? '' : 's'}</h2>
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
            Vias por cabo
            <select value={copies} onChange={(event) => setCopies(Number(event.target.value))}>
              <option value={1}>1 via</option>
              <option value={2}>2 vias (uma por ponta)</option>
            </select>
          </label>
        </div>

        <div className="batch-grid">
          {svgs.slice(0, 12).map((svg, index) => (
            <div className="batch-card" key={index}>
              <img src={svgDataUrl(svg)} alt={`Etiqueta ${index + 1}`} />
            </div>
          ))}
        </div>
        {svgs.length > 12 && <p className="label-hint">Prévia das 12 primeiras. A impressão inclui todas as {svgs.length}.</p>}

        <p className="label-hint">
          “Lote P-touch” baixa um .zip com o CSV para o banco de dados do P-touch Editor e um .lbx por cabo,
          todos com {geo.length} × {geo.tape} mm.
        </p>

        <div className="actions label-actions">
          <button className="secondary" onClick={downloadBatch} disabled={busy}>
            {busy ? 'Gerando…' : 'Lote P-touch (.LBX + .CSV)'}
          </button>
          <button className="primary" onClick={() => printBatchLabels(svgs, geo)}>
            Imprimir {svgs.length} etiqueta{svgs.length === 1 ? '' : 's'}
          </button>
        </div>
      </div>
    </div>
  );
}
