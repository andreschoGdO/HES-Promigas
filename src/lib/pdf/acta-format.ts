/**
 * Formato de datos para los PDF de actas: fechas en palabras, decimales con
 * coma, vacíos. Gemelo en la app: `sunny_visitas/lib/pdf/acta_format.dart`.
 */

const _meses = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
];
const _mesesCortos = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/** Listas y objetos como los escribe Dart (`[a, b]`, `{k: v}`), para que un
 *  valor inesperado en el formulario dé el mismo texto en la app y en la web. */
function _comoDart(v: unknown): string {
  if (v === null || v === undefined) return 'null';
  if (Array.isArray(v)) return `[${v.map(_comoDart).join(', ')}]`;
  if (typeof v === 'object') {
    return `{${Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k}: ${_comoDart(x)}`).join(', ')}}`;
  }
  return String(v);
}

/** Texto de un valor del formulario; '' si no hay dato. */
export function txt(v: unknown): string {
  if (v === null || v === undefined) return '';
  if (typeof v === 'boolean') return v ? 'Sí' : 'No';
  if (typeof v === 'object') return _comoDart(v).trim();
  return String(v).trim();
}

export const vacio = (v: unknown): boolean => txt(v).length === 0;

/** [año, mes, día] de una fecha `AAAA-MM-DD…`, o null. */
export function partesFecha(iso: string | null | undefined): [number, number, number] | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? '');
  if (m === null) return null;
  const mes = parseInt(m[2], 10);
  if (mes < 1 || mes > 12) return null;
  return [parseInt(m[1], 10), mes, parseInt(m[3], 10)];
}

/** ¿Son la misma fecha? (dos null también lo son, como al comparar en Dart). */
export const mismaFecha = (a: [number, number, number] | null, b: [number, number, number] | null): boolean =>
  a === null || b === null ? a === b : a[0] === b[0] && a[1] === b[1] && a[2] === b[2];

/** `2026-11-20` → `20 de noviembre de 2026`. Lo que no sea fecha se devuelve igual. */
export function fechaLarga(iso: string | null | undefined): string {
  const p = partesFecha(iso);
  if (p === null) return (iso ?? '').trim();
  return `${p[2]} de ${_meses[p[1] - 1]} de ${p[0]}`;
}

/**
 * Rango de dos días: `17 al 20 de noviembre de 2026`. Si son de meses
 * distintos: `28 de octubre al 3 de noviembre de 2026`.
 */
export function rangoFechas(desde: string | null | undefined, hasta: string | null | undefined): string {
  const a = partesFecha(desde);
  const b = partesFecha(hasta);
  if (a === null) return fechaLarga(hasta);
  if (b === null || mismaFecha(a, b)) return fechaLarga(desde);
  if (a[0] === b[0] && a[1] === b[1]) return `${a[2]} al ${b[2]} de ${_meses[b[1] - 1]} de ${b[0]}`;
  if (a[0] === b[0]) return `${a[2]} de ${_meses[a[1] - 1]} al ${b[2]} de ${_meses[b[1] - 1]} de ${b[0]}`;
  return `${fechaLarga(desde)} al ${fechaLarga(hasta)}`;
}

/** `entre el 17 y el 20 de noviembre de 2026`. */
export function entreFechas(desde: string | null | undefined, hasta: string | null | undefined): string {
  const a = partesFecha(desde);
  const b = partesFecha(hasta);
  if (a === null || b === null) return `el ${fechaLarga(desde ?? hasta)}`;
  if (a[0] === b[0] && a[1] === b[1]) return `entre el ${a[2]} y el ${b[2]} de ${_meses[b[1] - 1]} de ${b[0]}`;
  if (a[0] === b[0]) return `entre el ${a[2]} de ${_meses[a[1] - 1]} y el ${b[2]} de ${_meses[b[1] - 1]} de ${b[0]}`;
  return `entre el ${fechaLarga(desde)} y el ${fechaLarga(hasta)}`;
}

/** `9:41 a. m.` (sin cero a la izquierda), como en los PDF de referencia. */
export function hora12(h: number, m: number): string {
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${h12}:${String(m).padStart(2, '0')} ${h < 12 ? 'a. m.' : 'p. m.'}`;
}

/** Hora de un campo `HH:MM[:SS]` → `6:40 p. m.`; '' si no es una hora. */
export function horaCampo(v: unknown): string {
  const m = /^(\d{1,2}):(\d{2})/.exec(txt(v));
  if (m === null) return '';
  return hora12(parseInt(m[1], 10), parseInt(m[2], 10));
}

/** `20 de noviembre de 2026, 10:42 a. m.` en hora local. */
export const fechaHoraLarga = (d: Date): string =>
  `${d.getDate()} de ${_meses[d.getMonth()]} de ${d.getFullYear()}, ${hora12(d.getHours(), d.getMinutes())}`;

/** Etiqueta corta de mes para el gráfico: `oct-26`. */
export const mesCorto = (anio: number, mes: number): string => `${_mesesCortos[mes - 1]}-${String(anio % 100).padStart(2, '0')}`;

/**
 * Número de un campo como texto en formato colombiano: `121.4` → `121,4`;
 * `1284.6` → `1.284,6`. Lo que no sea número se devuelve igual.
 */
export function numero(v: unknown): string {
  const s = txt(v).replace(/,/g, '.');
  if (!/^-?\d+(\.\d+)?$/.test(s)) return txt(v);
  const neg = s.startsWith('-');
  const partes = (neg ? s.substring(1) : s).split('.');
  const ent = partes[0].replace(/^0+(?=\d)/, '');
  let buf = '';
  for (let i = 0; i < ent.length; i++) {
    if (i > 0 && (ent.length - i) % 3 === 0) buf += '.';
    buf += ent[i];
  }
  return `${neg ? '-' : ''}${buf}${partes.length > 1 ? `,${partes[1]}` : ''}`;
}

/** Número con unidad: `75 kVA`. '' si no hay dato. */
export const conUnidad = (v: unknown, unidad: string): string => (vacio(v) ? '' : `${numero(v)} ${unidad}`);

/** Número de un campo (coma o punto decimal), o null. Acepta lo mismo que
 *  `double.tryParse` de Dart. */
export function aDouble(v: unknown): number | null {
  const s = txt(v).replace(/,/g, '.').trim();
  if (!/^[+-]?(?:(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|Infinity|NaN)$/.test(s)) return null;
  return Number(s);
}

/** Coordenadas `[lat, lng]` de un texto libre, o null. */
export function coordenadas(v: unknown): [number, number] | null {
  const m = /(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/.exec(txt(v));
  if (m === null) return null;
  const lat = parseFloat(m[1]);
  const lng = parseFloat(m[2]);
  if (Math.abs(lat) > 90 || Math.abs(lng) > 180) return null;
  return [lat, lng];
}

export const coord5 = (v: number): string => v.toFixed(5);

/** Une las partes no vacías con " · ", sin repetir. */
export function unir(partes: Iterable<string | null | undefined>, sep = ' · '): string {
  const out: string[] = [];
  for (const p of partes) {
    const t = (p ?? '').trim();
    if (t.length > 0 && !out.includes(t)) out.push(t);
  }
  return out.join(sep);
}

/** Primera letra en mayúscula. */
export const capital = (s: string): string => (s.length === 0 ? s : s[0].toUpperCase() + s.substring(1));

/** Punto final si el texto no termina en puntuación. */
export function conPunto(s: string): string {
  const t = s.trim();
  if (t.length === 0) return t;
  return /[.!?…:]$/.test(t) ? t : `${t}.`;
}
