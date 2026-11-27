// Pruebas de la medición de texto de los PDF de actas (acta-text.ts).
// Corre con el ejecutor integrado de Node (>= 22.18 carga .ts quitando tipos):
//   npm test
// Lo esperado se calcula con la tabla de métricas compartida con la app
// (geist-metrics.ts) y con las reglas del gemelo en Dart
// (sunny_visitas/lib/pdf/acta_text.dart): un cambio aquí va también allá.
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

// acta-text.ts importa `./geist-metrics` sin extensión (así lo resuelve Next);
// Node necesita la extensión: se le añade `.ts` cuando falta.
registerHooks({
  resolve(specifier, context, next) {
    try {
      return next(specifier, context);
    } catch (e) {
      if (/^\.{1,2}\//.test(specifier) && !/\.[cm]?[jt]s$/.test(specifier)) return next(`${specifier}.ts`, context);
      throw e;
    }
  },
});

const { ActaFont, actaSafeText, actaSize, shapeText, textWidth, wrapText } = await import('./acta-text.ts');
const { GEIST_METRICS_JSON } = await import('./geist-metrics.ts');
const metricas = JSON.parse(GEIST_METRICS_JSON);

const cerca = (a, b, tol = 1e-9) => assert.ok(Math.abs(a - b) <= tol, `${a} ≉ ${b}`);

describe('actaSize', () => {
  it('usa el cuerpo de la tabla', () => {
    assert.equal(actaSize(8.6), 8.595);
    assert.equal(actaSize(17), 16.995);
    assert.equal(actaSize(9), 9);
  });

  it('fuera de la tabla recorta a centésimas de píxel', () => {
    // 12,3 pt → 16,4 px → 12,3 pt; 13,13 pt → 17,5066 px → 17,50 px → 13,125 pt
    cerca(actaSize(12.3), 12.3);
    cerca(actaSize(13.13), 17.5 * 0.75);
  });
});

describe('actaSafeText', () => {
  it('deja lo que la fuente dibuja y cambia el resto por "?"', () => {
    assert.equal(actaSafeText(ActaFont.regular, 'Año 2026 · «ñandú»'), 'Año 2026 · «ñandú»');
    assert.equal(actaSafeText(ActaFont.regular, 'a\u{1F600}b'), 'a?b');
    assert.equal(actaSafeText(ActaFont.regular, 'ab'), 'a?b');
  });

  it('tabuladores y saltos son espacios; los invisibles se quitan', () => {
    assert.equal(actaSafeText(ActaFont.regular, 'a\tb\nc\r\nd'), 'a b c  d');
    assert.equal(actaSafeText(ActaFont.regular, 'a​b­c﻿d\u0007e'), 'abcde');
    assert.equal(actaSafeText(ActaFont.regular, 'a b'), 'a b');
  });
});

describe('shapeText', () => {
  it('sin kerning ni ligaduras: un solo tramo y el ancho es la suma de avances', () => {
    const adv = metricas['GeistMono-Regular'].adv;
    const s = shapeText(ActaFont.mono, 7, '123.');
    assert.equal(s.chunks.length, 1);
    assert.deepEqual(s.chunks[0], { text: '123.', dx: 0 });
    cerca(s.width, ((adv['49'] + adv['50'] + adv['51'] + adv['46']) * actaSize(7)) / 1000);
  });

  it('el espaciado cuenta también tras la última letra', () => {
    const sin = textWidth(ActaFont.monoBold, 6.3, 'ABC');
    const con = textWidth(ActaFont.monoBold, 6.3, 'ABC', { tracking: 0.13 });
    cerca(con - sin, 3 * 0.13 * actaSize(6.3));
  });

  it('el kerning abre un tramo nuevo en el punto exacto', () => {
    const f = metricas['Geist-Regular'];
    const k = f.k[f.lc['65']][f.rc['86']]; // par "AV"
    assert.notEqual(k, 0);
    const s = shapeText(ActaFont.regular, 10, 'AV');
    assert.deepEqual(s.chunks.map((c) => c.text), ['A', 'V']);
    cerca(s.chunks[1].dx, ((f.adv['65'] + k) * actaSize(10)) / 1000);
    cerca(s.width, ((f.adv['65'] + k + f.adv['86']) * actaSize(10)) / 1000);
  });

  it('las ligaduras solo se aplican sin espaciado y miden como su glifo', () => {
    const f = metricas['Geist-Regular'];
    const [par, [cp, corte]] = Object.entries(f.liga)[0];
    const ligado = shapeText(ActaFont.regular, 9, par);
    cerca(ligado.width, (f.adv[String(cp)] * actaSize(9)) / 1000);
    if (corte < 0) {
      assert.deepEqual(ligado.chunks, [{ text: String.fromCodePoint(cp), dx: 0 }]);
    } else {
      assert.equal(ligado.chunks.map((c) => c.text).join(''), par);
      cerca(ligado.chunks[ligado.chunks.length - 1].dx, (corte * actaSize(9)) / 1000);
    }
    const suelto = shapeText(ActaFont.regular, 9, par, { tracking: 0.02 });
    assert.equal(suelto.chunks.map((c) => c.text).join(''), par);
  });
});

describe('wrapText', () => {
  const w = (s) => textWidth(ActaFont.regular, 9, s);

  it('corta en los espacios y el espacio del corte no cuenta', () => {
    const lineas = wrapText(ActaFont.regular, 9, 'uno dos tres cuatro', w('uno dos') + 0.005);
    assert.deepEqual(lineas, ['uno dos', 'tres', 'cuatro']);
  });

  it('respeta los saltos de línea y junta los espacios repetidos', () => {
    assert.deepEqual(wrapText(ActaFont.regular, 9, '  a   b \r\n\nc\rd', 500), ['a b', '', 'c', 'd']);
  });

  it('corta tras guion entre letras y tras barra, no dentro de un número', () => {
    assert.deepEqual(wrapText(ActaFont.regular, 9, 'abc-def', w('abc-') + 0.005), ['abc-', 'def']);
    assert.deepEqual(wrapText(ActaFont.regular, 9, 'solar/red', w('solar/') + 0.005), ['solar/', 'red']);
    assert.deepEqual(wrapText(ActaFont.regular, 9, 'ab cd-ef', w('ab cd-') + 0.005), ['ab cd-', 'ef']);
    assert.deepEqual(wrapText(ActaFont.regular, 9, 'ab 18-45', w('ab 18-4') + 0.005), ['ab', '18-45']);
  });

  it('una palabra más ancha que el renglón se parte por letras', () => {
    const lineas = wrapText(ActaFont.regular, 9, 'abcdefghij', w('abc') + 0.005);
    assert.equal(lineas.join(''), 'abcdefghij');
    assert.ok(lineas.length > 2);
    for (const l of lineas) assert.ok(w(l) <= w('abc') + 0.015 || [...l].length === 1);
  });
});
