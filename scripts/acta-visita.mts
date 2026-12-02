// Arma el PDF de una visita real leyendo la base (form_data y fotos), igual que la web.
//   node --env-file=.env.local scripts/acta-visita.mts <visit_id> <salida.pdf>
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

const [visitId, salida] = process.argv.slice(2);
const db = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, (process.env.SUPABASE_SERVICE_ROLE_KEY ?? process.env.SUPABASE_SERVICE_KEY)!);
const { data: v, error } = await db.from('field_visits').select('*').eq('id', visitId).single();
if (error || !v) throw new Error('Visita no encontrada');
const { data: filas } = await db.from('field_visit_photos').select('*').eq('visit_id', visitId);
const fotos = [];
for (const f of filas ?? []) {
  const { data } = await db.storage.from('visit-photos').download(f.storage_path);
  fotos.push({ titulo: f.description ?? '', comentario: null, bytes: data ? new Uint8Array(await data.arrayBuffer()) : null });
}
const doc = armarActa(v, fotos, { schema: findSchema(v.visit_type) });
if (!doc) throw new Error('No se pudo armar el acta');
const pdfDir = fileURLToPath(new URL('../public/pdf/', import.meta.url));
const assets = await PdfAssets.load(async (p: string) => new Uint8Array(await readFile(join(pdfDir, p))));
const c = new ActaCanvas(assets, { compress: true });
const faltan = layoutActa(c, doc);
writeFileSync(salida, c.save({ title: doc.tituloPdf }));
console.log(`PDF: ${salida} (fotos sin pintar: ${faltan})`);
void readFileSync;
