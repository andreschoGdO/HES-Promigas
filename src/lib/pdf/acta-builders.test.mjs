// Pruebas del armador de actas (acta-builders.ts): el apartado de electrodomésticos y
// vehículo eléctrico del acta de visita técnica. Gemelo de los casos de
// sunny_visitas/test/pdf_test.dart: un cambio aquí va también allá.
//   npm test
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

// Los módulos de `src/` se importan sin extensión (así los resuelve Next).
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

const { armarActa } = await import('./acta-builders.ts');
const { findSchema } = await import('../visit-schemas.ts');

const armar = (type, form_data) =>
  armarActa(
    { visit_type: type, casa: 'Casa 108 - Reserva de Pance', visit_date: '2026-11-20', technician_name: 'Ana', form_data, lat: null, lng: null },
    [],
    { schema: findSchema(type) },
  );
const labels = (doc) => doc.bloques.filter((b) => b.tipo === 'label').map((b) => b.text);
const dato = (doc, label) => {
  for (const b of doc.bloques) if (b.tipo === 'kv') for (const it of b.items) if (it.label === label) return it;
  return undefined;
};

describe('visita técnica: internet móvil medido en sitio', () => {
  it('la sección de señal trae bajada, subida y latencia, sin obligatorios', () => {
    const sec = findSchema('previa').sections.find((s) => s.title === 'Señal móvil medida en sitio');
    const claves = sec.fields.map((f) => f.key);
    for (const k of ['senal_bajada_mbps', 'senal_subida_mbps', 'senal_latencia_ms']) assert.ok(claves.includes(k), k);
    assert.ok(sec.fields.every((f) => !f.required));
  });

  it('solo con la prueba de internet sale el apartado con velocidades y latencia', () => {
    const d = armar('previa', { senal_bajada_mbps: '23.4', senal_subida_mbps: '8', senal_latencia_ms: '51', senal_hora: '10:30' });
    assert.ok(labels(d).includes('Calidad de la señal móvil en la vivienda'));
    assert.equal(dato(d, 'Internet móvil: bajada').value, '23,4 Mbps');
    assert.equal(dato(d, 'Internet móvil: subida').value, '8 Mbps');
    assert.equal(dato(d, 'Internet móvil: latencia').value, '51 ms');
  });

  it('sin prueba de internet ni dBm no sale el apartado', () => {
    assert.ok(!labels(armar('previa', {})).includes('Calidad de la señal móvil en la vivienda'));
  });
});

describe('visita técnica: electrodomésticos y vehículo eléctrico', () => {
  it('el formulario trae la sección sin número, después de la señal móvil y sin campos obligatorios', () => {
    const titulos = findSchema('previa').sections.map((s) => s.title);
    const i = titulos.indexOf('Electrodomésticos y vehículo eléctrico');
    assert.equal(titulos[i - 1], 'Señal móvil medida en sitio');
    assert.equal(titulos[i + 1], 'IV. Mediciones eléctricas');
    const sec = findSchema('previa').sections[i];
    assert.ok(sec.fields.every((f) => !f.required));
    assert.equal(sec.fields.filter((f) => f.key === 'vehiculo_electrico').length, 1);
    assert.equal(findSchema('previa').sections.flatMap((s) => s.fields).filter((f) => f.key === 'vehiculo_electrico').length, 1);
  });

  it('un acta sin los campos nuevos sale igual: sin apartados nuevos', () => {
    const d = armar('previa', { vehiculo_electrico: 'Sí' });
    assert.ok(!labels(d).includes('Electrodomésticos de tu vivienda'));
    assert.ok(!labels(d).includes('Carga del vehículo eléctrico'));
    assert.equal(dato(d, 'Vehículo eléctrico').value, 'Sí');
  });

  it('con los campos llenos: electrodomésticos primero, luego el carro y su carga', () => {
    const d = armar('previa', {
      elec_nevera: true, elec_congelador: true, elec_aire: true, elec_aire_cantidad: '2', elec_aire_tipo: 'Inverter',
      elec_otros: 'Jacuzzi', vehiculo_electrico: 'Sí', ve_tipo_cargador: 'Cargador de pared nivel 2',
      ve_potencia_cargador_kw: '7.4', ve_horario_carga: 'Noche',
    });
    const l = labels(d);
    const iE = l.indexOf('Electrodomésticos de tu vivienda');
    const iI = l.indexOf('Información proporcionada durante la visita');
    const iC = l.indexOf('Carga del vehículo eléctrico');
    assert.ok(iE >= 0 && iE < iI && iI < iC);
    assert.equal(dato(d, 'Congelador adicional').value, 'Sí');
    assert.equal(dato(d, 'Lavadora').value, 'No');
    assert.equal(dato(d, 'Aire acondicionado').value, 'Sí · 2 unidades · inverter');
    assert.equal(dato(d, 'Cargador de vehículo eléctrico'), undefined);
    assert.equal(dato(d, 'Otros').full, true);
    assert.equal(dato(d, 'Tipo de cargador').value, 'Cargador de pared nivel 2');
    assert.equal(dato(d, 'Potencia del cargador').value, '7,4 kW');
    assert.equal(dato(d, 'Horario habitual de carga').value, 'De noche');
  });

  it('la carga del carro no sale si respondió que no', () => {
    const d = armar('previa', { vehiculo_electrico: 'No', ve_horario_carga: 'Día' });
    assert.ok(!labels(d).includes('Carga del vehículo eléctrico'));
  });

  it('instalación: el tipo de aire es opcional y no cambia lo que ya salía', () => {
    assert.equal(dato(armar('instalacion', { elec_aire: true, elec_aire_cantidad: '4' }), 'Aire acondicionado').value, 'Sí · 4 unidades');
    assert.equal(dato(armar('instalacion', { elec_aire: true }), 'Aire acondicionado').value, 'Sí');
  });
});

describe('anexo: proyección de equipos', () => {
  const foto = (titulo) => ({ titulo, bytes: new Uint8Array([1]), comentario: null });
  const anexo = (fotos) =>
    armarActa(
      { visit_type: 'previa', casa: 'Casa 55', visit_date: '2026-11-25', technician_name: 'Ana', form_data: {}, lat: null, lng: null },
      fotos,
      { schema: findSchema('previa') },
    ).anexo;

  it('solo sale la imagen con cotas, a ancho completo; la foto realista limpia no va al acta', () => {
    const a = anexo([
      foto('Fachada de la casa'),
      foto('Render de instalación — propuesta'),
      foto('Render con cotas — nombres y medidas'),
    ]);
    assert.equal(a.fotos.length, 2);
    const render = a.fotos.find((f) => f.title === 'Ubicación proyectada de los equipos');
    assert.ok(render);
    assert.equal(render.anchoCompleto, true);
    assert.equal(a.fotos.find((f) => f.title === 'Fachada de la casa').anchoCompleto, false);
  });

  it('si solo hay la foto realista limpia, no queda anexo de proyección', () => {
    assert.equal(anexo([foto('Render de instalación — propuesta')]), null);
  });
});

describe('visita técnica: textos según el resultado', () => {
  const textos = (doc) => [doc.bajada, ...doc.bloques.flatMap((b) => (b.tipo === 'bullets' || b.tipo === 'info' ? b.items : []))].join('\n');

  it('no viable: sin próximos pasos ni acciones antes de la instalación', () => {
    const t = textos(armar('previa', { aprobado: 'No aprobado' }));
    assert.ok(!t.includes('siguientes pasos'));
    assert.ok(!t.includes('acciones que debe realizar'));
    assert.ok(!t.includes('diseñar la instalación'));
    assert.ok(t.includes('motivos por los que la vivienda no es viable'));
    assert.ok(t.includes('no se continuará con la instalación'));
  });

  it('viable: conserva los textos de siempre', () => {
    const t = textos(armar('previa', { aprobado: 'Aprobado' }));
    assert.ok(t.includes('coordinar los siguientes pasos'));
    assert.ok(t.includes('acciones que debe realizar antes de la instalación'));
    assert.ok(!t.includes('no se continuará'));
  });
});

describe('textos según los datos (QA 2026-12-10, gemelo de la app)', () => {
  const bloques = (doc, tipo) => doc.bloques.filter((b) => b.tipo === tipo);
  const textos = (doc) =>
    [doc.bajada, ...doc.resultado.map((r) => r.text), ...doc.bloques.flatMap((b) => (b.tipo === 'para' || b.tipo === 'callout' ? [b.text] : []))].join('\n');

  it('sin fotos el índice no anuncia el anexo; con fotos sí', () => {
    const sin = armar('previa', {});
    assert.equal(sin.anexo, null);
    assert.ok(!sin.indice.some((i) => i.includes('Registro fotográfico')));
    const con = armarActa(
      { id: 'x', visit_type: 'previa', visit_date: '2026-11-20', casa: 'Casa 1', form_data: {} },
      [{ bytes: null, titulo: 'Fachada' }],
      { schema: findSchema('previa') },
    );
    assert.ok(con.indice.at(-1).includes('Registro fotográfico'));
  });

  it('puesta en marcha: solo cuenta como verificado lo que tiene respuesta', () => {
    const d = armar('comisionamiento', { item_A1_cumple: 'Cumple', item_A2_cumple: 'No cumple' });
    assert.equal(bloques(d, 'stats')[0].items[0].value, '2 de 41');
    const t = textos(d);
    assert.ok(!t.includes('verificó 41 puntos'));
    assert.ok(t.includes('registró el resultado de 2 y 39 quedaron sin dato'));
    assert.ok(t.includes('(2 verificados y 39 sin dato)'));
    const todos = Object.fromEntries(
      findSchema('comisionamiento').sections.flatMap((s) => s.fields).filter((f) => f.key.startsWith('item_') && f.key.endsWith('_cumple')).map((f) => [f.key, 'Cumple']),
    );
    const completa = armar('comisionamiento', todos);
    assert.equal(bloques(completa, 'stats')[0].items[0].value, '41');
    assert.ok(textos(completa).includes('verificó 41 puntos técnicos'));
  });

  it('puesta en marcha: formato del Excel de 2026-12-11 (41 puntos, B4, H9, sin D6/E5)', () => {
    const campos = findSchema('comisionamiento').sections.flatMap((s) => s.fields);
    const puntos = campos.filter((f) => f.key.startsWith('item_') && f.key.endsWith('_cumple')).map((f) => f.key);
    assert.equal(puntos.length, 41);
    for (const k of ['item_B4_cumple', 'item_H9_cumple', 'item_D3_cumple', 'item_E4_cumple']) assert.ok(puntos.includes(k), k);
    for (const k of ['item_B5_cumple', 'item_D4_cumple', 'item_E5_cumple']) assert.ok(!puntos.includes(k), k);
    assert.deepEqual(campos.find((f) => f.key === 'estado_final_comisionamiento').options, ['Aprobado', 'Aprobado con pendientes', 'No aprobado']);
    assert.equal(campos.filter((f) => /^aisl_\d+_referencia$/.test(f.key)).length, 3);
  });

  it('puesta en marcha: pruebas de aislamiento en el resumen y en el Anexo 1', () => {
    const sin = armar('comisionamiento', {});
    assert.ok(!labels(sin).includes('I. Pruebas de aislamiento'));
    const d = armar('comisionamiento', {
      aisl_1_referencia: 'Acometida AC', aisl_1_calibre_mm2: '6', aisl_1_aislamiento_ohm: '500 MΩ', aisl_1_voltaje_v: '1000',
      aisl_1_tiempo_min: '1', aisl_1_fase: 'L1', aisl_1_cumple_aislamiento: 'Cumple', aisl_1_cumple_continuidad: 'Cumple',
      aisl_2_referencia: 'String DC', aisl_2_cumple_aislamiento: 'No cumple', aisl_2_cumple_continuidad: 'Cumple',
    });
    assert.ok(labels(d).includes('I. Pruebas de aislamiento'));
    assert.ok(textos(d).includes('se hicieron dos pruebas de aislamiento de los cables'));
    const tabla = JSON.stringify(bloques(d, 'table').find((b) => b.headers[0] === 'Prueba'));
    assert.ok(tabla.includes('Aislamiento: 500 MΩ'));
    assert.ok(!tabla.includes('500 MΩ Ω'));
    assert.match(tabla, /Tensión de prueba: 1\.?000 V/);
    assert.ok(tabla.includes('NO CUMPLE'));
    const tema = bloques(d, 'themes')[0].rows.find((r) => r.title === 'Aislamiento de los cables');
    assert.equal(tema.chip, '1 DE 2 CUMPLEN');
    assert.equal(tema.sub, '1 no cumple');
  });

  it('puesta en marcha: «Aprobado con pendientes» se muestra como tal', () => {
    const r = armar('comisionamiento', { estado_final_comisionamiento: 'Aprobado con pendientes' }).resultado[0];
    assert.equal(r.pill, 'APROBADO CON PENDIENTES');
    assert.ok(r.text.startsWith('Aprobado con pendientes.'));
  });

  it('abastecimiento: el resumen cuenta también lo que no se verificó', () => {
    assert.ok(armar('abastecimiento', { chk_1_01: 'NO', chk_1_02: 'SI' }).resultado[0].text.includes('Además, quedaron 30 ítems sin verificar.'));
  });

  it('normalización: sin la casilla de pruebas ni pendientes no afirma nada contradictorio', () => {
    const r = armar('normalizacion', {}).resultado[0];
    assert.equal(r.pill, 'SIN CONFIRMAR');
    assert.ok(!r.text.includes('Pendientes: ninguno'));
    assert.ok(r.text.includes('No se confirmó que todas las pruebas pasaran.'));
  });

  it('casillas sin tocar: «Sin verificar»; electrodomésticos sin marcar siguen siendo «No»', () => {
    assert.equal(dato(armar('om', {}), 'Borneras del tablero').value, 'Sin verificar');
    assert.equal(dato(armar('previa', { elec_nevera: true }), 'Lavadora').value, 'No');
  });

  it('mantenimiento: sin baterías no aplica; hallazgos sin escribir salen de los datos', () => {
    const d = armar('om', { estado_baterias: 'No tiene baterías', paneles_con_dano: '15', sistema_operando_llegada: 'No' });
    assert.equal(dato(d, 'Bornes de las baterías').value, 'No aplica');
    assert.equal(dato(d, 'Carga de las baterías (SOC)').value, 'No aplica');
    const h = bloques(d, 'callout').find((c) => c.label === 'Hallazgos');
    assert.ok(h.text.includes('15 paneles con daño visible'));
    assert.ok(h.text.includes('no estaba operando al llegar'));
    assert.equal(h.tono, 'naranja');
    const sin = bloques(armar('om', {}), 'callout').find((c) => c.label === 'Hallazgos');
    assert.equal(sin.text, 'No se encontraron hallazgos durante el mantenimiento.');
  });
});
