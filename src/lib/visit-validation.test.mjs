// Pruebas de las reglas para completar un acta (visit-validation.ts).
//   npm test
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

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

const { faltantesParaCompletar, mensajeFaltantes, esEstadoVisita } = await import('./visit-validation.ts');
const { findSchema } = await import('./visit-schemas.ts');

const previa = findSchema('previa');
/** form_data con todos los obligatorios de la visita técnica llenos. */
const previaCompleta = () => {
  const fd = {};
  for (const f of previa.sections.flatMap((s) => s.fields)) {
    if (f.required) fd[f.key] = f.options ? f.options[0] : 'x';
  }
  fd.firma_tecnico = { png: 'data:image/png;base64,AAAA', ts: '2026-12-07T10:00:00Z', lat: null, lng: null };
  return fd;
};
const visita = (form_data, extra = {}) => ({ casa: 'Casa 12', technician_name: 'Ana', form_data, ...extra });

describe('faltantesParaCompletar', () => {
  it('acta completa: no falta nada', () => {
    assert.deepEqual(faltantesParaCompletar(previa, visita(previaCompleta())), []);
  });

  it('obligatorio vacío o con espacios', () => {
    const fd = previaCompleta();
    fd.tipo_medidor = '';
    fd.ciudad = '   ';
    const faltan = faltantesParaCompletar(previa, visita(fd));
    assert.ok(faltan.includes('Tipo de medidor'));
    assert.ok(faltan.includes('Ciudad'));
  });

  it('sin firma del técnico', () => {
    const fd = previaCompleta();
    delete fd.firma_tecnico;
    assert.deepEqual(faltantesParaCompletar(previa, visita(fd)), ['Técnico — Firma']);
  });

  it('la firma en el formato antiguo (data-URL) cuenta', () => {
    const fd = previaCompleta();
    fd.firma_tecnico = 'data:image/png;base64,AAAA';
    assert.deepEqual(faltantesParaCompletar(previa, visita(fd)), []);
  });

  it('la firma del cliente es opcional', () => {
    const faltan = faltantesParaCompletar(previa, visita(previaCompleta()));
    assert.ok(!faltan.some((l) => l.startsWith('Cliente')));
  });

  it('casa y técnico de la cabecera', () => {
    const faltan = faltantesParaCompletar(previa, visita(previaCompleta(), { casa: '', technician_name: null }));
    assert.deepEqual(faltan, ['Casa', 'Técnico que realiza la visita']);
  });

  it('lista de seriales: basta con uno lleno', () => {
    const inst = findSchema('instalacion');
    const fd = {};
    for (const f of inst.sections.flatMap((s) => s.fields)) if (f.required) fd[f.key] = f.options ? f.options[0] : '1';
    fd.firma_tecnico = 'data:image/png;base64,AAAA';
    fd.inv_serials = ['ABC123'];
    fd.panel_serials = ['', '  '];
    assert.deepEqual(faltantesParaCompletar(inst, visita(fd)), ['Seriales de paneles']);
  });
});

describe('mensajeFaltantes y estados', () => {
  it('resume cuando son muchos', () => {
    assert.equal(mensajeFaltantes(['a', 'b', 'c'], 2), 'Para completar el acta falta: a, b y 1 más.');
  });
  it('estados válidos', () => {
    assert.ok(esEstadoVisita('draft') && esEstadoVisita('completed') && esEstadoVisita('cancelled'));
    assert.ok(!esEstadoVisita('done') && !esEstadoVisita(undefined));
  });
});
