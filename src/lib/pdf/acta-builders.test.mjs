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
