// Pruebas de los cálculos de la prueba de internet móvil (prueba-internet.ts).
//   npm test
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';

const { mbps, mediana, resumirPrueba } = await import('./prueba-internet.ts');

describe('prueba de internet móvil: cálculos', () => {
  it('mbps convierte bytes y milisegundos a megabits por segundo', () => {
    assert.equal(mbps(1_250_000, 1000), 10);
    assert.equal(mbps(0, 1000), 0);
    assert.equal(mbps(1000, 0), null);
  });

  it('mediana resiste un valor atípico', () => {
    assert.equal(mediana([40, 42, 900, 41, 43]), 42);
    assert.equal(mediana([10, 20]), 15);
    assert.equal(mediana([]), null);
  });

  it('resumirPrueba redondea a un decimal y deja la latencia entera', () => {
    const r = resumirPrueba({ pingsMs: [52.4, 48.9, 300, 50.1, 49.7], bajada: { bytes: 4_000_000, ms: 1600 }, subida: { bytes: 1_000_000, ms: 900 } });
    assert.deepEqual(r, { bajadaMbps: 20, subidaMbps: 8.9, latenciaMs: 50 });
  });

  it('una medición fallida queda en null, no en cero', () => {
    const r = resumirPrueba({ pingsMs: [], bajada: null, subida: { bytes: 1_000_000, ms: 0 } });
    assert.deepEqual(r, { bajadaMbps: null, subidaMbps: null, latenciaMs: null });
  });
});
