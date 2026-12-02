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
- Disposición estándar de Sunny: inversor en la pared; torre de baterías en el piso, justo debajo del inversor;
  tablero FV (caja metálica gris de unos 0,40 m de ancho por 0,50 m de alto) en la pared, a la derecha del
  inversor y a su misma altura. Incluye siempre el tablero FV como equipo tipo tablero_fv. Si un obstáculo impide
  esa disposición, adáptala y explícalo en notas.
- Ruta dc: desde el borde superior de la foto (bajante desde la cubierta) hasta el inversor. La DC solo llega al
  inversor. Ruta ac: del inversor al tablero FV, y del tablero FV hacia el tablero del cliente. Recorridos
  ortogonales, como irían en tubería.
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

// ---------------------------------------------------------------------------------------------
// Foto realista (Higgsfield) y anotación sobre ella. Ver docs/proyeccion-equipos.md.

export const PREFIJO_REALISTA = 'Render de instalación';
export const AVISO_IA_MEDIDAS = 'Imagen de referencia generada con IA. Medidas por verificar en sitio.';

/** Instrucción para que Claude ubique los equipos ya pintados en la foto realista y anote nombres y medidas. */
export const SISTEMA_ANOTAR = `Eres un diseñador de instalaciones solares residenciales en Colombia. La foto ya muestra los equipos
instalados. Devuelves sus anotaciones en coordenadas de píxel de la foto tal como la ves (origen arriba a la izquierda).

Reglas:
- Ubica cada equipo visible con una caja ajustada a su contorno y ya_existe_en_foto=true: inversor (tipo inversor),
  torre de baterías (tipo bateria) y tablero FV (tipo tablero_fv). Etiquetas con el nombre del equipo según el acta,
  de máximo 30 caracteres.
- Rutas: traza sobre las tuberías visibles. dc = bajante desde la cubierta al inversor y baterías al inversor.
  ac = inversor al tablero FV y salida del tablero FV hacia el tablero del cliente.
- Cotas: una por acometida, con el texto completo "nombre: medida", por ejemplo "Acometida DC: 17,0 m",
  "AC inversor–tablero FV: ≈0,4 m", "Salida AC a cliente: 5,0 m", y una para "Altura inversor: ≈1,2 m". Usa las
  distancias del acta cuando existan; si no, estima con la escala de la foto y escribe "≈". Máximo 32 caracteres.
  Pon la cota sobre su tubería (desde y hasta en sus extremos).
- obstaculos: lista vacía.
- Estima la escala a partir de los ladrillos u otros objetos conocidos y dila en referencia_escala.
- En notas, qué medidas son del acta y cuáles estimadas.`;

/** Instrucción para el modelo de edición de imágenes. Reglas de Sunny aprendidas en la prueba de la Casa 55. */
export function promptRealista(equipos: Equipos, ajuste?: string): string {
  const modulos = equipos.baterias_cantidad;
  const torre = modulos > 0
    ? `exactly ${modulos} identical white rectangular lithium battery module${modulos === 1 ? '' : 's'} stacked vertically, plus one thinner control module on top, standing on the ground directly under the inverter. No logos, no text.`
    : 'no battery tower: leave the ground under the inverter empty.';
  return `Photorealistic edit of the FIRST image (a real photo of the place where solar equipment will be installed). Keep the framing, camera angle, light, the walls, the doors and windows, the trees and the sky.

ORGANIZE THE ZONE: the area in front of the wall must look clean and tidy, as after a professional installation. Remove benches, pots, plants on the ground in front of the equipment and any clutter. Leave clean, level ground. Trim leaves that would cover the equipment.

Use the SECOND image only as a placement guide: blue box = inverter, green box = battery tower, purple box = PV protection board. Do not copy any boxes, labels, arrows, numbers, dashed lines or colored overlays.

Install exactly these items, and nothing else:
1. Inverter (blue box): one white wall-mounted hybrid solar inverter${equipos.inversor_ancho_m && equipos.inversor_alto_m ? `, about ${Math.round(equipos.inversor_ancho_m * 100)} cm wide and ${Math.round(equipos.inversor_alto_m * 100)} cm tall` : ''}, with a dark grey lower band. Plain front, no logo, no text.
2. Battery tower (green box): ${torre}
3. PV protection board (purple box): one grey metal electrical enclosure, about 40 cm wide and 50 cm tall, on the wall to the right of the inverter at the same height, with a small transparent window showing a row of breakers and a yellow triangular high-voltage warning sticker.

Conduit: grey galvanized metal conduit only (no loose cables), straight runs, clean 90-degree bends, evenly spaced clamps, aligned to the wall. EXACTLY these runs, every run connects two points, no run ends in mid-air:
1. DC: one vertical conduit from the top edge of the wall (roof) straight down into the TOP of the inverter. DC goes only to the inverter.
${modulos > 0 ? '2. Batteries: one short vertical conduit from the top of the battery tower straight up into the BOTTOM of the inverter.\n' : ''}3. AC inverter to board: one short straight HORIZONTAL conduit from the RIGHT side of the inverter directly into the LEFT side of the PV protection board, at mid-height of both. It must visibly enter both boxes.
4. AC output: one straight HORIZONTAL conduit leaving the RIGHT side of the PV protection board towards the house.
No other conduit, pipe stub, branch, cable, junction box, meter, switch or device anywhere. The bottom of the PV protection board has no pipes.

Realistic scale, contact shadows, perspective and light matching the photo. Clean, professional installation.${ajuste?.trim() ? `\n\nAdditional instruction from the technician: ${ajuste.trim()}` : ''}`;
}

const COLOR_LIMPIO: Record<string, string> = COLOR;

/** Anotación limpia para la foto realista: nada encima de los equipos; etiquetas en los costados con una línea fina. */
export function svgLimpio(p: Plano, ancho: number, alto: number): string {
  const s = Math.max(1, ancho / 800);
  const size = 12.5 * s;
  const alt = size * 1.6;
  const sep = 6 * s;
  type It = { txt: string; ax: number; ay: number; color: string };
  const items: It[] = [];
  for (const e of p.equipos) {
    items.push({ txt: e.etiqueta, ax: e.caja.x + e.caja.ancho / 2, ay: e.caja.y + e.caja.alto / 2, color: COLOR_LIMPIO[e.tipo] ?? '#000' });
  }
  for (const k of p.cotas) {
    items.push({ txt: k.texto, ax: (k.desde.x + k.hasta.x) / 2, ay: (k.desde.y + k.hasta.y) / 2, color: '#374151' });
  }
  const out: string[] = [];
  for (const lado of ['izq', 'der'] as const) {
    const grupo = items.filter((it) => (it.ax < ancho / 2) === (lado === 'izq')).sort((a, b) => a.ay - b.ay);
    let ultimo = -Infinity;
    for (const it of grupo) {
      const txt = it.txt.length > 40 ? it.txt.slice(0, 39) + '…' : it.txt;
      const w = txt.length * size * 0.56 + 14 * s;
      const y = Math.min(Math.max(it.ay, ultimo + alt + sep), alto - alt - 20 * s);
      ultimo = y;
      const x = lado === 'izq' ? 10 * s : ancho - w - 10 * s;
      const bx = lado === 'izq' ? x + w : x;
      out.push(`<line x1="${bx}" y1="${y}" x2="${it.ax}" y2="${it.ay}" stroke="rgba(0,0,0,0.55)" stroke-width="${3 * s}"/>`);
      out.push(`<line x1="${bx}" y1="${y}" x2="${it.ax}" y2="${it.ay}" stroke="#fff" stroke-width="${1.4 * s}"/>`);
      out.push(`<circle cx="${it.ax}" cy="${it.ay}" r="${4 * s}" fill="#fff" stroke="${it.color}" stroke-width="${2 * s}"/>`);
      out.push(`<rect x="${x}" y="${y - alt / 2}" width="${w}" height="${alt}" rx="${4 * s}" fill="rgba(255,255,255,0.93)" stroke="${it.color}" stroke-width="${1.5 * s}"/>`);
      out.push(`<rect x="${x}" y="${y - alt / 2}" width="${4 * s}" height="${alt}" rx="${2 * s}" fill="${it.color}"/>`);
      out.push(`<text x="${x + 9 * s}" y="${y + size * 0.36}" font-family="Arial, Helvetica, sans-serif" font-size="${size}" font-weight="bold" fill="#111">${esc(txt)}</text>`);
    }
  }
  out.push(`<rect x="${8 * s}" y="${alto - 24 * s}" width="${AVISO_IA_MEDIDAS.length * 11 * s * 0.56 + 12 * s}" height="${18 * s}" rx="${3 * s}" fill="rgba(0,0,0,0.6)"/>`);
  out.push(`<text x="${14 * s}" y="${alto - 11 * s}" font-family="Arial, Helvetica, sans-serif" font-size="${11 * s}" fill="#fff">${esc(AVISO_IA_MEDIDAS)}</text>`);
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${ancho}" height="${alto}">${out.join('')}</svg>`;
}

/** Solo se aceptan para guardar imágenes realistas servidas por el CDN de Higgsfield. */
export function esUrlRealistaPermitida(url: string): boolean {
  try {
    const u = new URL(url);
    // CDN donde Higgsfield entrega los resultados (visto en las respuestas de su API, 2026-12).
    return u.protocol === 'https:' && (u.hostname === 'd3u0tzju9qaucj.cloudfront.net' || /(^|\.)higgsfield\.ai$/.test(u.hostname));
  } catch {
    return false;
  }
}
