// Pruebas de la proyección de equipos (plano.ts): datos enviados, textos y dibujo.
//   npm test
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';

const { Plano, Equipos, datosParaClaude, descripcionFoto, costoUsd, svgPlano, AVISO_IA, PREFIJO_DESCRIPCION } = await import('./plano.ts');

const plano = {
  escala_px_por_metro: 340,
  referencia_escala: 'hiladas de ladrillo',
  equipos: [{ tipo: 'inversor', etiqueta: 'Inversor <Deye> & 15K', caja: { x: 670, y: 556, ancho: 180, alto: 238 }, ya_existe_en_foto: false }],
  rutas: [
    { tipo: 'dc', etiqueta: 'Bajante DC', puntos: [{ x: 600, y: 0 }, { x: 600, y: 600 }, { x: 670, y: 600 }] },
    { tipo: 'ac', etiqueta: 'sin puntos', puntos: [{ x: 1, y: 1 }] },
  ],
  cotas: [{ texto: 'Bajante DC 17,0 m', desde: { x: 580, y: 0 }, hasta: { x: 580, y: 600 } }],
  obstaculos: [{ descripcion: 'Una descripción larguísima que no debería caber completa en la etiqueta', caja: { x: 1100, y: 10, ancho: 60, alto: 60 } }],
  notas: ['Verificar el muro'],
};

describe('proyección de equipos', () => {
  it('el esquema acepta un plano completo y rechaza un tipo de equipo desconocido', () => {
    assert.ok(Plano.safeParse(plano).success);
    const malo = { ...plano, equipos: [{ ...plano.equipos[0], tipo: 'aire' }] };
    assert.equal(Plano.safeParse(malo).success, false);
  });

  it('los equipos exigen modelo de inversor y cantidad de baterías', () => {
    assert.ok(Equipos.safeParse({ inversor_modelo: 'Deye 15 kW', baterias_cantidad: 4 }).success);
    assert.equal(Equipos.safeParse({ inversor_modelo: ' ', baterias_cantidad: 4 }).success, false);
    assert.equal(Equipos.safeParse({ inversor_modelo: 'Deye', baterias_cantidad: 2.5 }).success, false);
  });

  it('los datos del acta convierten distancias con coma y dejan null lo vacío', () => {
    const d = datosParaClaude({ distancia_cubierta_inversor: '17,5', distancia_tablero_inversor: '' }, 'Casa 55', { inversor_modelo: 'Deye 15 kW', baterias_cantidad: 4 });
    assert.equal(d.distancia_cubierta_inversor_m, 17.5);
    assert.equal(d.distancia_tablero_inversor_m, null);
    assert.equal(d.baterias.cantidad, 4);
    assert.equal(d.inversor.ancho_m, null);
  });

  it('la descripción de la foto la reconoce el PDF como render', () => {
    assert.ok(descripcionFoto(undefined).startsWith(PREFIJO_DESCRIPCION));
    assert.equal(descripcionFoto(''), 'Render con cotas — propuesta inicial');
    assert.equal(descripcionFoto('  mueve las baterías  '), 'Render con cotas — mueve las baterías');
  });

  it('el costo usa los precios de Opus 5.5', () => {
    assert.equal(costoUsd(4894, 6232), 0.144);
  });

  it('el SVG escapa textos, recorta etiquetas largas, omite rutas de un punto y lleva el aviso de IA', () => {
    const svg = svgPlano(plano, 1176, 1568);
    assert.ok(svg.includes('Inversor &lt;Deye&gt; &amp; 15K'));
    assert.ok(!svg.includes('<Deye>'));
    assert.ok(svg.includes('…'));
    assert.ok(!svg.includes('sin puntos'));
    assert.ok(svg.includes(AVISO_IA));
    assert.ok(svg.startsWith('<svg') && svg.endsWith('</svg>'));
  });
});
