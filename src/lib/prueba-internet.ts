// Cálculos de la prueba de internet móvil que el técnico corre desde el celular en la
// visita técnica. El navegador no puede leer operador ni intensidad (dBm): esos se
// siguen digitando o los llena la app nativa.

export interface Transferencia {
  bytes: number;
  ms: number;
}

export interface ResultadoPrueba {
  bajadaMbps: number | null;
  subidaMbps: number | null;
  latenciaMs: number | null;
}

export function mbps(bytes: number, ms: number): number | null {
  if (!(ms > 0)) return null;
  return (bytes * 8) / 1_000_000 / (ms / 1000);
}

export function mediana(valores: number[]): number | null {
  if (valores.length === 0) return null;
  const v = [...valores].sort((a, b) => a - b);
  const m = Math.floor(v.length / 2);
  return v.length % 2 === 1 ? v[m] : (v[m - 1] + v[m]) / 2;
}

const unDecimal = (n: number | null) => (n === null ? null : Math.round(n * 10) / 10);

export function resumirPrueba(p: {
  pingsMs: number[];
  bajada: Transferencia | null;
  subida: Transferencia | null;
}): ResultadoPrueba {
  const lat = mediana(p.pingsMs);
  return {
    bajadaMbps: unDecimal(p.bajada ? mbps(p.bajada.bytes, p.bajada.ms) : null),
    subidaMbps: unDecimal(p.subida ? mbps(p.subida.bytes, p.subida.ms) : null),
    latenciaMs: lat === null ? null : Math.round(lat),
  };
}

/** Tamaños de la prueba: suficientes para medir en 4G sin gastar muchos datos (~6 MB en total). */
export const BYTES_BAJADA = 4_000_000;
export const BYTES_SUBIDA = 1_500_000;
export const MAX_BYTES_BAJADA = 8_000_000;
export const MAX_BYTES_SUBIDA = 4_000_000;
export const RUTA_PRUEBA = '/api/visits/prueba-internet';

/** Corre la prueba en el navegador contra nuestro servidor. */
export async function correrPrueba(): Promise<ResultadoPrueba> {
  const sinCache = () => `${RUTA_PRUEBA}?t=${Date.now()}-${Math.random().toString(36).slice(2)}`;

  const pingsMs: number[] = [];
  for (let i = 0; i < 6; i++) {
    const t0 = performance.now();
    const r = await fetch(`${sinCache()}&bytes=0`, { cache: 'no-store' });
    await r.arrayBuffer();
    if (r.ok && i > 0) pingsMs.push(performance.now() - t0); // el primero abre la conexión
  }

  let bajada: Transferencia | null = null;
  {
    const t0 = performance.now();
    const r = await fetch(`${sinCache()}&bytes=${BYTES_BAJADA}`, { cache: 'no-store' });
    const buf = await r.arrayBuffer();
    if (r.ok) bajada = { bytes: buf.byteLength, ms: performance.now() - t0 };
  }

  let subida: Transferencia | null = null;
  {
    const cuerpo = new Uint8Array(BYTES_SUBIDA);
    for (let i = 0; i < cuerpo.length; i += 65536) crypto.getRandomValues(cuerpo.subarray(i, i + 65536));
    const t0 = performance.now();
    const r = await fetch(sinCache(), { method: 'POST', body: cuerpo, cache: 'no-store', headers: { 'content-type': 'application/octet-stream' } });
    await r.arrayBuffer();
    if (r.ok) subida = { bytes: cuerpo.byteLength, ms: performance.now() - t0 };
  }

  return resumirPrueba({ pingsMs, bajada, subida });
}
