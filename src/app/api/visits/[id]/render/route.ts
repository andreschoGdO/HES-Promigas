import { NextResponse } from 'next/server';
import { z } from 'zod';
import { supabaseAdmin } from '@/lib/supabase-admin';
import { requireUser, isUuid } from '@/lib/api-auth';
import { checkVisitAccess } from '@/lib/api-access';
import {
  Equipos, Plano, PREFIJO_REALISTA, datosParaClaude, descripcionFoto, esUrlRealistaPermitida, promptRealista,
} from '@/lib/proyeccion/plano';

// sharp y los SDK se cargan dentro del handler: si una librería no carga en el servidor,
// la ruta responde un JSON con el motivo en vez de caerse al importar.
const cargarGenerador = () => import('@/lib/proyeccion/generar');
const cargarHiggsfield = () => import('@/lib/proyeccion/higgsfield');
const cargarSdk = () => import('@anthropic-ai/sdk').then((m) => m.default);

// Plano (~60 s) + foto realista (~70 s) + anotación (~25 s).
export const maxDuration = 300;

interface RouteContext {
  params: Promise<{ id: string }>;
}

const Realista = z.object({
  /** URL de la foto realista que devolvió la vista previa (CDN de Higgsfield). */
  url: z.string().url(),
  /** Equipos y acometidas localizados sobre la foto realista. */
  anotaciones: Plano,
});

const Body = z.object({
  photoId: z.string(),
  equipos: Equipos.optional(),
  ajuste: z.string().max(500).optional(),
  planoAnterior: Plano.optional(),
  /** false: solo el plano sobre la foto del sitio, sin foto realista. */
  realista: z.boolean().optional(),
  /** true: guarda en el acta lo aprobado en la vista previa, sin volver a llamar a los modelos. */
  guardar: z.boolean().optional(),
  plano: Plano.optional(),
  realistaAprobada: Realista.optional(),
});

const dataUrl = (png: Buffer) => `data:image/png;base64,${png.toString('base64')}`;

async function guardarFoto(visitId: string, imagen: Buffer, description: string, email: string | null) {
  // JPEG: las fotos realistas en PNG pesan unos 10 MB, demasiado para el acta y el PDF.
  const sharp = (await import('sharp')).default;
  const jpg = await sharp(imagen).jpeg({ quality: 88 }).toBuffer();
  const photoId = crypto.randomUUID();
  const storagePath = `visits/${visitId}/${photoId}.jpg`;
  const { error: upErr } = await supabaseAdmin.storage.from('visit-photos').upload(storagePath, jpg, { contentType: 'image/jpeg' });
  if (upErr) throw new Error(upErr.message);
  const { data: photo, error: dbErr } = await supabaseAdmin
    .from('field_visit_photos')
    .insert({ id: photoId, visit_id: visitId, storage_path: storagePath, filename: `${photoId}.jpg`, description, size_bytes: jpg.length, uploaded_by: email })
    .select('*')
    .single();
  if (dbErr) throw dbErr;
  const { data: signed } = await supabaseAdmin.storage.from('visit-photos').createSignedUrl(storagePath, 3600);
  return { ...photo, url: signed?.signedUrl ?? null };
}

/**
 * POST /api/visits/[id]/render
 * Proyección de equipos sobre una foto del sitio. Ver docs/proyeccion-equipos.md.
 *  1. Vista previa: { photoId, equipos, ajuste?, planoAnterior?, realista? } ->
 *     { plano, preview, realista?: { url, anotaciones, preview, previewCotas, error? }, costoUsd, segundos }.
 *     Claude ubica los equipos (plano); si hay HF_CREDENTIALS, Higgsfield pinta la foto realista con ese plano como
 *     guía y Claude anota nombres y medidas sobre ella. No guarda nada.
 *  2. Guardar: { photoId, guardar: true, plano, realistaAprobada?, ajuste? } -> { photos, photo, plano }.
 *     Con foto realista guarda "Render de instalación — …" (limpia) y "Render con cotas — …" (con nombres y medidas);
 *     sin ella guarda el plano como "Render con cotas — …". No llama a los modelos.
 * Errores: 400 cuerpo inválido, 401, 404 visita o foto, 409 rechazo del modelo, 422 faltan equipos, 429, 502, 503.
 */
export async function POST(request: Request, context: RouteContext) {
  try {
    const auth = await requireUser(request);
    if ('response' in auth) return auth.response;
    const { id: visitId } = await context.params;
    if (!isUuid(visitId)) return NextResponse.json({ error: 'id inválido' }, { status: 400 });
    const blocked = await checkVisitAccess(auth.user, visitId);
    if (blocked) return blocked;

    const parsed = Body.safeParse(await request.json().catch(() => null));
    if (!parsed.success) return NextResponse.json({ error: 'Cuerpo inválido', detalle: parsed.error.issues }, { status: 400 });
    const body = parsed.data;
    if (!isUuid(body.photoId)) return NextResponse.json({ error: 'photoId inválido' }, { status: 400 });

    const { data: visit } = await supabaseAdmin.from('field_visits').select('id, casa, form_data').eq('id', visitId).maybeSingle();
    if (!visit) return NextResponse.json({ error: 'Visita no encontrada' }, { status: 404 });
    const { data: foto } = await supabaseAdmin
      .from('field_visit_photos')
      .select('id, storage_path')
      .eq('id', body.photoId)
      .eq('visit_id', visitId)
      .maybeSingle();
    if (!foto) return NextResponse.json({ error: 'Foto no encontrada en esta visita' }, { status: 404 });

    const { prepararFoto, componer, componerLimpio, pedirPlano } = await cargarGenerador();
    const { data: blob, error: dlErr } = await supabaseAdmin.storage.from('visit-photos').download(foto.storage_path);
    if (dlErr || !blob) return NextResponse.json({ error: 'No se pudo leer la foto' }, { status: 404 });
    const preparada = await prepararFoto(Buffer.from(await blob.arrayBuffer()));
    const email = auth.user?.email ?? null;

    // Paso 2: guardar lo aprobado.
    if (body.guardar) {
      if (!body.plano) return NextResponse.json({ error: 'Falta el plano a guardar' }, { status: 400 });
      const photos = [];
      if (body.realistaAprobada) {
        if (!esUrlRealistaPermitida(body.realistaAprobada.url)) {
          return NextResponse.json({ error: 'La foto realista no viene de Higgsfield' }, { status: 400 });
        }
        const r = await fetch(body.realistaAprobada.url);
        if (!r.ok) return NextResponse.json({ error: 'La foto realista ya no está disponible; genérala de nuevo' }, { status: 404 });
        const realista = await prepararFoto(Buffer.from(await r.arrayBuffer()));
        const sufijo = descripcionFoto(body.ajuste).split(' — ')[1];
        photos.push(await guardarFoto(visitId, realista.buf, `${PREFIJO_REALISTA} — ${sufijo}`, email));
        photos.push(await guardarFoto(visitId, await componerLimpio(realista, body.realistaAprobada.anotaciones), `${descripcionFoto(body.ajuste)} (nombres y medidas)`, email));
      } else {
        photos.push(await guardarFoto(visitId, await componer(preparada, body.plano), descripcionFoto(body.ajuste), email));
      }
      return NextResponse.json({ photos, photo: photos[photos.length - 1], plano: body.plano });
    }

    // Paso 1: vista previa.
    if (!body.equipos) {
      return NextResponse.json(
        { error: 'Faltan los equipos para proyectar', campos: ['equipos.inversor_modelo', 'equipos.baterias_cantidad'] },
        { status: 422 },
      );
    }
    if (!process.env.ANTHROPIC_API_KEY) return NextResponse.json({ error: 'Falta configurar ANTHROPIC_API_KEY' }, { status: 503 });

    const t0 = Date.now();
    const datos = datosParaClaude((visit.form_data ?? {}) as Record<string, unknown>, visit.casa ?? null, body.equipos);
    const r = await pedirPlano(preparada, datos, body.ajuste, body.planoAnterior);
    const guia = await componer(preparada, r.plano);
    let costo = r.costoUsd;

    let realista: Record<string, unknown> | undefined;
    const hf = await cargarHiggsfield();
    if (body.realista !== false && hf.hayHiggsfield()) {
      try {
        const url = await hf.generarRealista(preparada.buf, guia, promptRealista(body.equipos, body.ajuste), hf.aspectoCercano(preparada.ancho, preparada.alto));
        costo += hf.COSTO_REALISTA_USD;
        const img = await fetch(url);
        const fotoRealista = await prepararFoto(Buffer.from(await img.arrayBuffer()));
        const a = await pedirPlano(fotoRealista, datos, undefined, undefined, 'anotar');
        costo += a.costoUsd;
        realista = {
          url,
          anotaciones: a.plano,
          preview: `data:image/jpeg;base64,${fotoRealista.buf.toString('base64')}`,
          previewCotas: dataUrl(await componerLimpio(fotoRealista, a.plano)),
        };
      } catch (e) {
        // La foto realista es un extra: si falla, se entrega el plano y se informa el motivo.
        realista = { error: e instanceof Error ? e.message : 'No se pudo generar la foto realista' };
      }
    }

    return NextResponse.json({
      plano: r.plano,
      preview: dataUrl(guia),
      ...(realista ? { realista } : {}),
      costoUsd: Math.round(costo * 1000) / 1000,
      segundos: Math.round((Date.now() - t0) / 100) / 10,
    });
  } catch (err) {
    const { PlanoIncompleto, PlanoRechazado } = await cargarGenerador().catch(() => ({ PlanoIncompleto: null, PlanoRechazado: null }));
    const Anthropic = await cargarSdk().catch(() => null);
    if (PlanoRechazado && err instanceof PlanoRechazado) return NextResponse.json({ error: 'El modelo rechazó la solicitud', detalle: err.message }, { status: 409 });
    if (PlanoIncompleto && err instanceof PlanoIncompleto) return NextResponse.json({ error: err.message }, { status: 502 });
    if (Anthropic && err instanceof Anthropic.RateLimitError) return NextResponse.json({ error: 'Límite de uso alcanzado; intenta en unos minutos' }, { status: 429 });
    if (Anthropic && err instanceof Anthropic.AuthenticationError) return NextResponse.json({ error: 'Clave de API inválida' }, { status: 503 });
    if (Anthropic && err instanceof Anthropic.APIError) return NextResponse.json({ error: `Error del modelo (${err.status})` }, { status: 502 });
    return NextResponse.json({ error: err instanceof Error ? err.message : 'Error' }, { status: 500 });
  }
}
