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

const { faltantesParaCompletar, mensajeFaltantes, esEstadoVisita, revisarParaCompletar, bloquea } = await import('./visit-validation.ts');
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

// ───────────── revisarParaCompletar (gemela de la app) ─────────────

const FIRMA = { png: 'data:image/png;base64,AAAA', ts: '2026-11-23T13:00:00Z', lat: null, lng: null };
/** Acta de ese tipo con lo obligatorio lleno y las firmas obligatorias puestas. */
const completa = (tipo, cambios = {}) => {
  const schema = findSchema(tipo);
  const campos = schema.sections.flatMap((s) => s.fields);
  const req = new Set(campos.filter((f) => f.required).map((f) => f.key));
  const fd = {};
  for (const f of campos) {
    if (f.type === 'signature') {
      if (req.has(f.nameKey)) fd[f.key] = FIRMA;
      continue;
    }
    if (!f.required) continue;
    fd[f.key] =
      f.type === 'radio' || f.type === 'select' ? f.options[0]
      : f.type === 'number' ? '1'
      : f.type === 'date' ? '2026-11-23'
      : f.type === 'serial_list' ? [`${f.key}-001`]
      : f.type === 'checkbox' ? true
      : 'x';
  }
  const r = revisarParaCompletar(schema, {
    visit_type: tipo, visit_date: '2026-11-23', casa: 'Casa 1', technician_name: 'Ana', form_data: { ...fd, ...cambios },
  });
  return r;
};

describe('revisarParaCompletar', () => {
  it('con lo obligatorio lleno se puede completar (todos los tipos)', () => {
    for (const t of ['previa', 'instalacion', 'emergencia', 'normalizacion', 'abastecimiento', 'comisionamiento', 'om']) {
      const r = completa(t, t === 'abastecimiento' ? Object.fromEntries(
        findSchema(t).sections.flatMap((s) => s.fields).filter((f) => f.key.startsWith('chk_')).map((f) => [f.key, 'SI'])) : {});
      assert.deepEqual(r.faltan, [], t);
      assert.deepEqual(r.errores, [], t);
      assert.equal(bloquea(r), false, t);
    }
  });

  it('instalación: fecha fin anterior al inicio y seriales repetidos bloquean', () => {
    assert.match(completa('instalacion', { fecha_inicio_obra: '2026-12-09', fecha_fin_obra: '2026-12-02' }).errores[0], /anterior a la fecha de inicio/);
    assert.match(completa('instalacion', { panel_cantidad: '2', panel_serials: ['JK1', 'jk1'] }).errores[0], /está repetido/);
    assert.match(completa('instalacion', { inv_serials: ['X1'], panel_serials: ['X1'] }).errores[0], /aparece en/);
  });

  it('instalación: menos seriales que la cantidad y kWp que no cuadra son avisos', () => {
    const r = completa('instalacion', { inv_cantidad: '2', inv_serials: ['INV1'] });
    assert.equal(bloquea(r), false);
    assert.match(r.avisos[0], /hay 1 de 2/);
    const k = completa('instalacion', {
      panel_cantidad: '10', panel_serials: Array.from({ length: 10 }, (_, i) => `P${i}`), panel_potencia_wp: '550', panel_total_kwp: '3',
    });
    assert.match(k.avisos[0], /5,5 kWp/);
  });

  it('emergencia: fechas incoherentes, duración negativa y conformidad sin firma bloquean', () => {
    assert.equal(completa('emergencia', { fecha_reporte: '2026-12-20', fecha_seguimiento: '2026-11-01' }).errores.length, 2);
    assert.match(completa('emergencia', { duracion_min: '-30' }).errores[0], /mayor que 0/);
    assert.match(completa('emergencia', { firma_cliente: true }).errores[0], /falta la firma del responsable/);
    assert.deepEqual(completa('emergencia', { firma_cliente: true, firma_responsable: FIRMA }).errores, []);
  });

  it('normalización: factor de potencia mayor que 1 bloquea', () => {
    assert.match(completa('normalizacion', { fp_final: '2.5' }).errores[0], /factor de potencia/);
  });

  it('abastecimiento: ítems sin responder son aviso con la cuenta', () => {
    const r = completa('abastecimiento', { chk_1_01: 'SI' });
    assert.equal(bloquea(r), false);
    assert.match(r.avisos[0], /^31 de 32/);
  });

  it('puesta en marcha: «Aprobado» con un no cumple bloquea; con pendientes se permite', () => {
    assert.match(completa('comisionamiento', { item_A2_cumple: 'No cumple', estado_final_comisionamiento: 'Aprobado' }).errores[0], /no puede ser «Aprobado»/);
    assert.equal(bloquea(completa('comisionamiento', { item_A2_cumple: 'No cumple', estado_final_comisionamiento: 'Aprobado con pendientes' })), false);
  });

  it('puesta en marcha: «Aprobado con pendientes» sin escribir los pendientes es aviso', () => {
    const r = completa('comisionamiento', { estado_final_comisionamiento: 'Aprobado con pendientes', acciones_correctivas_pendientes: '' });
    assert.equal(bloquea(r), false);
    assert.ok(r.avisos.some((a) => /no escribiste cuáles son las acciones correctivas/.test(a)));
  });

  it('puesta en marcha: prueba de aislamiento que no cumple bloquea «Aprobado»; incompleta es aviso; datos ≤ 0 bloquean', () => {
    assert.ok(completa('comisionamiento', { aisl_2_cumple_aislamiento: 'No cumple' }).errores.some((e) => /prueba de aislamiento 2 no cumple/.test(e)));
    const inc = completa('comisionamiento', { aisl_3_referencia: 'String DC' });
    assert.equal(bloquea(inc), false);
    assert.ok(inc.avisos.some((a) => /prueba de aislamiento 3 está incompleta/.test(a)));
    assert.ok(completa('comisionamiento', { aisl_1_voltaje_v: '-500' }).errores.some((e) => /Tensión de prueba: debe ser mayor que 0/.test(e)));
  });

  it('mantenimiento: «En buen estado» con daños, SOC imposible y próximo mantenimiento pasado bloquean', () => {
    const r = completa('om', { resultado: 'En buen estado', paneles_con_dano: '15', sistema_operando_llegada: 'No' });
    assert.match(r.errores[0], /15 paneles con daño.*no estaba operando/);
    assert.match(completa('om', { soc_baterias_pct: '150' }).errores[0], /entre 0 y 100/);
    assert.match(completa('om', { soc_baterias_pct: '80', estado_baterias: 'No tiene baterías' }).errores[0], /No tiene baterías/);
    assert.match(completa('om', { fecha_proximo_mantenimiento: '2026-11-23' }).errores[0], /posterior/);
  });
});
