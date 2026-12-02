// Proyección de equipos sobre la foto del sitio (acta de visita técnica).
// Claude no genera la imagen: devuelve este plano en JSON y el servidor lo dibuja
// encima de la foto (ver generar.ts). Este archivo es puro (sin red ni sharp) para
// poder probarlo.
import { z } from 'zod';

/** Lado largo con que se envía la foto a Claude; las coordenadas del plano van en ese espacio. */
export const MAX_LADO = 1568;
export const PREFIJO_DESCRIPCION = 'Render con cotas';
export const MODELO = 'claude-opus-5-5';

const Caja = z.object({ x: z.number(), y: z.number(), ancho: z.number(), alto: z.number() });
const Punto = z.object({ x: z.number(), y: z.number() });

export const Plano = z.object({
  escala_px_por_metro: z.number(),
  referencia_escala: z.string(),
  equipos: z.array(
    z.object({
      tipo: z.enum(['inversor', 'bateria', 'tablero_fv', 'tablero_cliente']),
      etiqueta: z.string(),
      caja: Caja,
      ya_existe_en_foto: z.boolean(),
    }),
  ),
  rutas: z.array(z.object({ tipo: z.enum(['dc', 'ac']), etiqueta: z.string(), puntos: z.array(Punto) })),
  cotas: z.array(z.object({ texto: z.string(), desde: Punto, hasta: Punto })),
  obstaculos: z.array(z.object({ descripcion: z.string(), caja: Caja })),
  notas: z.array(z.string()),
});
export type Plano = z.infer<typeof Plano>;

/** Equipos que el técnico elige al pedir la proyección (el acta de visita técnica no los trae). */
export const Equipos = z.object({
  inversor_modelo: z.string().trim().min(1),
  baterias_cantidad: z.number().int().min(0).max(16),
  bateria_modelo: z.string().trim().optional(),
  inversor_ancho_m: z.number().positive().optional(),
  inversor_alto_m: z.number().positive().optional(),
});
export type Equipos = z.infer<typeof Equipos>;

export const SISTEMA = `Eres un diseñador de instalaciones solares residenciales en Colombia. Recibes la foto de una pared o
espacio donde se instalarán los equipos y los datos del acta de visita. Devuelves un plano de ubicación en
coordenadas de píxel de la foto tal como la ves (origen arriba a la izquierda).

Reglas:
- Estima la escala (píxeles por metro) a partir de objetos de tamaño conocido en la foto (puertas ~2,0 m de alto,
  tomas a ~0,30 m del piso, hiladas de ladrillo, baldosas) y di cuál usaste en referencia_escala.
- Dibuja cada equipo a escala. Si el acta no trae las medidas, usa las típicas del modelo y dilo en notas.
  Inversor y baterías sobre una pared libre, borde inferior del inversor a unos 0,8-1,2 m del piso, con al menos
  0,3 m libres alrededor.
- No coloques equipos ni rutas sobre ventanas, aires acondicionados, tomas, tuberías u otros obstáculos.
  Marca solo los obstáculos que afectan la ubicación o las rutas, como máximo 4. Ningún equipo puede quedar encima
  de un obstáculo marcado.
- Ruta dc: desde el borde superior de la foto (bajante desde la cubierta) hasta el inversor. Ruta ac: desde el
  inversor hasta el tablero del cliente. Recorridos ortogonales, como irían en tubería.
- Si el tablero del cliente aparece en la foto, ubícalo donde está y marca ya_existe_en_foto=true. Si no aparece,
  no lo inventes: lleva la ruta ac hasta el borde de la foto por donde estaría y explícalo en notas.
- Cotas en metros (con coma decimal) para la bajante DC, la distancia inversor-tablero y la altura del inversor.
- Textos cortos, porque se dibujan sobre la foto: etiquetas de equipos y rutas de máximo 30 caracteres, textos de
  cotas de máximo 22 (por ejemplo "Bajante DC 17,0 m"), descripciones de obstáculos de máximo 25. Los detalles van
  en notas.
- En notas, todo lo que el técnico debe verificar en sitio.`;

/** Datos del acta que se envían a Claude junto con la foto. */
export function datosParaClaude(formData: Record<string, unknown>, casa: string | null, equipos: Equipos) {
  const num = (k: string) => {
    const v = Number(String(formData[k] ?? '').replace(',', '.'));
    return Number.isFinite(v) && String(formData[k] ?? '').trim() !== '' ? v : null;
  };
  return {
    casa,
    inversor: {
      modelo: equipos.inversor_modelo,
      ancho_m: equipos.inversor_ancho_m ?? null,
      alto_m: equipos.inversor_alto_m ?? null,
    },
    baterias: { cantidad: equipos.baterias_cantidad, modelo: equipos.bateria_modelo ?? null },
    distancia_cubierta_inversor_m: num('distancia_cubierta_inversor'),
    distancia_tablero_inversor_m: num('distancia_tablero_inversor'),
    tipo_cubierta: formData['tipo_cubierta'] ?? null,
    ubicacion_equipos: formData['instalacion_equipos_ubicacion'] ?? null,
  };
}

export function descripcionFoto(ajuste: string | undefined): string {
  const a = (ajuste ?? '').trim();
  return `${PREFIJO_DESCRIPCION} — ${a ? a.slice(0, 80) : 'propuesta inicial'}`;
}

/** Costo aproximado en USD con los precios de Claude Opus 5.5 ($4 / $20 por millón de tokens). */
export function costoUsd(inputTokens: number, outputTokens: number): number {
  return Math.round(((inputTokens * 4 + outputTokens * 20) / 1e6) * 1000) / 1000;
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const COLOR: Record<string, string> = { inversor: '#1f6feb', bateria: '#2da44e', tablero_fv: '#8250df', tablero_cliente: '#6e7781' };
export const AVISO_IA = 'Imagen de referencia generada con IA. Verificar en sitio.';

/** Capa SVG con equipos, rutas, cotas y obstáculos, del mismo tamaño que la foto. */
export function svgPlano(p: Plano, ancho: number, alto: number): string {
  const s = Math.max(1, ancho / 800);
  const etiqueta = (x: number, y: number, txt0: string, fondo: string, color = '#fff', size = 13 * s, max = 40) => {
    const txt = txt0.length > max ? txt0.slice(0, max - 1) + '…' : txt0;
    const w = txt.length * size * 0.56 + 8 * s;
    const cx = Math.min(Math.max(x, 4 * s), ancho - w - 2 * s);
    const cy = Math.min(Math.max(y, size + 2 * s), alto - 4 * s);
    return (
      `<rect x="${cx - 4 * s}" y="${cy - size}" width="${w}" height="${size * 1.35}" rx="${3 * s}" fill="${fondo}"/>` +
      `<text x="${cx}" y="${cy}" font-family="Arial, Helvetica, sans-serif" font-size="${size}" font-weight="bold" fill="${color}">${esc(txt)}</text>`
    );
  };
  const out: string[] = [
    `<defs><marker id="f" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="context-stroke"/></marker></defs>`,
  ];
  for (const o of p.obstaculos) {
    const c = o.caja;
    out.push(`<rect x="${c.x}" y="${c.y}" width="${c.ancho}" height="${c.alto}" fill="rgba(207,34,46,0.12)" stroke="#cf222e" stroke-width="${2 * s}" stroke-dasharray="${8 * s} ${5 * s}"/>`);
    out.push(etiqueta(c.x + 4 * s, c.y + 16 * s, `Evitar: ${o.descripcion}`, 'rgba(207,34,46,0.85)', '#fff', 11 * s));
  }
  for (const r of p.rutas) {
    if (r.puntos.length < 2) continue;
    const color = r.tipo === 'dc' ? '#d4a72c' : '#bc4c00';
    const pts = r.puntos.map((q) => `${q.x},${q.y}`).join(' ');
    out.push(`<polyline points="${pts}" fill="none" stroke="${color}" stroke-width="${4 * s}" stroke-dasharray="${r.tipo === 'dc' ? `${10 * s} ${6 * s}` : 'none'}" marker-end="url(#f)"/>`);
    const i = Math.max(1, Math.floor(r.puntos.length / 2));
    const a0 = r.puntos[i - 1];
    const a1 = r.puntos[i] ?? a0;
    out.push(etiqueta((a0.x + a1.x) / 2 + 8 * s, (a0.y + a1.y) / 2, r.etiqueta, color));
  }
  for (const e of p.equipos) {
    const c = e.caja;
    const col = COLOR[e.tipo] ?? '#000';
    out.push(`<rect x="${c.x}" y="${c.y}" width="${c.ancho}" height="${c.alto}" fill="${e.ya_existe_en_foto ? 'none' : col + '55'}" stroke="${col}" stroke-width="${3 * s}"/>`);
    out.push(etiqueta(c.x + 4 * s, c.y - 6 * s, e.etiqueta, col));
  }
  for (const k of p.cotas) {
    out.push(`<line x1="${k.desde.x}" y1="${k.desde.y}" x2="${k.hasta.x}" y2="${k.hasta.y}" stroke="#fff" stroke-width="${2 * s}" marker-start="url(#f)" marker-end="url(#f)"/>`);
    out.push(etiqueta((k.desde.x + k.hasta.x) / 2 + 6 * s, (k.desde.y + k.hasta.y) / 2, k.texto, 'rgba(255,255,255,0.9)', '#000'));
  }
  out.push(etiqueta(10 * s, alto - 12 * s, AVISO_IA, 'rgba(0,0,0,0.75)', '#fff', 12 * s, 200));
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${ancho}" height="${alto}">${out.join('')}</svg>`;
}
