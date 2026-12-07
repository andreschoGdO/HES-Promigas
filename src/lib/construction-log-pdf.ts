'use client';

/**
 * PDF de una Bitácora de Construcción (documento interno, marca Sunny):
 * línea de tiempo por jornada. Usa el mismo maquetador que las actas
 * (`pdf/acta-layout.ts`); la redacción vive en `armarBitacora`
 * (`pdf/acta-builders.ts`). Gemelo en la app:
 * `sunny_visitas/lib/pdf/bitacora_pdf.dart`.
 */

import { armarBitacora, type ActaFoto, type BitacoraJornada } from './pdf/acta-builders';
import { type PdfAssets, webPdfAssets } from './pdf/acta-canvas';
import { descargarPdf, fetchImageBytes, pdfBlob, reducirFotoParaPdf, renderActaDoc, type PdfResult } from './visit-pdf';

export interface ConstructionLogPDFData {
  id: string;
  casa: string;
  contratista: string | null;
  status: 'abierta' | 'cerrada';
  opened_at: string;
  closed_at: string | null;
}

export interface ConstructionLogEntryPhotoPDF {
  url: string | null;
  filename: string | null;
  description: string | null;
  category?: string | null;
}

export interface ConstructionLogEntryPDF {
  entry_date: string;
  etapa: string | null;
  clima: string | null;
  descripcion: string;
  observaciones: string | null;
  lat: number | null;
  lng: number | null;
  created_by: string | null;
  created_at: string;
  photos: ConstructionLogEntryPhotoPDF[];
}

/** Nombre de archivo del PDF de una bitácora — igual al de la app (fecha de hoy). */
export function bitacoraPdfFilename(casa: string, now: Date = new Date()): string {
  const safeCasa = casa.replace(/[^a-zA-Z0-9_-]/g, '_');
  return `Bitacora-${safeCasa}-${now.toISOString().slice(0, 10)}.pdf`;
}

export function buildBitacoraPdf({
  log,
  entries,
  assets,
  now,
  compress = true,
}: {
  log: ConstructionLogPDFData;
  entries: BitacoraJornada[];
  assets: PdfAssets;
  now?: Date;
  compress?: boolean;
}): PdfResult {
  const doc = armarBitacora(log, entries);
  const { bytes, missing } = renderActaDoc(doc, assets, { compress });
  return { bytes, filename: bitacoraPdfFilename(log.casa, now), missingPhotos: missing };
}

async function buildConstructionLogPdf(log: ConstructionLogPDFData, entries: ConstructionLogEntryPDF[]): Promise<PdfResult> {
  const [assets, jornadas] = await Promise.all([
    webPdfAssets(),
    Promise.all(
      entries.map(
        async (entry): Promise<BitacoraJornada> => ({
          entry,
          // Fotos de la jornada, en orden.
          fotos: await Promise.all(
            (entry.photos ?? []).map(
              async (p): Promise<ActaFoto> => ({
                bytes: await reducirFotoParaPdf(await fetchImageBytes(p.url)),
                titulo: (p.category ?? p.description ?? p.filename ?? '').trim(),
              }),
            ),
          ),
        }),
      ),
    ),
  ]);
  const result = buildBitacoraPdf({ log, entries: jornadas, assets });
  if (result.missingPhotos > 0) {
    console.warn(`[PDF bitácora] ${result.missingPhotos} foto(s) sin pintar (no se pudieron descargar o el formato no es compatible).`);
  }
  return result;
}

export async function generateConstructionLogPDF(log: ConstructionLogPDFData, entries: ConstructionLogEntryPDF[]) {
  const { bytes, filename } = await buildConstructionLogPdf(log, entries);
  descargarPdf(bytes, filename);
}

/** Versión "build only" — igual patrón que buildVisitPDFBlob en visit-pdf.ts. */
export async function buildConstructionLogPDFBlob(log: ConstructionLogPDFData, entries: ConstructionLogEntryPDF[]): Promise<{ blob: Blob; filename: string }> {
  const { bytes, filename } = await buildConstructionLogPdf(log, entries);
  return { blob: pdfBlob(bytes), filename };
}
