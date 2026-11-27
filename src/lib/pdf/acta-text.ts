/**
 * Medición y composición de texto de los PDF de actas.
 *
 * Los PDF de referencia se generan con Chromium, que junta las letras con
 * kerning y ligaduras. Aquí se hace lo mismo con la tabla generada por
 * `tool/pdf_fuentes.py` (Geist 1.3.0), para que cada texto mida lo mismo y
 * los renglones se partan en el mismo sitio. La app tiene el gemelo de este
 * archivo en `sunny_visitas/lib/pdf/acta_text.dart`: cualquier cambio va en
 * los dos.
 */

import { GEIST_METRICS_JSON } from './geist-metrics';

/** Fuente del acta. El valor es el nombre del archivo (sin `.ttf`) y la
 *  clave en la tabla de métricas. */
export const ActaFont = {
  light: 'Geist-Light',
  regular: 'Geist-Regular',
  semibold: 'Geist-SemiBold',
  mono: 'GeistMono-Regular',
  monoBold: 'GeistMono-Bold',
} as const;
export type ActaFont = (typeof ActaFont)[keyof typeof ActaFont];

/** Todas las fuentes, en el orden en que se cargan. */
export const ACTA_FONTS: ActaFont[] = [ActaFont.light, ActaFont.regular, ActaFont.semibold, ActaFont.mono, ActaFont.monoBold];

/** Un tramo de texto que se dibuja de una vez, `dx` puntos a la derecha del
 *  inicio. Entre tramos hay un ajuste de kerning. */
export interface TextChunk {
  text: string;
  dx: number;
}

export interface ShapedText {
  chunks: TextChunk[];
  /** Ancho en puntos, incluido el espaciado tras la última letra (así lo
   *  cuenta Chromium al alinear y al partir renglones). */
  width: number;
}

interface FontJson {
  adv: Record<string, number>;
  lc: Record<string, number>;
  rc: Record<string, number>;
  k: number[][];
  liga: Record<string, number[]>;
}

class Font {
  readonly adv = new Map<number, number>();
  readonly lc = new Map<number, number>();
  readonly rc = new Map<number, number>();
  readonly k: number[][];
  /** "ff" → [código con el que se mide, corte]. corte = -1: se dibuja ese
   *  código (un solo glifo); corte ≥ 0: se dibujan las dos letras, la segunda
   *  a `corte` milésimas de em de la primera. */
  readonly liga = new Map<string, number[]>();

  constructor(j: FontJson) {
    for (const [key, v] of Object.entries(j.adv)) this.adv.set(parseInt(key, 10), Math.trunc(v));
    for (const [key, v] of Object.entries(j.lc)) this.lc.set(parseInt(key, 10), Math.trunc(v));
    for (const [key, v] of Object.entries(j.rc)) this.rc.set(parseInt(key, 10), Math.trunc(v));
    this.k = j.k.map((row) => row.map((v) => Math.trunc(v)));
    for (const [key, v] of Object.entries(j.liga)) this.liga.set(key, v.map((x) => Math.trunc(x)));
  }

  kern(a: number, b: number): number {
    if (this.k.length === 0) return 0;
    const l = this.lc.get(a);
    const r = this.rc.get(b);
    return l === undefined || r === undefined ? 0 : this.k[l][r];
  }
}

// La tabla se interpreta una sola vez, la primera vez que se mide un texto.
let _fonts: Map<string, Font> | null = null;
function fontOf(font: ActaFont): Font {
  if (!_fonts) {
    const j = JSON.parse(GEIST_METRICS_JSON) as Record<string, FontJson>;
    _fonts = new Map(Object.entries(j).map(([key, v]) => [key, new Font(v)]));
  }
  return _fonts.get(font)!;
}

const _interrogacion = 0x3f;

/** Puntos de código de un texto (no unidades UTF-16). */
const runes = (s: string): number[] => Array.from(s, (ch) => ch.codePointAt(0)!);

/** Texto a partir de puntos de código (por tramos: `apply` tiene un límite de argumentos). */
function fromRunes(cps: number[]): string {
  if (cps.length < 4096) return String.fromCodePoint(...cps);
  let out = '';
  for (let i = 0; i < cps.length; i += 4096) out += String.fromCodePoint(...cps.slice(i, i + 4096));
  return out;
}

/**
 * Cuerpo real con el que Chromium dibuja un tamaño en puntos: lo pasa a
 * píxeles CSS y lo recorta a centésimas (8,6 pt → 11,46 px → 8,595 pt). La
 * diferencia es mínima, pero en un renglón completo son décimas de punto.
 */
const _cuerpos = new Map<number, number>([
  [6, 6], [6.3, 6.2925], [6.4, 6.3975], [6.6, 6.6], [6.8, 6.795], [7, 6.9975], [7.2, 7.2], [7.4, 7.395], [7.6, 7.5975],
  [7.8, 7.8], [8, 7.995], [8.2, 8.1975], [8.3, 8.295], [8.4, 8.4], [8.6, 8.595], [8.8, 8.7975], [9, 9], [9.2, 9.195],
  [9.4, 9.3975], [9.6, 9.6], [10, 9.9975], [11.5, 11.4975], [15, 15], [17, 16.995], [26, 25.995],
]);

export const actaSize = (pt: number): number => _cuerpos.get(pt) ?? (Math.floor((pt / 0.75) * 100 + 1e-6) / 100) * 0.75;

/**
 * Deja solo caracteres que la fuente puede dibujar; el resto pasa a "?".
 * Tabuladores y saltos se vuelven espacios (los párrafos se parten antes).
 */
export function actaSafeText(font: ActaFont, s: string): string {
  const f = fontOf(font);
  const out: number[] = [];
  for (const r of runes(s)) {
    if (r === 0x09 || r === 0x0a || r === 0x0d || r === 0xa0) {
      out.push(r === 0xa0 ? 0xa0 : 0x20);
    } else if (r >= 0xe000 && r <= 0xf8ff) {
      out.push(_interrogacion);
    } else if (f.adv.has(r)) {
      out.push(r);
    } else if (r < 0x20 || (r >= 0x7f && r < 0xa0) || r === 0xad || r === 0x200b || r === 0xfeff) {
      // caracteres de control e invisibles: se omiten
    } else {
      out.push(_interrogacion);
    }
  }
  return fromRunes(out);
}

interface Unit {
  /** Código con el que se consulta el ancho y el kerning. */
  cls: number;
  advance: number;
  /** Lo que se dibuja: uno o dos caracteres. */
  draw: string;
  /** Para dos caracteres: desplazamiento del segundo. -1 si es uno solo. */
  cut: number;
}

/** Compone `text` (ya saneado) a `nominal` puntos con `tracking` em de espaciado. */
export function shapeText(font: ActaFont, nominal: number, text: string, { tracking = 0 }: { tracking?: number } = {}): ShapedText {
  const f = fontOf(font);
  const size = actaSize(nominal);
  const ligaduras = tracking === 0 && f.liga.size > 0;
  const units: Unit[] = [];
  const cps = runes(text);
  for (let i = 0; i < cps.length; i++) {
    if (ligaduras && i + 1 < cps.length) {
      const par = String.fromCodePoint(cps[i], cps[i + 1]);
      const l = f.liga.get(par);
      if (l !== undefined) {
        const cp = l[0];
        const corte = l[1];
        units.push({ cls: cp, advance: f.adv.get(cp) ?? 0, draw: corte < 0 ? String.fromCodePoint(cp) : par, cut: corte });
        i++;
        continue;
      }
    }
    const cp = cps[i];
    units.push({ cls: cp, advance: f.adv.get(cp) ?? f.adv.get(_interrogacion) ?? 500, draw: String.fromCodePoint(cp), cut: -1 });
  }

  const esp = tracking * 1000;
  const chunks: TextChunk[] = [];
  let buf = '';
  let chunkStart = 0.0; // milésimas de em
  let pen = 0.0; // dónde va el siguiente glifo
  let natural = 0.0; // dónde quedaría si solo avanzara el propio texto

  const put = (ch: string, x: number, adv: number) => {
    if (buf.length > 0 && Math.abs(x - natural) > 0.001) {
      chunks.push({ text: buf, dx: (chunkStart * size) / 1000 });
      buf = '';
    }
    if (buf.length === 0) chunkStart = x;
    buf += ch;
    natural = x + adv + esp;
  };

  for (let i = 0; i < units.length; i++) {
    const u = units[i];
    if (u.cut < 0) {
      put(u.draw, pen, u.advance);
    } else {
      const par = runes(u.draw);
      const a = par[0];
      const b = par[par.length - 1];
      put(String.fromCodePoint(a), pen, f.adv.get(a) ?? 0);
      put(String.fromCodePoint(b), pen + u.cut, f.adv.get(b) ?? 0);
      natural = pen + u.advance + esp;
    }
    pen += u.advance + esp;
    if (i + 1 < units.length) pen += f.kern(u.cls, units[i + 1].cls);
  }
  if (buf.length > 0) chunks.push({ text: buf, dx: (chunkStart * size) / 1000 });
  return { chunks, width: (pen * size) / 1000 };
}

export const textWidth = (font: ActaFont, size: number, text: string, { tracking = 0 }: { tracking?: number } = {}): number =>
  shapeText(font, size, text, { tracking }).width;

/** ¿Se puede partir el renglón después del carácter `i` de `cps`? */
function _breakAfter(cps: number[], i: number): boolean {
  const c = cps[i];
  if (i + 1 >= cps.length) return false;
  const next = cps[i + 1];
  if (c === 0x20) return next !== 0x20;
  if (next === 0x20) return false;
  const letra = (x: number) => (x >= 0x41 && x <= 0x5a) || (x >= 0x61 && x <= 0x7a) || x >= 0xc0;
  const digito = (x: number) => x >= 0x30 && x <= 0x39;
  if (c === 0x2d) return i > 0 && (letra(cps[i - 1]) || digito(cps[i - 1])) && letra(next);
  if (c === 0x2f) return !digito(next) && next !== 0x2f;
  if (c === 0x2013 || c === 0x2014) return true;
  return false;
}

/**
 * Parte `text` en renglones de `maxWidth` puntos como máximo, igual que el
 * navegador: corta en los espacios (y tras guion o barra), el espacio del
 * corte no cuenta, y una palabra más larga que el renglón se parte por letras.
 * Los saltos de línea del texto se respetan.
 */
export function wrapText(font: ActaFont, size: number, text: string, maxWidth: number, { tracking = 0 }: { tracking?: number } = {}): string[] {
  const out: string[] = [];
  for (const parrafo of text.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')) {
    const limpio = actaSafeText(font, parrafo).replace(/ +/g, ' ').trim();
    if (limpio.length === 0) {
      out.push('');
      continue;
    }
    const cps = runes(limpio);
    let start = 0;
    while (start < cps.length) {
      // Mayor corte posible que quepa.
      let best = -1;
      let end = start;
      for (let i = start; i < cps.length; i++) {
        const ultimo = i === cps.length - 1;
        if (!ultimo && !_breakAfter(cps, i)) continue;
        let stop = i + 1; // exclusivo
        while (stop > start && cps[stop - 1] === 0x20) {
          stop--;
        }
        const w = textWidth(font, size, fromRunes(cps.slice(start, stop)), { tracking });
        if (w <= maxWidth + 0.01) {
          best = i;
          end = stop;
        } else {
          break;
        }
      }
      if (best < 0) {
        // Ni la primera palabra cabe: se parte por letras.
        let i = start + 1;
        while (i < cps.length && cps[i] !== 0x20 && textWidth(font, size, fromRunes(cps.slice(start, i + 1)), { tracking }) <= maxWidth + 0.01) {
          i++;
        }
        out.push(fromRunes(cps.slice(start, i)));
        start = i;
      } else {
        out.push(fromRunes(cps.slice(start, end)));
        start = best + 1;
      }
      while (start < cps.length && cps[start] === 0x20) {
        start++;
      }
    }
  }
  return out;
}
