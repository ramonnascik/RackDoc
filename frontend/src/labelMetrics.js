// Metricas de texto da etiqueta: uma unica conta para previa, dica, PNG,
// impressao e o .lbx da Brother. Modulo sem dependencias para poder ser lido
// pelo teste de paridade do backend (node) e pela interface.
//
// A tabela e o avanco da Arial/Helsinki Bold em 1/1000 em, ASCII 32..126.
// A MESMA tabela esta em backend/app/ptouch.py (LABEL_ADVANCES). Se mudar uma,
// mude a outra: os testes comparam as duas.
export const PT_TO_MM = 25.4 / 72;
// Respiro tecnico: nada de texto encostando na borda da caixa.
export const TEXT_SAFETY_MM = 0.05;
// Distancia minima entre o texto e a linha tracejada da dobra.
export const TEXT_MIN_FOLD_MM = 2.2;
// Altura de linha usada para limitar a letra pela altura da fita.
export const LINE_HEIGHT_EM = 0.75;

export const LABEL_ADVANCES = [
  278, 333, 474, 556, 556, 889, 722, 278, 333, 333, 389, 584, 278, 333, 278, 278,
  556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
  975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
  667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
  333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
  611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584,
];

const FALLBACK_UNITS = 556;

// Largura real de um texto em milimetros para a fonte em pontos.
export function textWidthMm(text, pt) {
  let units = 0;
  for (const char of String(text ?? '')) {
    const code = char.codePointAt(0);
    units += code >= 32 && code <= 126 ? LABEL_ADVANCES[code - 32] : FALLBACK_UNITS;
  }
  return (units / 1000) * pt * PT_TO_MM;
}

// Teto pela altura: as 5 linhas precisam caber na area imprimivel da fita.
export function fontCapPt(tapeMm, marginMm, lineCount = 5) {
  const pitchMm = (tapeMm - marginMm * 2) / lineCount;
  return Math.floor((pitchMm / (LINE_HEIGHT_EM * PT_TO_MM)) * 10 + 1e-9) / 10;
}

// Uma fonte para todas as linhas: parte do pedido (limitado pela altura da
// fita) e desce em passos de 0,1 pt ate a linha mais larga caber na metade
// direita. O numero devolvido e o mesmo da tela e do .lbx.
export function fitFontPt(lines, widthMm, requestedPt, minPt, capPt) {
  const available = Math.max(0, widthMm - TEXT_SAFETY_MM);
  let pt = Math.floor(Math.min(requestedPt, capPt) * 10 + 1e-9) / 10;
  while (pt > minPt && lines.some((line) => textWidthMm(line, pt) > available)) {
    pt = Math.round((pt - 0.1) * 10) / 10;
  }
  return Math.max(minPt, pt);
}
