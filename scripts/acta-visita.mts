// Arma el PDF de una visita real leyendo la base (form_data y fotos), igual que la web.
//   node --env-file=.env.local scripts/acta-visita.mts <visit_id> <salida.pdf> [--sin-render]
// --sin-firma-cliente: quita el recuadro de firma del cliente cuando está vacío.
// --sin-render: deja fuera las fotos "Render de instalación" y "Render con cotas".
// Las fotos se enderezan según su EXIF (el celular las guarda acostadas con la
// marca de giro, y jsPDF no la lee).
import { readFileSync, writeFileSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import * as nodeModule from 'node:module';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

process.env.TZ ??= 'America/Bogota';
type Resolver = (specifier: string, context: unknown) => unknown;
const { registerHooks } = nodeModule as unknown as {
  registerHooks?: (hooks: { resolve: (specifier: string, context: unknown, next: Resolver) => unknown }) => void;
};
registerHooks?.({
  resolve(specifier, context, next) {
    try {
      return next(specifier, context);
    } catch (e) {
      if (/^\.{1,2}\//.test(specifier) && !/\.[cm]?[jt]s$/.test(specifier)) return next(`${specifier}.ts`, context);
      throw e;
    }
  },
});

const { createClient } = await import('@supabase/supabase-js');
const { findSchema } = await import('../src/lib/visit-schemas');
const { armarActa } = await import('../src/lib/pdf/acta-builders');
const { ActaCanvas, PdfAssets } = await import('../src/lib/pdf/acta-canvas');
const { layoutActa } = await import('../src/lib/pdf/acta-layout');

const args = process.argv.slice(2);
const sinRender = args.includes('--sin-render');
const sinFirmaCliente = args.includes('--sin-firma-cliente');
const [visitId, salida] = args.filter((a) => !a.startsWith('--'));
const { default: sharp } = await import('sharp');
const db = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, (process.env.SUPABASE_SERVICE_ROLE_KEY ?? process.env.SUPABASE_SERVICE_KEY)!);
const { data: v, error } = await db.from('field_visits').select('*').eq('id', visitId).single();
if (error || !v) throw new Error('Visita no encontrada');
const { data: filas } = await db.from('field_visit_photos').select('*').eq('visit_id', visitId);
const fotos = [];
for (const f of filas ?? []) {
  if (sinRender && (f.description ?? '').startsWith('Render')) continue;
  const { data } = await db.storage.from('visit-photos').download(f.storage_path);
  let bytes: Uint8Array | null = data ? new Uint8Array(await data.arrayBuffer()) : null;
  if (bytes) {
    const m = await sharp(bytes).metadata();
    if ((m.orientation ?? 1) > 1) bytes = new Uint8Array(await sharp(bytes).rotate().jpeg({ quality: 85 }).toBuffer());
  }
  fotos.push({ titulo: f.description ?? '', comentario: null, bytes });
}
const doc = armarActa(v, fotos, { schema: findSchema(v.visit_type) });
if (!doc) throw new Error('No se pudo armar el acta');
if (sinFirmaCliente) {
  const quitar = (b: { tipo: string; items?: { role: string; image: unknown }[] }) => {
    if (b.tipo === 'signatures' && b.items) b.items = b.items.filter((i) => !(i.role.startsWith('Cliente') && !i.image));
  };
  for (const b of (doc as unknown as { bloques: { tipo: string }[] }).bloques ?? []) quitar(b);
}
const pdfDir = fileURLToPath(new URL('../public/pdf/', import.meta.url));
const assets = await PdfAssets.load(async (p: string) => new Uint8Array(await readFile(join(pdfDir, p))));
const c = new ActaCanvas(assets, { compress: true });
const faltan = layoutActa(c, doc);
writeFileSync(salida, c.save({ title: doc.tituloPdf }));
console.log(`PDF: ${salida} (fotos sin pintar: ${faltan})`);
void readFileSync;
