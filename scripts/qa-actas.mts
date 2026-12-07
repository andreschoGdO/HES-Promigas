// QA de actas: arma el PDF de cada visita real (solo lectura) y revisa datos y fotos.
//   node --no-warnings --env-file=.env.local scripts/qa-actas.mts <carpeta de salida>
// Escribe en la carpeta un PDF por acta y resultados.json. No modifica la base.
import { mkdirSync, writeFileSync } from 'node:fs';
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
const { faltantesParaCompletar } = await import('../src/lib/visit-validation');

const salida = process.argv[2];
mkdirSync(salida, { recursive: true });
const db = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, (process.env.SUPABASE_SERVICE_ROLE_KEY ?? process.env.SUPABASE_SERVICE_KEY)!);
const pdfDir = fileURLToPath(new URL('../public/pdf/', import.meta.url));
const assets = await PdfAssets.load(async (p: string) => new Uint8Array(await readFile(join(pdfDir, p))));

const { data: visitas, error } = await db.from('field_visits').select('*').order('visit_date');
if (error || !visitas) throw new Error(error?.message ?? 'sin visitas');

const resultados = [];
for (const v of visitas) {
  const r: Record<string, unknown> = { id: v.id, tipo: v.visit_type, casa: v.casa, fecha: v.visit_date, estado: v.status, tecnico: v.technician_name };
  try {
    const schema = findSchema(v.visit_type);
    r.esquema = Boolean(schema);
    const fd = (v.form_data ?? {}) as Record<string, unknown>;
    // Obligatorios del esquema sin diligenciar.
    const vacio = (x: unknown) => x === undefined || x === null || (typeof x === 'string' && x.trim() === '') || (Array.isArray(x) && x.length === 0);
    r.obligatorios_vacios = (schema?.sections ?? []).flatMap((s) => s.fields).filter((f) => f.required && vacio(fd[f.key])).map((f) => f.key);
    // Lo que hoy impediría marcarla completada (misma regla que la web y el servidor).
    r.faltan_para_completar = schema ? faltantesParaCompletar(schema, v) : [];
    // Claves guardadas que el esquema ya no conoce.
    const conocidas = new Set((schema?.sections ?? []).flatMap((s) => s.fields).map((f) => f.key));
    r.claves_desconocidas = Object.keys(fd).filter((k) => !conocidas.has(k) && !vacio(fd[k]));
    // Fotos: fila en la tabla y objeto en el almacenamiento.
    const { data: filas } = await db.from('field_visit_photos').select('*').eq('visit_id', v.id);
    const fotos = [];
    const fotosSinArchivo: string[] = [];
    for (const f of filas ?? []) {
      const { data } = await db.storage.from('visit-photos').download(f.storage_path);
      if (!data) fotosSinArchivo.push(f.description ?? f.id);
      fotos.push({ titulo: f.description ?? '', comentario: null, bytes: data ? new Uint8Array(await data.arrayBuffer()) : null });
    }
    r.fotos = fotos.length;
    r.fotos_sin_archivo = fotosSinArchivo;
    r.fotos_sin_titulo = (filas ?? []).filter((f) => !(f.description ?? '').trim()).length;
    const categorias = schema?.photoCategories?.filter((c) => c !== 'Otro') ?? [];
    const tienen = new Set((filas ?? []).map((f) => (f.description ?? '').trim()));
    r.categorias_foto_faltantes = categorias.filter((c) => !tienen.has(c));

    const t0 = Date.now();
    const doc = armarActa(v, fotos, { schema });
    if (!doc) {
      r.error = 'armarActa devolvió null';
    } else {
      const c = new ActaCanvas(assets, { compress: true });
      r.fotos_sin_pintar = layoutActa(c, doc);
      const bytes = c.save({ title: doc.tituloPdf });
      r.paginas = c.page;
      r.kb = Math.round(bytes.length / 1024);
      r.ms = Date.now() - t0;
      writeFileSync(join(salida, `${v.visit_type}-${String(v.casa ?? 'sin-casa').replace(/[^\w-]+/g, '_')}-${v.id.slice(0, 8)}.pdf`), bytes);
    }
  } catch (e) {
    r.error = e instanceof Error ? `${e.name}: ${e.message}` : String(e);
  }
  resultados.push(r);
  process.stdout.write(r.error ? 'E' : '.');
}
writeFileSync(join(salida, 'resultados.json'), JSON.stringify(resultados, null, 2));
console.log(`\n${resultados.length} actas, ${resultados.filter((r) => r.error).length} con error`);
