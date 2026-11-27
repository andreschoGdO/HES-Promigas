'use client';

/**
 * PDF de un acta de visita, con el formato del equipo de diseño (2026-11):
 * las de cara al cliente con la marca Promigas y las internas con la de Sunny.
 *
 * El trabajo se reparte en tres piezas, cada una con su gemelo en la app
 * (`sunny_visitas/lib/pdf/`):
 *   - `pdf/acta-builders.ts`: convierte la visita en el documento (textos y reglas).
 *   - `pdf/acta-layout.ts`: lo maqueta página por página.
 *   - `pdf/acta-canvas.ts`: lo dibuja con jsPDF.
 */

import { findSchema, type VisitType, type VisitTypeSchema } from './visit-schemas';
import { armarActa, type ActaFoto } from './pdf/acta-builders';
import { ActaCanvas, type PdfAssets, webPdfAssets } from './pdf/acta-canvas';
import type { ActaDoc } from './pdf/acta-doc';
import { layoutActa } from './pdf/acta-layout';

export interface VisitPDFData {
  id: string;
  visit_type: VisitType;
  casa: string | null;
  technician_name: string | null;
  technician_email: string | null;
  contratista: string | null;
  visit_date: string;
  visit_time: string | null;
  status: string;
  form_data: Record<string, unknown>;
  notes: string | null;
  lat: number | null;
  lng: number | null;
  created_at: string;
}

export interface VisitPhoto {
  id: string;
  url: string | null;
  filename: string | null;
  description: string | null;
}

export interface PdfResult {
  bytes: Uint8Array;
  filename: string;
  /** Fotos que no se pudieron pintar: sin bytes o ilegibles. */
  missingPhotos: number;
}

/** Dibuja `doc` y devuelve los bytes del PDF y cuántas fotos faltaron. */
export function renderActaDoc(doc: ActaDoc, assets: PdfAssets, { compress = true }: { compress?: boolean } = {}): { bytes: Uint8Array; missing: number } {
  const canvas = new ActaCanvas(assets, { compress });
  const missing = layoutActa(canvas, doc);
  return { bytes: canvas.save({ title: doc.tituloPdf }), missing };
}

/** Nombre de archivo del PDF de un acta — igual al de la app. */
export function actaPdfFilename(schema: VisitTypeSchema, visit: Pick<VisitPDFData, 'casa' | 'visit_date'>): string {
  const safeCasa = (visit.casa ?? 'sin-casa').replace(/[^a-zA-Z0-9_-]/g, '_');
  return `Acta-${schema.shortLabel.replace(/\s+/g, '_')}-${safeCasa}-${visit.visit_date}.pdf`;
}

const aNumero = (v: unknown): number | null => {
  const n = typeof v === 'number' ? v : typeof v === 'string' ? parseFloat(v) : NaN;
  return Number.isFinite(n) ? n : null;
};

export function buildActaPdf({
  schema,
  visit,
  photos,
  assets,
  compress = true,
}: {
  schema: VisitTypeSchema;
  visit: VisitPDFData;
  photos: ActaFoto[];
  assets: PdfAssets;
  compress?: boolean;
}): PdfResult {
  const doc = armarActa(
    {
      visit_type: visit.visit_type,
      casa: visit.casa,
      visit_date: visit.visit_date,
      technician_name: visit.technician_name,
      form_data: visit.form_data ?? {},
      notes: visit.notes ?? null,
      lat: aNumero(visit.lat),
      lng: aNumero(visit.lng),
    },
    photos,
    { schema },
  );
  if (doc === null) throw new Error(`No hay formato de PDF para el acta "${visit.visit_type}"`);
  const { bytes, missing } = renderActaDoc(doc, assets, { compress });
  return { bytes, filename: actaPdfFilename(schema, visit), missingPhotos: missing };
}

/**
 * Descarga una foto (URL firmada de Supabase Storage). null si no se pudo:
 * el PDF deja el recuadro vacío y la cuenta como faltante.
 */
export async function fetchImageBytes(url: string | null | undefined): Promise<Uint8Array | null> {
  if (!url) return null;
  try {
    const r = await fetch(url);
    if (!r.ok) {
      console.error(`[PDF] no se pudo descargar la foto (${r.status})`, url);
      return null;
    }
    return new Uint8Array(await r.arrayBuffer());
  } catch (e) {
    console.error('[PDF] no se pudo descargar la foto:', e, url);
    return null;
  }
}

/** Blob PDF a partir de los bytes. */
export const pdfBlob = (bytes: Uint8Array): Blob => new Blob([bytes as BlobPart], { type: 'application/pdf' });

/** Dispara la descarga de un PDF ya armado. */
export function descargarPdf(bytes: Uint8Array, filename: string): void {
  const url = URL.createObjectURL(pdfBlob(bytes));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  // El navegador necesita la URL viva un instante para iniciar la descarga.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Arma el PDF completo de la visita. Función interna compartida por
// generateVisitPDF (descarga) y buildVisitPDFBlob (Blob para el ZIP masivo).
async function buildVisitPdf(visit: VisitPDFData, photos: VisitPhoto[]): Promise<PdfResult> {
  const schema = findSchema(visit.visit_type);
  if (!schema) throw new Error(`Schema no encontrado para ${visit.visit_type}`);
  const [assets, fotos] = await Promise.all([
    webPdfAssets(),
    Promise.all(
      photos.map(
        async (p): Promise<ActaFoto> => ({
          bytes: await fetchImageBytes(p.url),
          // La categoría elegida al tomar la foto es su título. Todavía no hay
          // un campo aparte para el comentario del técnico.
          titulo: (p.description || p.filename || '').trim(),
        }),
      ),
    ),
  ]);
  const result = buildActaPdf({ schema, visit, photos: fotos, assets });
  if (result.missingPhotos > 0) {
    console.warn(`[PDF] ${result.missingPhotos} foto(s) sin pintar (no se pudieron descargar o el formato no es compatible).`);
  }
  return result;
}

// Genera y descarga el PDF de la visita
export async function generateVisitPDF(visit: VisitPDFData, photos: VisitPhoto[]) {
  const { bytes, filename } = await buildVisitPdf(visit, photos);
  descargarPdf(bytes, filename);
}

/**
 * Versión "build only" — devuelve el Blob y el filename sugerido sin disparar
 * descarga. Útil para empaquetar múltiples actas en un .zip.
 */
export async function buildVisitPDFBlob(visit: VisitPDFData, photos: VisitPhoto[]): Promise<{ blob: Blob; filename: string }> {
  const { bytes, filename } = await buildVisitPdf(visit, photos);
  return { blob: pdfBlob(bytes), filename };
}
