/**
 * Modelo del documento: lo que el maquetador dibuja.
 *
 * Equivale al JSON que alimenta la plantilla del equipo de diseño. Un
 * *armador* por tipo de acta (`acta-builders.ts`) convierte la visita en
 * este modelo; el maquetador (`acta-layout.ts`) no sabe nada de visitas.
 * Gemelo en la app: `sunny_visitas/lib/pdf/acta_doc.dart`.
 *
 * Cada pieza es un tipo y, con el mismo nombre, la función que la crea (así
 * los armadores se leen igual que en Dart: `SectionB('02', 'Título')`).
 */

/** Familia visual: de cara al cliente (Promigas) o interna (Sunny). */
export const Marca = { cliente: 'cliente', interna: 'interna' } as const;
export type Marca = (typeof Marca)[keyof typeof Marca];

/** Color de acento de una píldora, barra o chip. */
export const Tono = { teal: 'teal', naranja: 'naranja', gris: 'gris' } as const;
export type Tono = (typeof Tono)[keyof typeof Tono];

export interface ActaDoc {
  marca: Marca;
  /** Texto del chip de la portada ("SUSCRIPCIÓN SOLAR · ACTA DE VISITA"). */
  chip: string;
  titulo: string;
  /** Texto introductorio bajo el título. */
  bajada: string;
  /** Texto arriba a la izquierda de las páginas interiores. */
  encabezado: string;
  /** Texto del pie, a la izquierda de "Página X de Y". */
  pie: string;
  /** Título en los metadatos del PDF. */
  tituloPdf: string;
  /** Las tres columnas bajo el título. */
  meta: MetaCol[];
  /** "Qué encontrarás en este documento" (solo actas de cliente). */
  indice: string[];
  resultado: ResultRow[];
  bloques: Block[];
  anexo: Annex | null;
}

export const ActaDoc = (
  o: Omit<ActaDoc, 'indice' | 'resultado' | 'anexo'> & { indice?: string[]; resultado?: ResultRow[]; anexo?: Annex | null },
): ActaDoc => ({ ...o, indice: o.indice ?? [], resultado: o.resultado ?? [], anexo: o.anexo ?? null });

export interface MetaCol {
  label: string;
  value: string;
  sub: string | null;
}
export const MetaCol = (label: string, value: string, sub: string | null = null): MetaCol => ({ label, value, sub });

export interface ResultRow {
  label: string;
  /** Estado en píldora bajo la etiqueta (VIABLE, ENTREGADA…). */
  pill: string | null;
  pillTono: Tono;
  text: string;
  /** Color de la etiqueta y de la barra vertical. */
  tono: Tono;
}
export const ResultRow = (o: { label: string; pill?: string | null; pillTono?: Tono; text: string; tono?: Tono }): ResultRow => ({
  label: o.label,
  pill: o.pill ?? null,
  pillTono: o.pillTono ?? Tono.teal,
  text: o.text,
  tono: o.tono ?? Tono.teal,
});

/** Lo que sigue empieza en una página nueva. */
export interface PageBreakB {
  tipo: 'pageBreak';
}
export const PageBreakB = (): PageBreakB => ({ tipo: 'pageBreak' });

/** Título de sección numerado ("02  Información de tu vivienda…"). */
export interface SectionB {
  tipo: 'section';
  num: string;
  title: string;
}
export const SectionB = (num: string, title: string): SectionB => ({ tipo: 'section', num, title });

/** Subtítulo de grupo en mayúsculas teal. */
export interface LabelB {
  tipo: 'label';
  text: string;
}
export const LabelB = (text: string): LabelB => ({ tipo: 'label', text });

export const ParaStyle = {
  /** Gris, 8,6: introducción de una sección. */
  introGris: 'introGris',
  /** Oscuro, 8,2: contexto bajo un subtítulo de grupo. */
  contexto: 'contexto',
  /** Gris, 7,8: nota aclaratoria o glosario. */
  nota: 'nota',
  /** Oscuro, 9,2: texto de constancia antes de las firmas. */
  constancia: 'constancia',
} as const;
export type ParaStyle = (typeof ParaStyle)[keyof typeof ParaStyle];

export interface ParaB {
  tipo: 'para';
  text: string;
  style: ParaStyle;
}
export const ParaB = (text: string, style: ParaStyle): ParaB => ({ tipo: 'para', text, style });

export const KvKind = { normal: 'normal', vacio: 'vacio', enlace: 'enlace', si: 'si', no: 'no' } as const;
export type KvKind = (typeof KvKind)[keyof typeof KvKind];

export interface KvItem {
  label: string;
  value: string;
  kind: KvKind;
  url: string | null;
  /** Ocupa todo el ancho, en fila propia (textos largos). */
  full: boolean;
}
export const KvItem = (label: string, value: string, o: { kind?: KvKind; url?: string | null; full?: boolean } = {}): KvItem => ({
  label,
  value,
  kind: o.kind ?? KvKind.normal,
  url: o.url ?? null,
  full: o.full ?? false,
});

/** Filas dato-valor en 2 o 3 columnas. */
export interface KvB {
  tipo: 'kv';
  items: KvItem[];
  cols: number;
}
export const KvB = (items: KvItem[], o: { cols?: number } = {}): KvB => ({ tipo: 'kv', items, cols: o.cols ?? 2 });

/** Recuadro de texto con etiqueta (hallazgos, diagnóstico, acción requerida). */
export interface CalloutB {
  tipo: 'callout';
  label: string;
  text: string;
  tono: Tono;
  /** No se separa del recuadro que le sigue (hallazgos + acción requerida). */
  conSiguiente: boolean;
}
export const CalloutB = (label: string, text: string, o: { tono?: Tono; conSiguiente?: boolean } = {}): CalloutB => ({
  tipo: 'callout',
  label,
  text,
  tono: o.tono ?? Tono.gris,
  conSiguiente: o.conSiguiente ?? false,
});

/** Gráfico de barras del consumo. */
export interface ChartB {
  tipo: 'chart';
  labels: string[];
  values: number[];
  /** Promedio ya formateado ("619"). */
  promedio: string;
  nota: string;
}
export const ChartB = (o: { labels: string[]; values: number[]; promedio: string; nota: string }): ChartB => ({ tipo: 'chart', ...o });

/** Números de serie en cuadrícula de 4. */
export interface SerialsB {
  tipo: 'serials';
  label: string;
  items: string[];
}
export const SerialsB = (label: string, items: string[]): SerialsB => ({ tipo: 'serials', label, items });

export interface BulletsB {
  tipo: 'bullets';
  items: string[];
}
export const BulletsB = (items: string[]): BulletsB => ({ tipo: 'bullets', items });

export interface SigItem {
  role: string;
  name: string;
  /** "Firma certificada el … · GPS …". */
  note: string | null;
  /** PNG de la firma. */
  image: Uint8Array | null;
}
export const SigItem = (o: { role: string; name: string; note?: string | null; image?: Uint8Array | null }): SigItem => ({
  role: o.role,
  name: o.name,
  note: o.note ?? null,
  image: o.image ?? null,
});

export interface SignaturesB {
  tipo: 'signatures';
  items: SigItem[];
}
export const SignaturesB = (items: SigItem[]): SignaturesB => ({ tipo: 'signatures', items });

/** Recuadro "Información importante". */
export interface InfoB {
  tipo: 'info';
  label: string;
  items: string[];
}
export const InfoB = (label: string, items: string[]): InfoB => ({ tipo: 'info', label, items });

/** Línea institucional de cierre. */
export interface InstitucionalB {
  tipo: 'institucional';
  text: string;
}
export const InstitucionalB = (text: string): InstitucionalB => ({ tipo: 'institucional', text });

export interface StatItem {
  value: string;
  label: string;
  /** null = navy. */
  tono: Tono | null;
}
export const StatItem = (value: string, label: string, tono: Tono | null = null): StatItem => ({ value, label, tono });

/** Cifras de resumen en recuadros. */
export interface StatsB {
  tipo: 'stats';
  items: StatItem[];
}
export const StatsB = (items: StatItem[]): StatsB => ({ tipo: 'stats', items });

export interface ThemeRow {
  title: string;
  text: string;
  chip: string;
  chipTono: Tono;
  sub: string | null;
}
export const ThemeRow = (o: { title: string; text: string; chip: string; chipTono: Tono; sub?: string | null }): ThemeRow => ({
  title: o.title,
  text: o.text,
  chip: o.chip,
  chipTono: o.chipTono,
  sub: o.sub ?? null,
});

/** "Resultado por tema" de la puesta en marcha. */
export interface ThemesB {
  tipo: 'themes';
  rows: ThemeRow[];
}
export const ThemesB = (rows: ThemeRow[]): ThemesB => ({ tipo: 'themes', rows });

export const CellKind = { texto: 'texto', id: 'id', chip: 'chip', detalle: 'detalle' } as const;
export type CellKind = (typeof CellKind)[keyof typeof CellKind];

export interface Cell {
  text: string;
  kind: CellKind;
  tono: Tono;
}
export const Cell = (text: string, o: { kind?: CellKind; tono?: Tono } = {}): Cell => ({
  text,
  kind: o.kind ?? CellKind.texto,
  tono: o.tono ?? Tono.teal,
});

/** Tabla técnica (anexo de verificaciones, evidencias). */
export interface TableB {
  tipo: 'table';
  headers: string[];
  /** Fracción del ancho útil de cada columna. */
  widths: number[];
  rows: Cell[][];
}
export const TableB = (o: { headers: string[]; widths: number[]; rows: Cell[][] }): TableB => ({ tipo: 'table', ...o });

export interface TimelinePhoto {
  key: string;
  bytes: Uint8Array | null;
}
export const TimelinePhoto = (key: string, bytes: Uint8Array | null): TimelinePhoto => ({ key, bytes });

export interface TimelineEntry {
  fecha: string;
  /** "CABLEADO DC · PARCIALMENTE NUBLADO". */
  etiqueta: string;
  texto: string;
  pendientes: string | null;
  fotos: TimelinePhoto[];
  /** "Digitado el … · correo". */
  pie: string;
  /** Texto del enlace al final del pie ("Ver ubicación"). */
  enlace: string | null;
  url: string | null;
}
export const TimelineEntry = (o: {
  fecha: string;
  etiqueta: string;
  texto: string;
  pendientes?: string | null;
  fotos?: TimelinePhoto[];
  pie: string;
  enlace?: string | null;
  url?: string | null;
}): TimelineEntry => ({
  fecha: o.fecha,
  etiqueta: o.etiqueta,
  texto: o.texto,
  pendientes: o.pendientes ?? null,
  fotos: o.fotos ?? [],
  pie: o.pie,
  enlace: o.enlace ?? null,
  url: o.url ?? null,
});

/** Línea de tiempo de la bitácora. */
export interface TimelineB {
  tipo: 'timeline';
  entries: TimelineEntry[];
}
export const TimelineB = (entries: TimelineEntry[]): TimelineB => ({ tipo: 'timeline', entries });

export type Block =
  | PageBreakB
  | SectionB
  | LabelB
  | ParaB
  | KvB
  | CalloutB
  | ChartB
  | SerialsB
  | BulletsB
  | SignaturesB
  | InfoB
  | InstitucionalB
  | StatsB
  | ThemesB
  | TableB
  | TimelineB;

export interface PhotoItem {
  key: string;
  bytes: Uint8Array | null;
  title: string;
  comment: string | null;
  /** Ocupa todo el ancho de la página, sin recortar (proyección de equipos). */
  anchoCompleto: boolean;
}
export const PhotoItem = (o: { key: string; bytes?: Uint8Array | null; title: string; comment?: string | null; anchoCompleto?: boolean }): PhotoItem => ({
  key: o.key,
  bytes: o.bytes ?? null,
  title: o.title,
  comment: o.comment ?? null,
  anchoCompleto: o.anchoCompleto ?? false,
});

/** Anexo fotográfico (página propia). */
export interface Annex {
  chip: string;
  titulo: string;
  subtitulo: string;
  intro: string | null;
  fotos: PhotoItem[];
}
export const Annex = (o: { chip: string; titulo: string; subtitulo: string; intro?: string | null; fotos: PhotoItem[] }): Annex => ({
  chip: o.chip,
  titulo: o.titulo,
  subtitulo: o.subtitulo,
  intro: o.intro ?? null,
  fotos: o.fotos,
});
