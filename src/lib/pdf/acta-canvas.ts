/**
 * Lienzo de dibujo de los PDF de actas: puntos, origen arriba a la izquierda.
 *
 * Es la única parte que conoce jsPDF. El maquetador (`acta-layout.ts`) solo
 * usa estas operaciones, que tienen su gemelo con los mismos nombres en la
 * app (`sunny_visitas/lib/pdf/acta_canvas.dart`, sobre el paquete `pdf`).
 */

import { jsPDF } from 'jspdf';
import { ACTA_FONTS, ActaFont, actaSafeText, actaSize, shapeText } from './acta-text';

/**
 * Fuentes e imágenes fijas del documento. La web las descarga de
 * `public/pdf/` (ver `webPdfAssets`); las herramientas, del disco.
 */
export interface PdfAssets {
  fonts: Record<ActaFont, Uint8Array>;
  /** Por nombre de archivo sin extensión (ver `PdfAssets.imageNames`). */
  images: Record<string, Uint8Array>;
}

const imageNames = [
  'logo_promigas',
  'logo_sunny_blanco',
  'logo_sunny_color',
  'barra_cliente',
  'brillo_interna',
  'cabecera_interna_1',
  'cabecera_interna_2',
  'cabecera_interna_3',
] as const;

export const PdfAssets = {
  imageNames,

  /**
   * Carga todo con `read`, que recibe la ruta relativa a `public/pdf/`
   * (`fonts/Geist-Regular.ttf`, `img/logo_promigas.png`).
   */
  async load(read: (path: string) => Promise<Uint8Array>): Promise<PdfAssets> {
    const fonts = {} as Record<ActaFont, Uint8Array>;
    for (const f of ACTA_FONTS) {
      fonts[f] = await read(`fonts/${f}.ttf`);
    }
    const images: Record<string, Uint8Array> = {};
    for (const n of imageNames) {
      images[n] = await read(`img/${n}.png`);
    }
    return { fonts, images };
  },
};

/** ¿`bytes` empieza como un TrueType (`.ttf`) o un PNG (`.png`), según la ruta? */
function esArchivoEsperado(path: string, bytes: Uint8Array): boolean {
  const empieza = (...firma: number[]) => firma.every((b, i) => bytes[i] === b);
  if (path.endsWith('.ttf')) return empieza(0x00, 0x01, 0x00, 0x00) || empieza(0x74, 0x72, 0x75, 0x65);
  if (path.endsWith('.png')) return empieza(0x89, 0x50, 0x4e, 0x47);
  return true;
}

let _webAssets: Promise<PdfAssets> | null = null;

/**
 * Recursos del PDF en el navegador: se descargan de `/pdf/…` una sola vez
 * por sesión. Si la descarga falla, el siguiente intento vuelve a pedirlos.
 */
export function webPdfAssets(): Promise<PdfAssets> {
  if (!_webAssets) {
    _webAssets = PdfAssets.load(async (path) => {
      const r = await fetch(`/pdf/${path}`);
      if (!r.ok) throw new Error(`No se pudo cargar /pdf/${path} (${r.status})`);
      const bytes = new Uint8Array(await r.arrayBuffer());
      // Si el servidor redirige la petición (p. ej. a una página de la app),
      // llega HTML con estado 200: se comprueba que sea el archivo pedido.
      if (!esArchivoEsperado(path, bytes)) throw new Error(`El servidor no entregó /pdf/${path}: respondió otro contenido`);
      return bytes;
    }).catch((e) => {
      _webAssets = null;
      throw e;
    });
  }
  return _webAssets;
}

export type TextAlign = 'left' | 'center' | 'right';
export const TextAlign = { left: 'left', center: 'center', right: 'right' } as const;

/** Bytes → base64 (jsPDF recibe así las fuentes). Por tramos, para no pasar
 *  de golpe cientos de miles de argumentos a `fromCharCode`. */
function base64(bytes: Uint8Array): string {
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}

// Las fuentes en base64 se calculan una vez por juego de recursos.
const _fontsB64 = new WeakMap<PdfAssets, Record<string, string>>();
function fontsBase64(assets: PdfAssets): Record<string, string> {
  let b = _fontsB64.get(assets);
  if (!b) {
    b = {};
    for (const f of ACTA_FONTS) b[f] = base64(assets.fonts[f]);
    _fontsB64.set(assets, b);
  }
  return b;
}

/**
 * Canales de un color `0xRRGGBB` como textos de 0 a 1. Si se le pasan números
 * (0–255), jsPDF redondea el relleno y el trazo a 2 decimales y el color
 * cambia hasta en 1/255; los textos los escribe tal cual (así lo documenta).
 */
const canales = (rgb: number): [string, string, string] => [
  (((rgb >> 16) & 255) / 255).toFixed(6),
  (((rgb >> 8) & 255) / 255).toFixed(6),
  ((rgb & 255) / 255).toFixed(6),
];

/** Los tipos de jsPDF solo declaran los canales como números. */
interface ColorApi {
  setFillColor(r: string, g: string, b: string): jsPDF;
  setDrawColor(r: string, g: string, b: string): jsPDF;
  setTextColor(r: string, g: string, b: string): jsPDF;
}

/** Constante con la que el paquete `pdf` de Dart aproxima un cuarto de círculo. */
const _m4 = 0.551784;

interface Img {
  /** Formato que reconoce jsPDF ('PNG', 'JPEG', 'WEBP'…). */
  format: string;
  w: number;
  h: number;
}

export class ActaCanvas {
  /** Tamaño de página de los PDF de referencia (A4 según Chromium). */
  static readonly pageWidth = 594.96;
  static readonly pageHeight = 841.92;

  readonly assets: PdfAssets;
  private readonly _pdf: jsPDF;
  private readonly _images = new Map<string, Img | null>();
  private _pages = 1;
  private _current = 0;

  /**
   * En true no se dibuja nada: sirve para medir un bloque antes de decidir
   * si va en esta página o en la siguiente.
   */
  mute = false;

  constructor(assets: PdfAssets, { compress = true }: { compress?: boolean } = {}) {
    this.assets = assets;
    // El constructor de jsPDF ya crea la primera página.
    this._pdf = new jsPDF({ unit: 'pt', format: [ActaCanvas.pageWidth, ActaCanvas.pageHeight], compress });
    const b64 = fontsBase64(assets);
    for (const f of ACTA_FONTS) {
      this._pdf.addFileToVFS(`${f}.ttf`, b64[f]);
      this._pdf.addFont(`${f}.ttf`, f, 'normal');
    }
    // Deja el espaciado en 0 explícito: así jsPDF escribe el `Tc` de cada
    // texto y no se arrastra el de uno anterior.
    this._pdf.setCharSpace(0);
  }

  get pageCount(): number {
    return this._pages;
  }

  /** Página actual, desde 1. */
  get page(): number {
    return this._current + 1;
  }

  addPage(): void {
    this._pdf.addPage([ActaCanvas.pageWidth, ActaCanvas.pageHeight]);
    this._pages++;
    this._current = this._pages - 1;
  }

  setPage(n: number): void {
    this._current = Math.min(Math.max(n, 1), this._pages) - 1;
    this._pdf.setPage(this._current + 1);
  }

  private _fill(rgb: number): void {
    (this._pdf as unknown as ColorApi).setFillColor(...canales(rgb));
  }

  private _stroke(rgb: number): void {
    (this._pdf as unknown as ColorApi).setDrawColor(...canales(rgb));
  }

  // ── Texto ──

  /**
   * Dibuja `text` con la línea base en `y`. `x` es el borde izquierdo, el
   * centro o el borde derecho según `align`. Devuelve el ancho.
   *
   * jsPDF no alinea, ni junta letras, ni parte renglones: cada tramo ya
   * compuesto por `shapeText` se escribe en su sitio.
   */
  text(
    font: ActaFont,
    size: number,
    color: number,
    text: string,
    x: number,
    y: number,
    { tracking = 0, align = TextAlign.left }: { tracking?: number; align?: TextAlign } = {},
  ): number {
    const safe = actaSafeText(font, text);
    if (safe.length === 0) return 0;
    const shaped = shapeText(font, size, safe, { tracking });
    if (this.mute) return shaped.width;
    const real = actaSize(size);
    let x0 = x;
    if (align === TextAlign.right) x0 = x - shaped.width;
    if (align === TextAlign.center) x0 = x - shaped.width / 2;
    const g = this._pdf;
    g.setFont(font, 'normal');
    g.setFontSize(real);
    (g as unknown as ColorApi).setTextColor(...canales(color));
    for (const ch of shaped.chunks) {
      g.text(ch.text, x0 + ch.dx, y, { charSpace: tracking * real, align: 'left', baseline: 'alphabetic' });
    }
    return shaped.width;
  }

  // ── Formas ──

  /**
   * Arma (sin pintar) un rectángulo de esquinas redondeadas, con las mismas
   * curvas que el paquete `pdf` de Dart. No se usa `roundedRect` de jsPDF
   * porque tres de sus cuatro esquinas salen con otra curva y el borde se
   * ve distinto.
   */
  private _rrectPath(x: number, y: number, w: number, h: number, rv: number, rh: number): void {
    const g = this._pdf;
    const top = y;
    const bot = y + h;
    g.moveTo(x, bot - rv);
    g.curveTo(x, bot - rv + _m4 * rv, x + rh - _m4 * rh, bot, x + rh, bot);
    g.lineTo(x + w - rh, bot);
    g.curveTo(x + w - rh + _m4 * rh, bot, x + w, bot - rv + _m4 * rv, x + w, bot - rv);
    g.lineTo(x + w, top + rv);
    g.curveTo(x + w, top + rv - _m4 * rv, x + w - rh + _m4 * rh, top, x + w - rh, top);
    g.lineTo(x + rh, top);
    g.curveTo(x + rh - _m4 * rh, top, x, top + rv - _m4 * rv, x, top + rv);
    g.lineTo(x, bot - rv);
  }

  rect(x: number, y: number, w: number, h: number, color: number): void {
    if (this.mute) return;
    this._fill(color);
    this._pdf.rect(x, y, w, h, 'F');
  }

  /** Rectángulo con solo las dos esquinas de arriba redondeadas (barras). */
  roundTopRect(x: number, y: number, w: number, h: number, r: number, color: number): void {
    if (this.mute) return;
    const rr = r > h ? h : r;
    const k = 0.5522847498;
    const top = y;
    const bot = y + h;
    this._fill(color);
    this._pdf
      .moveTo(x, bot)
      .lineTo(x, top + rr)
      .curveTo(x, top + rr - rr * k, x + rr - rr * k, top, x + rr, top)
      .lineTo(x + w - rr, top)
      .curveTo(x + w - rr + rr * k, top, x + w, top + rr - rr * k, x + w, top + rr)
      .lineTo(x + w, bot)
      .close()
      .fill();
  }

  roundRect(x: number, y: number, w: number, h: number, r: number, color: number): void {
    if (this.mute) return;
    const rr = r > h / 2 ? h / 2 : r;
    this._fill(color);
    this._rrectPath(x, y, w, h, rr, rr);
    this._pdf.fill();
  }

  /** Contorno redondeado; (x, y, w, h) es el borde exterior del trazo. */
  strokeRoundRect(x: number, y: number, w: number, h: number, r: number, color: number, lineWidth: number): void {
    if (this.mute) return;
    const d = lineWidth / 2;
    const rr = Math.min(Math.max(r - d, 0.0), (h - lineWidth) / 2);
    this._stroke(color);
    this._pdf.setLineWidth(lineWidth);
    this._rrectPath(x + d, y + d, w - lineWidth, h - lineWidth, rr, rr);
    this._pdf.stroke();
  }

  ellipse(cx: number, cy: number, rx: number, ry: number, color: number): void {
    if (this.mute) return;
    this._fill(color);
    this._pdf
      .moveTo(cx, cy + ry)
      .curveTo(cx + _m4 * rx, cy + ry, cx + rx, cy + _m4 * ry, cx + rx, cy)
      .curveTo(cx + rx, cy - _m4 * ry, cx + _m4 * rx, cy - ry, cx, cy - ry)
      .curveTo(cx - _m4 * rx, cy - ry, cx - rx, cy - _m4 * ry, cx - rx, cy)
      .curveTo(cx - rx, cy + _m4 * ry, cx - _m4 * rx, cy + ry, cx, cy + ry)
      .fill();
  }

  /** Línea punteada horizontal de 0,75 pt (puntos de 0,75 cada 1,5). */
  dotted(x0: number, x1: number, y: number, color: number): void {
    if (this.mute) return;
    const g = this._pdf;
    g.saveGraphicsState();
    this._stroke(color);
    g.setLineWidth(0.75);
    g.setLineCap('butt');
    g.setLineDashPattern([0.75, 0.75], 0);
    g.line(x0, y + 0.375, x1, y + 0.375, 'S');
    g.setLineDashPattern([], 0);
    g.restoreGraphicsState();
  }

  // ── Imágenes ──

  /** Mira si `bytes` es una imagen que jsPDF sabe leer y cuánto mide. null si no. */
  private _decode(key: string, bytes: Uint8Array): Img | null {
    const hit = this._images.get(key);
    if (hit !== undefined) return hit;
    let img: Img | null = null;
    try {
      const p = this._pdf.getImageProperties(bytes);
      if (p.width > 0 && p.height > 0) img = { format: p.fileType, w: p.width, h: p.height };
    } catch {
      img = null;
    }
    this._images.set(key, img);
    return img;
  }

  /** Pinta la imagen ya reconocida. false si jsPDF no pudo incrustarla. */
  private _draw(key: string, bytes: Uint8Array, img: Img, x: number, y: number, w: number, h: number): boolean {
    try {
      // `key` hace de alias: la misma imagen se incrusta una sola vez.
      this._pdf.addImage(bytes, img.format, x, y, w, h, key, 'FAST');
      return true;
    } catch {
      this._images.set(key, null);
      return false;
    }
  }

  /** Imagen fija del documento (logo, fondo), estirada al recuadro. */
  asset(name: string, x: number, y: number, w: number, h: number): void {
    if (this.mute) return;
    const bytes = this.assets.images[name];
    const img = this._decode(`asset:${name}`, bytes);
    if (img === null) return;
    this._draw(`asset:${name}`, bytes, img, x, y, w, h);
  }

  /**
   * ¿Se puede leer `bytes` como imagen? `key` la identifica para no
   * decodificarla dos veces.
   */
  canDraw(key: string, bytes: Uint8Array): boolean {
    return this._decode(key, bytes) !== null;
  }

  /** Tamaño natural en píxeles, o null si no se puede leer. */
  imageSize(key: string, bytes: Uint8Array): { w: number; h: number } | null {
    const img = this._decode(key, bytes);
    return img === null ? null : { w: img.w, h: img.h };
  }

  /** Imagen estirada al recuadro (firmas). */
  image(key: string, bytes: Uint8Array, x: number, y: number, w: number, h: number): boolean {
    const img = this._decode(key, bytes);
    if (img === null) return false;
    if (this.mute) return true;
    return this._draw(key, bytes, img, x, y, w, h);
  }

  /**
   * Imagen que llena el recuadro recortando lo que sobre, con esquinas
   * redondeadas (`object-fit: cover`).
   */
  imageCover(key: string, bytes: Uint8Array, x: number, y: number, w: number, h: number, r: number): boolean {
    const img = this._decode(key, bytes);
    if (img === null) return false;
    if (this.mute) return true;
    const escala = w / img.w > h / img.h ? w / img.w : h / img.h;
    const iw = img.w * escala;
    const ih = img.h * escala;
    const ix = x + (w - iw) / 2;
    const iy = y + (h - ih) / 2;
    const g = this._pdf;
    g.saveGraphicsState();
    this._rrectPath(x, y, w, h, r, r);
    g.clip();
    g.discardPath();
    const ok = this._draw(key, bytes, img, ix, iy, iw, ih);
    g.restoreGraphicsState();
    return ok;
  }

  /** Zona pulsable que abre `url`. */
  link(x: number, y: number, w: number, h: number, url: string): void {
    if (this.mute) return;
    this._pdf.link(x, y, w, h, { url });
  }

  /** Bytes del PDF terminado. */
  save({ title }: { title?: string } = {}): Uint8Array {
    if (title !== undefined) {
      this._pdf.setProperties({ title, creator: 'Sunny Visitas' });
    }
    return new Uint8Array(this._pdf.output('arraybuffer'));
  }
}
