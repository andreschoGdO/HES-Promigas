/**
 * Maquetador de los PDF de actas: dibuja un `ActaDoc` en un `ActaCanvas`.
 *
 * Reproduce la plantilla del equipo de diseño (HTML impreso con Chromium).
 * Todas las medidas están en puntos y salieron de medir los PDF de
 * referencia; Chromium ajusta cada cosa a su rejilla de 1 px (0,75 pt), y
 * aquí se hace igual con `_snap`. Gemelo en la app:
 * `sunny_visitas/lib/pdf/acta_layout.dart` — cualquier cambio va en los dos.
 */

import { ActaCanvas, TextAlign } from './acta-canvas';
import {
  type ActaDoc,
  type Annex,
  type PhotoItem,
  type Block,
  type BulletsB,
  type CalloutB,
  CellKind,
  type ChartB,
  type InfoB,
  type InstitucionalB,
  type KvB,
  type KvItem,
  KvKind,
  type LabelB,
  Marca,
  type ParaB,
  ParaStyle,
  type ResultRow,
  type SectionB,
  type SerialsB,
  type SignaturesB,
  type StatsB,
  type TableB,
  type ThemesB,
  type TimelineB,
  Tono,
} from './acta-doc';
import { ActaFont, actaSafeText, textWidth, wrapText } from './acta-text';

// ── Colores ──
const _teal = 0x0f94a0;
const _turquesa = 0x4db8b3;
const _navy = 0x152c2e;
const _texto = 0x383635;
const _gris = 0x86857e;
const _grisVacio = 0xb8b2a7;
const _linea = 0xe2e2de;
const _punteado = 0xcfcfca;
const _caja = 0xf2f2f0;
const _barra = 0xcfcac1;
const _naranja = 0xff6b0b;
const _naranjaTexto = 0xc4520a;
const _naranjaChip = 0xb04a08;
const _cajaNaranja = 0xfff1e6;
const _chipSi = 0xddf1f0;
const _chipSiTexto = 0x0b6f78;
const _chipNo = 0xffe3d1;
const _blanco = 0xffffff;

// ── Página ──
const _x0 = 51.02; // borde izquierdo del texto
const _xl = 51.0; // borde izquierdo de las formas
const _xr = 544.5; // borde derecho
const _w = _xr - _xl; // 493,5
const _top = 59.25; // inicio del contenido en páginas interiores
const _bottom = 794.25; // fin del contenido (1059 px)
const _radio = 7.09; // 2,5 mm

const _snap = (v: number): number => Math.round(v / 0.75) * 0.75;
const _snapDown = (v: number): number => Math.floor(v / 0.75 + 1e-6) * 0.75;

/**
 * Qué fue lo último que se dibujó: de eso depende la separación con lo que
 * sigue (en la plantilla son márgenes distintos por componente).
 */
type _Prev =
  | 'inicio'
  | 'regla'
  | 'label'
  | 'introGris'
  | 'contexto'
  | 'nota'
  | 'constancia'
  | 'kv'
  | 'caja'
  | 'resultado'
  | 'series'
  | 'bullets'
  | 'firmas'
  | 'stats'
  | 'temas'
  | 'tabla'
  | 'grafico'
  | 'timeline';

interface _Estilo {
  font: ActaFont;
  size: number;
  color: number;
  tracking: number;
  /** Distancia entre líneas base. */
  pitch: number;
}

const _E = (font: ActaFont, size: number, color: number, { tracking = 0, pitch = 0 }: { tracking?: number; pitch?: number } = {}): _Estilo => ({
  font,
  size,
  color,
  tracking,
  pitch,
});

const _eEtiqueta = _E(ActaFont.monoBold, 6.3, _teal, { tracking: 0.13, pitch: 9.45 });
const _eGrupo = _E(ActaFont.monoBold, 6.6, _teal, { tracking: 0.13 });
const _eKvLabel = _E(ActaFont.regular, 8.6, _gris, { pitch: 11.25 });
const _eKvValor = _E(ActaFont.semibold, 8.6, _navy, { pitch: 11.25 });
const _eCaja = _E(ActaFont.regular, 9, _navy, { pitch: 13.5 });
const _eResultado = _E(ActaFont.regular, 9, _navy, { pitch: 13.2 });
const _eChip = _E(ActaFont.monoBold, 6.4, _chipSiTexto, { tracking: 0.06 });

const _paras: Record<ParaStyle, _Estilo> = {
  introGris: _E(ActaFont.regular, 8.6, _gris, { pitch: 12.75 }),
  contexto: _E(ActaFont.regular, 8.2, _texto, { pitch: 12 }),
  nota: _E(ActaFont.regular, 7.8, _gris, { pitch: 11.25 }),
  constancia: _E(ActaFont.regular, 9.2, _texto, { pitch: 13.5 }),
};

/** Fondo y color del texto de un chip según su tono. */
const _chipColores = (tono: Tono): [number, number] =>
  tono === Tono.teal ? [_chipSi, _chipSiTexto] : tono === Tono.naranja ? [_chipNo, _naranjaChip] : [_caja, _gris];

interface _FilaResultado {
  r: ResultRow;
  label: string[];
  texto: string[];
  altoIzq: number;
  altoDer: number;
  alto: number;
}

interface _CeldaKv {
  label: string[];
  valor: string[];
  lineas: number;
}

/** Dibuja el documento completo y devuelve cuántas fotos no se pudieron pintar. */
export const layoutActa = (c: ActaCanvas, doc: ActaDoc): number => new _Layout(c, doc).run();

class _Layout {
  private readonly c: ActaCanvas;
  private readonly doc: ActaDoc;

  constructor(c: ActaCanvas, doc: ActaDoc) {
    this.c = c;
    this.doc = doc;
  }

  /**
   * Referencia vertical: su significado depende de `prev` (línea base,
   * borde inferior de una caja, etc.).
   */
  private y = 0;
  private prev: _Prev = 'inicio';
  private missing = 0;
  private _imgSeq = 0;

  /** Renglones del último párrafo dibujado. */
  private _paraLineas = 1;

  private get interna(): boolean {
    return this.doc.marca === Marca.interna;
  }

  // ───────────────────────── utilidades ─────────────────────────

  private _t(e: _Estilo, s: string, x: number, base: number, { align = TextAlign.left, color }: { align?: TextAlign; color?: number } = {}): number {
    return this.c.text(e.font, e.size, color ?? e.color, s, x, _snap(base), { tracking: e.tracking, align });
  }

  private _wrap(e: _Estilo, s: string, maxW: number): string[] {
    return wrapText(e.font, e.size, s, maxW, { tracking: e.tracking });
  }

  private _tw(e: _Estilo, s: string): number {
    return textWidth(e.font, e.size, actaSafeText(e.font, s), { tracking: e.tracking });
  }

  /** `s` tal cual si cabe en `maxW`; si no, cortado y terminado en «…». */
  private _recortar(e: _Estilo, s: string, maxW: number): string {
    if (this._tw(e, s) <= maxW) return s;
    const cps = Array.from(s);
    let n = cps.length;
    while (n > 0 && this._tw(e, `${cps.slice(0, n).join('').trimEnd()}…`) > maxW) n--;
    return `${cps.slice(0, n).join('').trimEnd()}…`;
  }

  /** Dibuja renglones desde la línea base `base`; devuelve la última base. */
  private _lines(e: _Estilo, lines: string[], x: number, base: number, { align = TextAlign.left, color }: { align?: TextAlign; color?: number } = {}): number {
    let b = base;
    for (let i = 0; i < lines.length; i++) {
      b = base + i * e.pitch;
      this._t(e, lines[i], x, b, { align, color });
    }
    return _snap(b);
  }

  /** Saltos de página pedidos mientras se mide (ver `_cabe`). */
  private _saltos = 0;

  private _newPage(): void {
    if (this.c.mute) {
      this._saltos++;
    } else {
      this.c.addPage();
    }
    this.y = _top;
    this.prev = 'inicio';
  }

  /** ¿Cabe `unidad` completa desde la posición actual sin pasar de página? */
  private _cabe(unidad: Block[], despues: Block | null): boolean {
    const y0 = this.y;
    const p0 = this.prev;
    const m0 = this.missing;
    const s0 = this._imgSeq;
    this.c.mute = true;
    this._saltos = 0;
    for (let i = 0; i < unidad.length; i++) {
      this._bloque(unidad[i], i + 1 < unidad.length ? unidad[i + 1] : despues);
    }
    const ok = this._saltos === 0;
    this.c.mute = false;
    this.y = y0;
    this.prev = p0;
    this.missing = m0;
    this._imgSeq = s0;
    return ok;
  }

  /**
   * ¿`b` debe quedar en la misma página que el bloque que le sigue?
   * (En la plantilla: títulos y subtítulos con su contenido, los recuadros
   * de hallazgos juntos, la nota con su tabla, las viñetas con las firmas.)
   */
  private static _pegado(b: Block, sig: Block): boolean {
    switch (b.tipo) {
      case 'section':
      case 'label':
        return sig.tipo !== 'timeline';
      case 'para':
        return b.style !== ParaStyle.nota;
      case 'callout':
        return b.conSiguiente && sig.tipo === 'callout';
      case 'kv':
        return sig.tipo === 'para' && sig.style === ParaStyle.nota;
      case 'bullets':
        return sig.tipo === 'signatures';
      default:
        return false;
    }
  }

  /** ¿Lo que termina en `hasta` cabe en la página? */
  private _fits(hasta: number): boolean {
    return hasta <= _bottom + 0.8;
  }

  // ───────────────────────── recorrido ─────────────────────────

  run(): number {
    const doc = this.doc;
    if (this.interna) {
      this._portadaInterna();
    } else {
      this._portadaCliente();
    }
    this._meta();
    if (doc.indice.length > 0) this._indice();
    if (doc.resultado.length > 0) this._resultado();
    const bs = doc.bloques;
    let i = 0;
    while (i < bs.length) {
      let fin = i;
      while (fin + 1 < bs.length && _Layout._pegado(bs[fin], bs[fin + 1])) {
        fin++;
      }
      const unidad = bs.slice(i, fin + 1);
      const despues = fin + 1 < bs.length ? bs[fin + 1] : null;
      if (this.prev !== 'inicio' && unidad.length > 1 && !this._cabe(unidad, despues)) {
        // No cabe aquí: si cabe entera en una página nueva, se pasa completa.
        const y0 = this.y;
        const p0 = this.prev;
        this.y = _top;
        this.prev = 'inicio';
        const cabeArriba = this._cabe(unidad, despues);
        this.y = y0;
        this.prev = p0;
        if (cabeArriba) this._newPage();
      }
      for (let k = 0; k < unidad.length; k++) {
        this._bloque(unidad[k], k + 1 < unidad.length ? unidad[k + 1] : despues);
      }
      i = fin + 1;
    }
    const anexoDesde = doc.anexo === null ? 0 : this._anexo(doc.anexo);
    this._encabezadosYPies(anexoDesde);
    return this.missing;
  }

  // ───────────────────────── portadas ─────────────────────────

  private _portadaCliente(): void {
    const { c, doc } = this;
    c.asset('barra_cliente', 0, 0, 595.5, 7.5);
    this._chipBorde(doc.chip, 36);
    c.asset('logo_promigas', 475.5, 27, 69, 34.5);
    c.text(ActaFont.semibold, 26, _teal, doc.titulo, _x0, 95.25, { tracking: -0.02 });
    const e = _E(ActaFont.regular, 9.4, _texto, { pitch: 13.82 });
    const last = this._lines(e, this._wrap(e, doc.bajada, 465), _x0, 117.75);
    this.y = last + 28.5; // base de las etiquetas de las 3 columnas
  }

  private _chipBorde(s: string, top: number): void {
    const e = _E(ActaFont.monoBold, 6.6, _teal, { tracking: 0.13 });
    const w = _snap(this._tw(e, s) + 16.2);
    this.c.strokeRoundRect(_xl, top, w, 16.5, 8.25, _turquesa, 0.75);
    this._t(e, s, 59.13, top + 10.5);
  }

  private _chipRelleno(s: string, top: number, alto: number, base: number): void {
    const e = _E(ActaFont.monoBold, 6.6, _navy, { tracking: 0.13 });
    const w = _snap(this._tw(e, s) + 14.7);
    this.c.roundRect(_xl, top, w, alto, alto / 2, _turquesa);
    this._t(e, s, 58.38, base);
  }

  private _portadaInterna(): void {
    const { c, doc } = this;
    const e = _E(ActaFont.light, 8.8, _blanco, { pitch: 13.5 });
    const lines = this._wrap(e, doc.bajada, 465);
    const n = Math.min(Math.max(lines.length, 1), 3);
    const alto = 115.5 + 13.5 * (n - 1);
    c.asset(`cabecera_interna_${n}`, 0, 0, 595.5, alto);
    c.asset('brillo_interna', 383, 0, 212, 100);
    this._chipRelleno(doc.chip, 22.5, 15, 32.25);
    c.asset('logo_sunny_blanco', 468, 22.5, 76.5, 27);
    c.text(ActaFont.semibold, 17, _blanco, doc.titulo, _x0, 77.25, { tracking: -0.02 });
    this._lines(e, lines, _x0, 93);
    this.y = alto + 27;
  }

  // ───────────────────────── 3 columnas ─────────────────────────

  private _meta(): void {
    const { c, doc, interna } = this;
    const xs = [_x0, 224.75, 389.24];
    const maxW = 152.0;
    const eLabel = _E(ActaFont.monoBold, 6.3, _teal, { tracking: 0.07 });
    const eValor = _E(ActaFont.semibold, 8.8, _navy, { tracking: -0.01, pitch: 12 });
    const eSub = _E(ActaFont.regular, 8.4, _texto, { pitch: 11.25 });
    const base = this.y;
    let fin = base + 13.5;
    for (let i = 0; i < doc.meta.length && i < 3; i++) {
      const m = doc.meta[i];
      this._t(eLabel, m.label.toUpperCase(), xs[i], base);
      let b = this._lines(eValor, this._wrap(eValor, m.value, maxW), xs[i], base + 13.5 + (interna ? 0.75 : 0));
      if ((m.sub ?? '').length > 0) {
        b = this._lines(eSub, this._wrap(eSub, m.sub!, maxW), xs[i], b + (interna ? 11.25 : 12));
      }
      if (b > fin) fin = b;
    }
    const hayAlgunSub = doc.meta.some((m) => (m.sub ?? '').length > 0);
    const alto = hayAlgunSub ? fin - base + 9.75 : 35.25;
    const h = alto < 35.25 ? 35.25 : alto;
    c.rect(215.25, _snap(base - 6.75), 0.75, _snap(h), _linea);
    c.rect(380.25, _snap(base - 6.75), 0.75, _snap(h), _linea);
    this.y = _snap(base - 6.75 + h); // borde inferior del bloque
    this.prev = 'inicio';
  }

  // ───────────────────────── índice ─────────────────────────

  private _indice(): void {
    const { c, doc } = this;
    const eTitulo = _E(ActaFont.monoBold, 6.3, _teal, { tracking: 0.13 });
    const eNum = _E(ActaFont.monoBold, 7, _teal);
    const eTexto = _E(ActaFont.regular, 8.3, _navy, { pitch: 12.45 });
    const top = this.y + 14.25;
    const izq = Math.trunc((doc.indice.length + 1) / 2);
    let maxBase = 0.0;
    for (let col = 0; col < 2; col++) {
      const xn = col === 0 ? 65.94 : 325.25;
      const xt = col === 0 ? 84.93 : 344.24;
      let b = top + 32.25;
      for (let i = col === 0 ? 0 : izq; i < (col === 0 ? izq : doc.indice.length); i++) {
        this._t(eNum, String(i + 1).padStart(2, '0'), xn, b);
        const ls = this._wrap(eTexto, doc.indice[i], 216);
        this._lines(eTexto, ls, xt, b);
        const last = b + (ls.length - 1) * 12.45;
        if (last > maxBase) maxBase = last;
        b = last + 15.1;
      }
    }
    this._t(eTitulo, 'QUÉ ENCONTRARÁS EN ESTE DOCUMENTO', 65.94, top + 17.25);
    const bottom = _snap(maxBase + 14.6);
    c.strokeRoundRect(_xl, top, _w, bottom - top, _radio, _linea, 0.75);
    this.y = bottom;
  }

  // ───────────────────────── resultado ─────────────────────────

  private _resultado(): void {
    const { c, doc } = this;
    const top = this.y + (doc.indice.length > 0 ? 12.75 : 14.25);
    // Primero se mide para saber el alto de la caja.
    const filas: _FilaResultado[] = [];
    for (const r of doc.resultado) {
      const label = this._wrap(_eEtiqueta, r.label.toUpperCase(), 112.5);
      const texto = this._wrap(_eResultado, r.text, 320);
      const altoIzq = label.length * 9.45 + (r.pill !== null ? 5.85 + 19.5 : 0);
      const altoDer = texto.length * 13.1;
      filas.push({ r, label, texto, altoIzq, altoDer, alto: altoIzq > altoDer ? altoIzq : altoDer });
    }
    let alto = 12.75 * 2;
    for (let i = 0; i < filas.length; i++) {
      alto += _snap(filas[i].alto);
      if (i > 0) alto += 20.25;
    }
    c.roundRect(_xl, top, _w, _snap(alto), _radio, _caja);
    let cy = top + 12.75;
    for (let i = 0; i < filas.length; i++) {
      const f = filas[i];
      if (i > 0) {
        c.rect(68.25, _snap(cy + 9.75), 459, 0.75, _linea);
        cy += 20.25;
      }
      const h = _snap(f.alto);
      const colorEtiqueta = f.r.tono === Tono.naranja ? _naranjaTexto : _teal;
      // Columna izquierda, centrada en la fila.
      let ly = cy + (f.alto - f.altoIzq) / 2;
      this._lines(_eEtiqueta, f.label, 68.03, ly + 6.75, { color: colorEtiqueta });
      ly += f.label.length * 9.45;
      if (f.r.pill !== null) {
        const ePill = _E(ActaFont.semibold, 10, _blanco, { tracking: 0.04 });
        const pt = _snap(ly + 5.85 - 0.3);
        const pw = _snap(this._tw(ePill, f.r.pill) + 22.2);
        const fondo = f.r.pillTono === Tono.teal ? _teal : f.r.pillTono === Tono.naranja ? _naranja : _gris;
        c.roundRect(68.25, pt, pw, 19.5, 9.75, fondo);
        this._t(ePill, f.r.pill, 79.36, pt + 12.75);
      }
      c.rect(192.75, _snap(cy), 2.25, h, f.r.tono === Tono.naranja ? _naranja : _teal);
      const ty = cy + (f.alto - f.altoDer) / 2;
      this._lines(_eResultado, f.texto, 209.17, ty + 9.1);
      cy += h;
    }
    this.y = _snap(top + _snap(alto));
    this.prev = 'resultado';
  }

  // ───────────────────────── bloques ─────────────────────────

  private _bloque(b: Block, siguiente: Block | null): void {
    switch (b.tipo) {
      case 'pageBreak':
        if (this.prev !== 'inicio') this._newPage();
        break;
      case 'section':
        this._seccion(b, siguiente);
        break;
      case 'label':
        this._label(b, siguiente);
        break;
      case 'para':
        this._para(b);
        break;
      case 'kv':
        this._kv(b);
        break;
      case 'callout':
        this._callout(b);
        break;
      case 'chart':
        this._grafico(b);
        break;
      case 'serials':
        this._series(b);
        break;
      case 'bullets':
        this._bullets(b);
        break;
      case 'signatures':
        this._firmas(b);
        break;
      case 'info':
        this._info(b);
        break;
      case 'institucional':
        this._institucional(b);
        break;
      case 'stats':
        this._stats(b);
        break;
      case 'themes':
        this._temas(b);
        break;
      case 'table':
        this._tabla(b);
        break;
      case 'timeline':
        this._timeline(b);
        break;
    }
  }

  /**
   * Alto mínimo que debe caber junto con un título o subtítulo para no
   * dejarlo huérfano al final de la página.
   */
  private _minimo(b: Block | null): number {
    if (b === null) return 0;
    switch (b.tipo) {
      case 'kv':
        return 27;
      case 'para':
        return 40;
      case 'callout':
        return 60;
      case 'chart':
        return 150;
      case 'serials':
        return 40;
      case 'signatures':
        return 120;
      case 'stats':
        return 60;
      case 'themes':
        return 60;
      case 'table':
        return 50;
      case 'timeline':
        return 150;
      default:
        return 30;
    }
  }

  private _seccion(b: SectionB, sig: Block | null): void {
    const gaps: Partial<Record<_Prev, number>> = {
      inicio: 12.0,
      kv: 26.25,
      nota: 28.5,
      caja: 26.25,
      resultado: 26.25,
      temas: 24.75,
      series: 30.0,
    };
    const gap = gaps[this.prev] ?? 27.0;
    let base = this.y + gap;
    if (this.prev !== 'inicio' && !this._fits(base + 10.5 + 20 + this._minimo(sig))) {
      this._newPage();
      base = this.y + 12;
    }
    const eNum = _E(ActaFont.monoBold, 8, _teal);
    const eTit = _E(ActaFont.semibold, 11.5, _navy, { tracking: -0.01 });
    const wn = this._t(eNum, b.num, _x0, base);
    this._t(eTit, b.title, _x0 + wn + 8.5, base);
    this.c.rect(_xl, _snap(base + 9.75), _w, 0.75, _linea);
    this.y = _snap(base + 10.5);
    this.prev = 'regla';
  }

  private _label(b: LabelB, sig: Block | null): void {
    const gaps: Partial<Record<_Prev, number>> = {
      inicio: 6.75,
      regla: 15.0,
      kv: 21.75,
      introGris: this._paraLineas === 1 ? 18.75 : 19.5,
      nota: 24.75,
      series: 22.5,
      stats: 21.75,
      caja: 23.25,
      tabla: 24.0,
    };
    const gap = gaps[this.prev] ?? 22.5;
    let base = this.y + gap;
    if (this.prev !== 'inicio' && !this._fits(base + 12 + this._minimo(sig))) {
      this._newPage();
      base = this.y + 6.75;
    }
    this._t(_eGrupo, b.text.toUpperCase(), _x0, base);
    this.y = _snap(base);
    this.prev = 'label';
  }

  private _para(b: ParaB): void {
    const e = _paras[b.style];
    const lines = this._wrap(e, b.text, _w);
    const prev = this.prev;
    let gap: number;
    switch (b.style) {
      case 'introGris':
        gap = prev === 'regla' ? 15.0 : prev === 'inicio' ? 9.75 : 18.0;
        break;
      case 'contexto':
        gap = prev === 'label' ? 15.75 : prev === 'inicio' ? 9.0 : 16.5;
        break;
      case 'nota':
        gap = prev === 'kv' ? 12.0 : prev === 'series' ? 12.75 : prev === 'inicio' ? 8.25 : 13.5;
        break;
      case 'constancia':
        gap = prev === 'regla' ? 18.75 : prev === 'inicio' ? 10.5 : 18.75;
        break;
    }
    let base = this.y + gap;
    const altoUltima = (lines.length - 1) * e.pitch + 4;
    if (this.prev !== 'inicio' && !this._fits(base + altoUltima)) {
      this._newPage();
      const arriba: Record<ParaStyle, number> = { introGris: 9.75, contexto: 9.0, nota: 8.25, constancia: 10.5 };
      base = this.y + arriba[b.style];
    }
    this.y = this._lines(e, lines, _x0, base);
    this._paraLineas = lines.length;
    this.prev = b.style;
  }

  // ── Filas dato-valor ──

  private _kv(b: KvB): void {
    const cols = b.cols;
    const gapCol = 17.0;
    const colNormal = (_w - gapCol * (cols - 1)) / cols;
    const gaps: Partial<Record<_Prev, number>> = {
      regla: 19.5,
      label: 20.25,
      contexto: 21.75,
      introGris: 21.75,
      caja: 27.75,
      inicio: 12.75,
      kv: 19.0,
    };
    const gap = gaps[this.prev] ?? 21.0;
    let base = this.y + gap;
    // Filas: de a `cols` datos; un dato "full" va solo, a todo el ancho.
    const filas: KvItem[][] = [];
    for (const it of b.items) {
      if (it.full) {
        filas.push([it]);
      } else if (filas.length === 0 || filas[filas.length - 1].length >= cols || filas[filas.length - 1][0].full) {
        filas.push([it]);
      } else {
        filas[filas.length - 1].push(it);
      }
    }
    for (let i = 0; i < filas.length; i++) {
      const fila = filas[i];
      const completa = fila[0].full;
      const colW = completa ? _w : colNormal;
      if (completa && i > 0) base += 15.75; // la fila ancha es una rejilla aparte
      const celdas = fila.map((it) => this._celdaKv(it, colW));
      const lineas = celdas.map((x) => x.lineas).reduce((a, x) => (a > x ? a : x));
      const conChip = fila.some((it) => it.kind === KvKind.si || it.kind === KvKind.no);
      const extra = 0.0;
      // Con chip la fila es 1 px más alta y el punteado baja con ella.
      const bajoChip = conChip && lineas === 1 ? 0.75 : 0.0;
      const altoTexto = 19.0 + (lineas - 1) * 11.25;
      const altoFila = conChip && altoTexto < 20.25 ? 20.25 : altoTexto;
      if (!this._fits(base + extra + (lineas - 1) * 11.25 + 7.5)) {
        this._newPage();
        base = this.y + 12.75;
      }
      const b0 = base + extra;
      for (let k = 0; k < fila.length; k++) {
        const x = _xl + k * (colW + gapCol);
        this._dibujaCeldaKv(fila[k], celdas[k], x, colW, b0);
        this.c.dotted(_snap(x), _snap(x + colW + (cols === 3 ? 0.4 : 0.3)), _snap(b0 + (lineas - 1) * 11.25 + 6.75 + bajoChip), _punteado);
      }
      this.y = _snap(b0 + (lineas - 1) * 11.25 + 7.5 + bajoChip);
      base += altoFila;
    }
    this.prev = 'kv';
  }

  private _celdaKv(it: KvItem, colW: number): _CeldaKv {
    if (it.kind === KvKind.si || it.kind === KvKind.no) {
      const wChip = _snap(this._tw(_eChip, it.value) + 10.8);
      const label = this._wrap(_eKvLabel, it.label, colW - wChip - 12);
      return { label, valor: [it.value], lineas: label.length };
    }
    const eV = it.kind === KvKind.vacio ? _eKvLabel : _eKvValor;
    const wl = this._tw(_eKvLabel, it.label);
    const wv = this._tw(eV, it.value);
    const sep = 12.0;
    if (wl + wv + sep <= colW + 0.01) return { label: [it.label], valor: [it.value], lineas: 1 };
    // No caben en un renglón: los dos ceden en proporción a su ancho.
    const sobra = wl + wv + sep - colW;
    const maxL = wl - (sobra * wl) / (wl + wv);
    const maxV = wv - (sobra * wv) / (wl + wv);
    const label = this._wrap(_eKvLabel, it.label, maxL);
    const valor = this._wrap(eV, it.value, maxV);
    return { label, valor, lineas: label.length > valor.length ? label.length : valor.length };
  }

  private _dibujaCeldaKv(it: KvItem, cel: _CeldaKv, x: number, colW: number, base: number): void {
    this._lines(_eKvLabel, cel.label, x + 0.02, base);
    const xr = x + colW;
    switch (it.kind) {
      case 'si':
      case 'no': {
        const si = it.kind === KvKind.si;
        const w = _snap(this._tw(_eChip, it.value) + 10.8);
        this.c.roundRect(_snap(xr + 0.3 - w), _snap(base - 8.25), w, 12.75, 6.375, si ? _chipSi : _chipNo);
        this._t(_eChip, it.value, _snap(xr + 0.3 - w) + 5.38, base, { color: si ? _chipSiTexto : _naranjaChip });
        break;
      }
      case 'vacio':
        this._lines(_eKvLabel, cel.valor, xr, base, { align: TextAlign.right, color: _grisVacio });
        break;
      case 'enlace': {
        const w = this._tw(_eKvValor, it.value);
        this._lines(_eKvValor, cel.valor, xr, base, { align: TextAlign.right, color: _teal });
        if (it.url !== null) this.c.link(_snap(xr - w), _snap(base - 8.25), _snap(w + 0.5), 10.5, it.url);
        break;
      }
      case 'normal':
        this._lines(_eKvValor, cel.valor, xr, base, { align: TextAlign.right });
        break;
    }
  }

  // ── Recuadro de texto ──

  private _callout(b: CalloutB): void {
    const lines = this._wrap(_eCaja, b.text, _w - 2 * 14.17);
    const alto = _snap(35.2 + lines.length * 13.8);
    const gaps: Partial<Record<_Prev, number>> = { regla: 8.25, caja: 6.75, kv: 15.75, inicio: 0.0, nota: 18.0 };
    const gap = gaps[this.prev] ?? 15.0;
    let top = this.y + gap;
    if (this.prev !== 'inicio' && !this._fits(top + alto)) {
      this._newPage();
      top = this.y;
    }
    top = _snap(top);
    const naranja = b.tono === Tono.naranja;
    this.c.roundRect(_xl, top, _w, alto, _radio, naranja ? _cajaNaranja : _caja);
    this._t(_eEtiqueta, b.label.toUpperCase(), 65.19, top + 18, { color: naranja ? _naranjaTexto : _teal });
    this._lines(_eCaja, lines, 65.19, top + 33.9);
    this.y = top + alto;
    this.prev = 'caja';
  }

  // ── Gráfico de consumo ──

  private _grafico(b: ChartB): void {
    const c = this.c;
    const alto = 125.25;
    let top = this.y + (this.prev === 'contexto' ? 10.5 : 12);
    if (!this._fits(top + alto)) {
      this._newPage();
      top = this.y;
    }
    top = _snap(top);
    c.roundRect(_xl, top, _w, alto, _radio, _caja);
    const suelo = top + 98.25;
    const maxV = b.values.reduce((a, v) => (v > a ? v : a), 0);
    const eVal = _E(ActaFont.mono, 7, _gris);
    const eValUlt = _E(ActaFont.monoBold, 7, _teal);
    const eMes = _E(ActaFont.mono, 6.8, _gris);
    const n = b.values.length;
    for (let i = 0; i < n; i++) {
      const x = _snap(68.25 + i * 57.75);
      const w = i >= 4 ? 45.0 : 45.75;
      const v = b.values[i];
      if (maxV > 0 && v > 0) {
        const t = _snapDown(suelo - 70.5 * (0.075 + (0.925 * v) / maxV));
        const h = suelo - t;
        const ultimo = i === n - 1;
        // Esquinas redondeadas solo arriba: un rectángulo redondeado más uno recto abajo.
        c.roundTopRect(x, t, w, h, 5.67, ultimo ? _teal : _barra);
        this._t(ultimo ? eValUlt : eVal, _Layout._num0(v), x + w / 2, t - 5.6, { align: TextAlign.center });
      }
      if (i < b.labels.length) this._t(eMes, b.labels[i], x + w / 2, suelo + 12, { align: TextAlign.center });
    }
    c.rect(68.25, suelo, 334.5, 0.75, _punteado);
    const xp = 419.77;
    this._t(_E(ActaFont.monoBold, 6.3, _gris, { tracking: 0.13 }), 'CONSUMO PROMEDIO', xp, top + 30);
    c.text(ActaFont.semibold, 17, _navy, b.promedio, xp, _snap(top + 51));
    this._t(_E(ActaFont.regular, 8, _gris), 'kWh/mes', xp, top + 63.75);
    const eNota = _E(ActaFont.regular, 7.2, _gris, { pitch: 10.5 });
    this._lines(eNota, this._wrap(eNota, b.nota, 100), xp, top + 81);
    this.y = top + alto;
    this.prev = 'grafico';
  }

  private static _num0(v: number): string {
    return v === Math.round(v) ? String(Math.trunc(v)) : v.toFixed(1).replace('.', ',');
  }

  // ── Números de serie ──

  private _series(b: SerialsB): void {
    const eLabel = _E(ActaFont.regular, 7.8, _gris);
    const eNum = _E(ActaFont.mono, 7.4, _gris);
    const eVal = _E(ActaFont.mono, 7.4, _navy);
    const xs = [51.0, 176.25, 302.25, 427.5];
    let base = this.y + 15.0;
    if (!this._fits(base + 9 + 18)) {
      this._newPage();
      base = this.y + 9;
    }
    this._t(eLabel, b.label, _x0, base);
    let top = _snap(base + 9);
    for (let i = 0; i < b.items.length; i += 4) {
      if (!this._fits(top + 18)) {
        this._newPage();
        top = this.y;
      }
      for (let k = 0; k < 4 && i + k < b.items.length; k++) {
        const x = xs[k];
        this.c.roundRect(x, top, 117, 18, _radio, _caja);
        const num = `${i + k + 1}.`;
        const wn = this._t(eNum, num, x + 6.82, top + 10.9);
        const xv = wn + 5.66 > 16.99 ? x + 6.82 + wn + 5.66 : x + 6.82 + 16.99;
        this._t(eVal, b.items[i + k], xv, top + 10.9);
      }
      this.y = top + 18;
      top = _snap(top + 20.7);
    }
    this.prev = 'series';
  }

  // ── Viñetas de constancia ──

  private _bullets(b: BulletsB): void {
    const e = _E(ActaFont.regular, 8.8, _texto, { pitch: 12.75 });
    let base = this.y + (this.prev === 'constancia' ? 21.75 : 18);
    for (const it of b.items) {
      const lines = this._wrap(e, it, _xr - 65.19);
      if (!this._fits(base + (lines.length - 1) * 12.75 + 4)) {
        this._newPage();
        base = this.y + 12;
      }
      this.c.ellipse(54, _snap(base - 4.5) + 2.625, 3, 2.625, _turquesa);
      this.y = this._lines(e, lines, 65.19, base);
      base = this.y + 17.25;
    }
    this.prev = 'bullets';
  }

  // ── Firmas ──

  private _firmas(b: SignaturesB): void {
    const c = this.c;
    const n = Math.min(Math.max(b.items.length, 1), 3);
    const gapCol = 22.5;
    const colW = n === 3 ? 149.5 : 235.5;
    const eRol = _E(ActaFont.monoBold, 6.3, _teal, { tracking: 0.13 });
    const eNombre = _E(ActaFont.semibold, 9.6, _navy, { pitch: 14.25 });
    const eNota = _E(ActaFont.mono, 6.4, _gris, { pitch: 9.2 });
    // Medir el alto del bloque para no partirlo.
    let maxAlto = 0.0;
    const nombres: string[][] = [];
    const notas: string[][] = [];
    for (const s of b.items.slice(0, 3)) {
      const nm = this._wrap(eNombre, s.name, colW);
      const nt = (s.note ?? '').length === 0 ? [] : this._wrap(eNota, s.note!, colW);
      nombres.push(nm);
      notas.push(nt);
      const alto = 43.5 + 12.75 + 13.5 + (nm.length - 1) * 14.25 + (nt.length === 0 ? 0 : 13.5 + (nt.length - 1) * 9.2);
      if (alto > maxAlto) maxAlto = alto;
    }
    const gap = this.prev === 'bullets' ? 24.75 : this.prev === 'regla' ? 18.75 : this.prev === 'inicio' ? 6.0 : 24.0;
    let top = this.y + gap;
    if (this.prev !== 'inicio' && !this._fits(top + maxAlto + 4)) {
      this._newPage();
      top = this.y + 6;
    }
    top = _snap(top);
    let fin = top;
    for (let i = 0; i < n; i++) {
      const s = b.items[i];
      const x = _snap(_xl + i * (colW + gapCol));
      const xt = x + 0.02 + (n === 3 && i === 1 ? 0.3 : 0) - (n === 3 && i === 2 ? 0.16 : 0);
      if (s.image !== null) {
        if (!c.image(`firma${this._imgSeq++}`, s.image, x, top, 135.75, 45.75)) this.missing++;
      }
      c.rect(x, top + 43.5, _snap(colW), 0.75, _navy);
      this._t(eRol, s.role.toUpperCase(), xt, top + 56.25);
      let bb = this._lines(eNombre, nombres[i], xt, top + 69.75);
      if (notas[i].length > 0) bb = this._lines(eNota, notas[i], xt, bb + 13.5);
      if (bb > fin) fin = bb;
    }
    this.y = fin;
    this.prev = 'firmas';
  }

  // ── Información importante ──

  private _info(b: InfoB): void {
    const c = this.c;
    const e = _E(ActaFont.regular, 8.6, _navy, { pitch: 12.64 });
    const entre = 12.64 + 2.835; // un renglón más 1 mm
    const items = b.items.map((it) => this._wrap(e, it, _xr - 14.17 - 80.78));
    let alto = 32.25 + 14.25;
    for (let i = 0; i < items.length; i++) {
      alto += (items[i].length - 1) * 12.64;
      if (i > 0) alto += entre;
    }
    let top = this.y + (this.prev === 'firmas' ? 17.25 : 18);
    if (!this._fits(top + alto)) {
      this._newPage();
      top = this.y;
    }
    top = _snap(top);
    c.roundRect(_xl, top, _w, _snap(alto), _radio, _caja);
    this._t(_eEtiqueta, b.label.toUpperCase(), 66.61, top + 17.25);
    let base = top + 32.25;
    for (const lines of items) {
      c.ellipse(69.375, _snap(base - 4.5) + 2.625, 2.625, 2.625, _teal);
      this._lines(e, lines, 80.78, base);
      base += (lines.length - 1) * 12.64 + entre;
    }
    this.y = top + _snap(alto);
    this.prev = 'caja';
  }

  private _institucional(b: InstitucionalB): void {
    const e = _E(ActaFont.mono, 6.4, _gris, { pitch: 9.75 });
    const lines = this._wrap(e, b.text, _w);
    const gap = this.prev === 'caja' ? 10.5 : this.prev === 'firmas' ? 17.25 : this.prev === 'timeline' ? 14.25 : 16.5;
    let ry = this.y + gap;
    if (!this._fits(ry + 14.25 + (lines.length - 1) * 9.75 + 3)) {
      this._newPage();
      ry = this.y + 6;
    }
    ry = _snap(ry);
    this.c.rect(_xl, ry, _w, 0.75, _linea);
    this.y = this._lines(e, lines, _x0, ry + 14.25);
    this.prev = 'nota';
  }

  // ── Cifras de resumen ──

  private _stats(b: StatsB): void {
    const c = this.c;
    const alto = 45.75;
    let top = this.y + (this.prev === 'label' ? 9 : 12);
    if (!this._fits(top + alto)) {
      this._newPage();
      top = this.y;
    }
    top = _snap(top);
    const n = b.items.length;
    const gapCol = 8.7;
    const w = (_w - gapCol * (n - 1)) / n;
    for (let i = 0; i < n; i++) {
      const x = _snap(_xl + i * (w + gapCol));
      const x1 = i === n - 1 ? _xr : _snap(_xl + i * (w + gapCol) + w);
      c.roundRect(x, top, x1 - x, alto, _radio, _caja);
      const it = b.items[i];
      const color = it.tono === Tono.teal ? _teal : it.tono === Tono.naranja ? _naranjaTexto : _navy;
      const xt = _xl + i * (w + gapCol + 0.03) + 9.94;
      c.text(ActaFont.semibold, 15, color, it.value, xt, _snap(top + 21.75));
      this._t(_E(ActaFont.regular, 7.4, _gris), it.label, xt, top + 33.75);
    }
    this.y = top + alto;
    this.prev = 'stats';
  }

  // ── Resultado por tema ──

  private _temas(b: ThemesB): void {
    const c = this.c;
    const eTit = _E(ActaFont.semibold, 8.8, _navy, { tracking: -0.01, pitch: 12 });
    const eTxt = _E(ActaFont.regular, 8.4, _texto, { pitch: 11.75 });
    const eSub = _E(ActaFont.regular, 7, _gris);
    let ry = _snap(this.y + (this.prev === 'label' ? 9 : 12));
    c.rect(_xl, ry, _w, 0.75, _linea);
    for (const r of b.rows) {
      const tit = this._wrap(eTit, r.title, 142.5);
      const txt = this._wrap(eTxt, r.text, 233.5);
      // Alto de la fila (desde la raya de arriba hasta la última línea base).
      let hasta = 15.75 + (txt.length - 1) * 11.75;
      const hastaTit = 15.75 + (tit.length - 1) * 12;
      if (hastaTit > hasta) hasta = hastaTit;
      if (r.sub !== null && 30.0 > hasta) hasta = 30.0;
      if (!this._fits(ry + hasta + 10.5 + 0.75)) {
        this._newPage();
        ry = this.y;
        c.rect(_xl, ry, _w, 0.75, _linea);
      }
      this._lines(eTit, tit, _x0, ry + 15.75);
      this._lines(eTxt, txt, 212.59, ry + 15.75);
      const [fondo, color] = _chipColores(r.chipTono);
      const wc = _snap(this._tw(_eChip, r.chip) + 11.4);
      c.roundRect(_xr - wc, _snap(ry + 8.25), wc, 13.5, 6.75, fondo);
      this._t(_eChip, r.chip, _xr - wc + 5.79, ry + 17.25, { color });
      if (r.sub !== null) this._t(eSub, r.sub, _xr, ry + 30.75, { align: TextAlign.right });
      ry = _snap(ry + hasta + 10.5);
      c.rect(_xl, ry, _w, 0.75, _linea);
      this.y = ry + 0.75;
    }
    this.prev = 'temas';
  }

  // ── Tablas técnicas ──

  private _tabla(b: TableB): void {
    const c = this.c;
    const eHead = _E(ActaFont.monoBold, 6, _teal, { tracking: 0.1 });
    const eTxt = _E(ActaFont.regular, 7.6, _texto, { pitch: 10.3 });
    const eDet = _E(ActaFont.regular, 7.6, _navy, { pitch: 10.3 });
    const eId = _E(ActaFont.mono, 7.6, _gris);
    const pad = 5.67;
    const xs: number[] = [_xl];
    for (const f of b.widths) {
      xs.push(xs[xs.length - 1] + _w * f);
    }
    const conChip = b.rows.some((r) => r.some((x) => x.kind === CellKind.chip));

    const cabecera = (base: number): number => {
      for (let i = 0; i < b.headers.length; i++) {
        this._t(eHead, b.headers[i].toUpperCase(), _snap(xs[i]) + pad + 0.01, base);
      }
      const ry = _snap(base + 7.5);
      c.rect(_xl, ry, _w, 0.75, _teal);
      return ry;
    };

    let base = this.y + (this.prev === 'label' ? 18 : 18.75);
    if (!this._fits(base + 7.5 + 23)) {
      this._newPage();
      base = this.y + 12;
    }
    let ry = cabecera(base);
    let exacto = ry;
    let nuevaPagina = false;
    for (const row of b.rows) {
      const celdas: string[][] = [];
      let lineas = 1;
      for (let i = 0; i < row.length; i++) {
        const cell = row[i];
        const maxW = xs[i + 1] - xs[i] - 2 * pad;
        const ls = cell.kind === CellKind.chip ? [cell.text] : this._wrap(cell.kind === CellKind.id ? eId : eTxt, cell.text, maxW);
        celdas.push(ls);
        if (ls.length > lineas) lineas = ls.length;
      }
      const alto = conChip ? (lineas === 1 ? 22.5 : 9.7 + lineas * 10.3) : 9.8 + lineas * 10.3;
      if (!this._fits(ry + 0.75 + alto)) {
        this._newPage();
        ry = cabecera(this.y + 12);
        nuevaPagina = true;
      }
      const b0 = ry + 12.75;
      for (let i = 0; i < row.length; i++) {
        const cell = row[i];
        const x = _snap(xs[i]) + pad + 0.01;
        switch (cell.kind) {
          case 'chip': {
            const [fondo, color] = _chipColores(cell.tono);
            const wc = _snap(this._tw(_eChip, cell.text) + 11.4);
            c.roundRect(_snap(xs[i]) + 6, _snap(ry + 5.25), wc, 12.75, 6.375, fondo);
            this._t(_eChip, cell.text, _snap(xs[i]) + 11.47, ry + 13.5, { color });
            break;
          }
          case 'id':
            this._t(eId, cell.text, x, b0);
            break;
          case 'detalle':
            this._lines(eDet, celdas[i], x, b0);
            break;
          case 'texto':
            this._lines(eTxt, celdas[i], x, b0);
            break;
        }
      }
      // El alto de las filas se acumula sin redondear; solo se ajusta la raya.
      exacto = (nuevaPagina ? ry : exacto) + alto;
      nuevaPagina = false;
      ry = _snap(exacto);
      c.rect(_xl, ry, _w, 0.75, _linea);
      this.y = ry + 0.75;
    }
    this.prev = 'tabla';
  }

  // ── Línea de tiempo (bitácora) ──

  private _timeline(b: TimelineB): void {
    const c = this.c;
    const eFecha = _E(ActaFont.semibold, 10, _navy);
    const eTag = _E(ActaFont.monoBold, 6.4, _teal, { tracking: 0.1 });
    const eTxt = _E(ActaFont.regular, 8.8, _texto, { pitch: 12.75 });
    const ePend = _E(ActaFont.regular, 8.4, _navy, { pitch: 11.75 });
    const ePie = _E(ActaFont.mono, 6.6, _gris, { pitch: 9.75 });
    const xt = 75.19;
    const anchoTxt = _xr - 75.0;
    let base = this.y + (this.prev === 'regla' ? 18.75 : 21);
    let lineaDesde = _snap(base - 10.5);

    const cierraLinea = (hasta: number): void => c.rect(57, lineaDesde, 1.5, _snap(hasta) - lineaDesde, _linea);

    const puntos: [number, number][] = []; // [página, base] de cada punto, para pintarlos sobre la línea
    let paginaVirtual = c.page;
    for (let n = 0; n < b.entries.length; n++) {
      const e = b.entries[n];
      const txt = this._wrap(eTxt, e.texto, anchoTxt);
      const pend = (e.pendientes ?? '').length === 0 ? [] : this._wrap(ePend, e.pendientes!, anchoTxt - 2 * 8.68);
      const filasFotos = Math.trunc((e.fotos.length + 2) / 3);
      let alto = 16.5 + (txt.length - 1) * 12.75;
      if (pend.length > 0) alto += 9.75 + 25.5 + (pend.length - 1) * 11.75 + 9.75;
      if (filasFotos > 0) alto += (pend.length > 0 ? 6.75 : 11.25) + filasFotos * 84.75 + (filasFotos - 1) * 9;
      alto += 11.25;
      if (n > 0 && !this._fits(base + alto + 3)) {
        cierraLinea(_bottom + 0.75);
        this._newPage();
        paginaVirtual++;
        base = this.y + 10.5;
        lineaDesde = _top;
      }
      puntos.push([c.mute ? paginaVirtual : c.page, base]);
      this._t(eFecha, e.fecha, xt, base);
      this._t(eTag, e.etiqueta.toUpperCase(), _xr, base, { align: TextAlign.right });
      const cy = this._lines(eTxt, txt, xt, base + 16.5);
      let bajo = cy; // borde de referencia para lo siguiente
      let trasCaja = false;
      if (pend.length > 0) {
        const top = _snap(cy + 9.75);
        const h = _snap(25.5 + (pend.length - 1) * 11.75 + 9.75);
        c.roundRect(75, top, anchoTxt, h, _radio, _cajaNaranja);
        this._t(_eEtiqueta, 'PENDIENTES', 83.68, top + 12.75, { color: _naranjaTexto });
        this._lines(ePend, pend, 83.68, top + 25.5);
        bajo = top + h;
        trasCaja = true;
      }
      if (e.fotos.length > 0) {
        let top = _snap(bajo + (trasCaja ? 6.75 : 11.25));
        for (let i = 0; i < e.fotos.length; i += 3) {
          for (let k = 0; k < 3 && i + k < e.fotos.length; k++) {
            const f = e.fotos[i + k];
            const x = _snap(75 + k * 159.75);
            c.roundRect(x, top, 150.75, 84.75, _radio, _caja);
            if (f.bytes === null || !c.imageCover(f.key, f.bytes, x, top, 150.75, 84.75, _radio)) this.missing++;
          }
          bajo = top + 84.75;
          top = _snap(top + 84.75 + 9);
        }
      }
      const pieBase = bajo + 11.25;
      let x = xt;
      const pieTxt = e.enlace === null ? e.pie : `${e.pie} · `;
      x += this._t(ePie, pieTxt, xt, pieBase);
      if (e.enlace !== null) {
        const w = this._t(_E(ActaFont.mono, 6.6, _teal), e.enlace, x, pieBase);
        if (e.url !== null) c.link(_snap(x), _snap(pieBase - 6), _snap(w + 0.4), 7.5, e.url);
      }
      this.y = _snap(pieBase);
      base = this.y + 27.75;
    }
    cierraLinea(this.y + 17.25);
    this.y = _snap(this.y + 17.25);
    // Los puntos van encima de la línea.
    const actual = c.page;
    for (const [pagina, bb] of c.mute ? [] : puntos) {
      c.setPage(pagina);
      c.ellipse(58.875, _snap(bb) - 0.375, 7.125, 7.125, _blanco);
      c.ellipse(58.875, _snap(bb) - 0.375, 4.875, 4.875, _teal);
    }
    c.setPage(actual);
    this.prev = 'timeline';
  }

  // ───────────────────────── anexo fotográfico ─────────────────────────

  /** Devuelve el número de la primera página del anexo. */
  private _anexo(a: Annex): number {
    const c = this.c;
    c.addPage();
    const primera = c.page;
    let top: number;
    if (this.interna) {
      c.asset('cabecera_interna_2', 0, 0, 595.5, 129);
      c.asset('brillo_interna', 383, 0, 212, 100);
      this._chipRelleno(a.chip, 28.5, 14.25, 37.5);
      c.asset('logo_sunny_blanco', 464.25, 28.5, 80.25, 28.5);
      c.text(ActaFont.semibold, 17, _blanco, a.titulo, _x0, 85.5, { tracking: -0.02 });
      c.text(ActaFont.mono, 7.8, _blanco, a.subtitulo, _x0, 105.75);
      top = 149.25;
    } else {
      c.asset('barra_cliente', 0, 0, 595.5, 7.5);
      this._chipBorde(a.chip, 31.5);
      c.asset('logo_promigas', 492.75, 27, 51.75, 25.5);
      c.text(ActaFont.semibold, 17, _teal, a.titulo, _x0, 81.75, { tracking: -0.02 });
      c.text(ActaFont.mono, 7.4, _gris, a.subtitulo, _x0, 99);
      top = 113.25;
      if ((a.intro ?? '').length > 0) {
        const e = _E(ActaFont.regular, 8.6, _gris, { pitch: 13.5 });
        const last = this._lines(e, this._wrap(e, a.intro!, _w), _x0, 128.25);
        top = last + 15;
      }
    }
    const xs = [51.0, 219.0, 387.75];
    const ws = [156.75, 157.5, 156.75];
    const eTit = _E(ActaFont.semibold, 8, _navy, { pitch: 10.5 });
    const eCom = _E(ActaFont.regular, 7.4, _gris, { pitch: 11.06 });
    // Filas de hasta tres fotos; una foto a ancho completo va sola en su fila.
    const filas: (typeof a.fotos)[] = [];
    for (const f of a.fotos) {
      const ultima = filas[filas.length - 1];
      if (f.anchoCompleto) filas.push([f]);
      else if (ultima !== undefined && ultima.length < 3 && !ultima[0].anchoCompleto) ultima.push(f);
      else filas.push([f]);
    }
    for (const fila of filas) {
      if (fila[0].anchoCompleto) {
        top = this._fotoAnchoCompleto(fila[0], top, eTit, eCom);
        continue;
      }
      // Alto de la fila: la foto más su texto más largo.
      const textos: [string[], string[]][] = fila.map((f) => [
        this._wrap(eTit, f.title, 156.75),
        (f.comment ?? '').length === 0 ? [] : this._wrap(eCom, f.comment!, 156.75),
      ]);
      let altoTexto = 0.0;
      for (const [t, cm] of textos) {
        const h = 13.5 + (t.length - 1) * 10.5 + (cm.length === 0 ? 0 : 10.5 + (cm.length - 1) * 11.06);
        if (h > altoTexto) altoTexto = h;
      }
      if (altoTexto < 35.06) altoTexto = 35.06;
      if (!this._fits(top + 124.5 + altoTexto + 3)) {
        c.addPage();
        top = _top;
      }
      top = _snap(top);
      for (let k = 0; k < fila.length; k++) {
        const f = fila[k];
        c.roundRect(xs[k], top, ws[k], 124.5, _radio, _caja);
        if (f.bytes === null || !c.imageCover(f.key, f.bytes, xs[k], top, ws[k], 124.5, _radio)) this.missing++;
        const [t, cm] = textos[k];
        const xt = k === 0 ? _x0 : xs[k] + (k === 1 ? 0.28 : -0.21);
        const bt = this._lines(eTit, t, xt, top + 124.5 + 13.5);
        if (cm.length > 0) this._lines(eCom, cm, xt, bt + 10.5);
      }
      top = top + 124.5 + altoTexto + 18.19;
    }
    return primera;
  }

  /** Foto a todo el ancho del texto, con su proporción (sin recortar), y su título debajo. Devuelve el nuevo top. */
  private _fotoAnchoCompleto(f: PhotoItem, top: number, eTit: ReturnType<typeof _E>, eCom: ReturnType<typeof _E>): number {
    const c = this.c;
    const w = _w;
    const tam = f.bytes === null ? null : c.imageSize(f.key, f.bytes);
    // Alto según la proporción de la imagen, sin pasar de lo que cabe en una página interior.
    const altoMax = 600;
    let h = tam === null ? 280 : (w * tam.h) / tam.w;
    let ancho = w;
    if (h > altoMax) {
      ancho = (w * altoMax) / h;
      h = altoMax;
    }
    const x = _x0 + (w - ancho) / 2;
    const t = this._wrap(eTit, f.title, w);
    const cm = (f.comment ?? '').length === 0 ? [] : this._wrap(eCom, f.comment!, w);
    const altoTexto = 13.5 + (t.length - 1) * 10.5 + (cm.length === 0 ? 0 : 10.5 + (cm.length - 1) * 11.06);
    if (!this._fits(top + h + altoTexto + 3)) {
      c.addPage();
      top = _top;
    }
    top = _snap(top);
    c.roundRect(x, top, ancho, h, _radio, _caja);
    if (f.bytes === null || !c.imageCover(f.key, f.bytes, x, top, ancho, h, _radio)) this.missing++;
    const bt = this._lines(eTit, t, _x0, top + h + 13.5);
    if (cm.length > 0) this._lines(eCom, cm, _x0, bt + 10.5);
    return top + h + altoTexto + 18.19;
  }

  // ───────────────────────── encabezado y pie de página ─────────────────────────

  private _encabezadosYPies(anexoDesde: number): void {
    const { c, doc } = this;
    const ePie = _E(ActaFont.mono, 6.4, _gris);
    const eEnc = _E(ActaFont.monoBold, 6.4, _teal, { tracking: 0.13 });
    const total = c.pageCount;
    for (let p = 1; p <= total; p++) {
      c.setPage(p);
      const interior = p !== 1 && p !== anexoDesde;
      const base = interior ? 810.75 : 811.5;
      const pagina = `Página ${p} de ${total}`;
      // El pie se recorta con «…» para no montarse sobre el número de página
      // (QA 2026-12-11: con un nombre de proyecto largo se solapaban).
      this._t(ePie, this._recortar(ePie, doc.pie, 544.48 - this._tw(ePie, pagina) - 12 - _x0), _x0, base);
      this._t(ePie, pagina, 544.48, base, { align: TextAlign.right });
      if (!interior) continue;
      this._t(eEnc, doc.encabezado.toUpperCase(), _x0, 31.5);
      if (this.interna) {
        c.asset('logo_sunny_color', 471, 16.5, 73.5, 25.5);
      } else {
        c.asset('logo_promigas', 492.75, 16.5, 51.75, 25.5);
      }
    }
  }
}

/** Bytes PNG mínimos para pruebas: 1×1 transparente. */
export const pngVacio = new Uint8Array([
  0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x00, 0x00, 0x0d, 0x49, 0x48, 0x44, 0x52,
  0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x06, 0x00, 0x00, 0x00, 0x1f, 0x15, 0xc4,
  0x89, 0x00, 0x00, 0x00, 0x0d, 0x49, 0x44, 0x41, 0x54, 0x78, 0x9c, 0x63, 0x00, 0x01, 0x00, 0x00,
  0x05, 0x00, 0x01, 0x0d, 0x0a, 0x2d, 0xb4, 0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4e, 0x44, 0xae,
  0x42, 0x60, 0x82,
]);
