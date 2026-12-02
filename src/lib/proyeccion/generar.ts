// Solo servidor: prepara la foto, pide el plano a Claude y compone la imagen.
import sharp from 'sharp';
import Anthropic from '@anthropic-ai/sdk';
import { betaZodOutputFormat } from '@anthropic-ai/sdk/helpers/beta/zod';
import { MAX_LADO, MODELO, Plano, SISTEMA, SISTEMA_ANOTAR, costoUsd, svgLimpio, svgPlano } from './plano';

export interface FotoPreparada {
  buf: Buffer;
  ancho: number;
  alto: number;
}

/** Endereza, reduce a MAX_LADO sin agrandar y pasa a JPEG: así la ve Claude y así se dibuja. */
export async function prepararFoto(original: Buffer): Promise<FotoPreparada> {
  const buf = await sharp(original)
    .rotate()
    .resize({ width: MAX_LADO, height: MAX_LADO, fit: 'inside', withoutEnlargement: true })
    .jpeg({ quality: 88 })
    .toBuffer();
  const meta = await sharp(buf).metadata();
  return { buf, ancho: meta.width ?? 0, alto: meta.height ?? 0 };
}

export class PlanoRechazado extends Error {}
export class PlanoIncompleto extends Error {}

export async function pedirPlano(
  foto: FotoPreparada,
  datos: unknown,
  ajuste?: string,
  anterior?: Plano,
  /** 'plano': ubica los equipos en la foto del sitio. 'anotar': localiza los equipos ya pintados en la foto realista. */
  modo: 'plano' | 'anotar' = 'plano',
): Promise<{ plano: Plano; costoUsd: number; segundos: number }> {
  const client = new Anthropic();
  const contenido: Anthropic.Beta.BetaContentBlockParam[] = [
    { type: 'image', source: { type: 'base64', media_type: 'image/jpeg', data: foto.buf.toString('base64') } },
    { type: 'text', text: `La foto mide ${foto.ancho} x ${foto.alto} px.\nDatos del acta:\n${JSON.stringify(datos, null, 2)}` },
  ];
  if (anterior) contenido.push({ type: 'text', text: `Plano anterior:\n${JSON.stringify(anterior)}` });
  contenido.push({
    type: 'text',
    text:
      modo === 'anotar'
        ? 'Anota los equipos y las acometidas de esta foto.'
        : ajuste?.trim()
          ? `Corrige el plano anterior según esta indicación del técnico: ${ajuste.trim()}`
          : 'Genera el plano.',
  });

  const t0 = Date.now();
  // Si el modelo rechaza la solicitud, el respaldo del servidor la reintenta con otro modelo en la misma llamada.
  const resp = await client.beta.messages.parse({
    model: MODELO,
    max_tokens: 16000,
    betas: ['server-side-fallback-2026-07-01'],
    fallbacks: 'default',
    thinking: { type: 'adaptive' },
    output_config: { effort: modo === 'anotar' ? 'medium' : 'high', format: betaZodOutputFormat(Plano) },
    system: modo === 'anotar' ? SISTEMA_ANOTAR : SISTEMA,
    messages: [{ role: 'user', content: contenido }],
  });
  if (resp.stop_reason === 'refusal') throw new PlanoRechazado(resp.stop_details?.explanation ?? 'Solicitud rechazada');
  if (resp.stop_reason === 'max_tokens' || !resp.parsed_output) throw new PlanoIncompleto('El plano llegó incompleto');
  return {
    plano: resp.parsed_output,
    costoUsd: costoUsd(resp.usage.input_tokens, resp.usage.output_tokens),
    segundos: Math.round((Date.now() - t0) / 100) / 10,
  };
}

export async function componer(foto: FotoPreparada, plano: Plano): Promise<Buffer> {
  return sharp(foto.buf)
    .composite([{ input: Buffer.from(svgPlano(plano, foto.ancho, foto.alto)), top: 0, left: 0 }])
    .png()
    .toBuffer();
}

/** Foto realista con nombres y medidas en los costados (estilo limpio). */
export async function componerLimpio(foto: FotoPreparada, plano: Plano): Promise<Buffer> {
  return sharp(foto.buf)
    .composite([{ input: Buffer.from(svgLimpio(plano, foto.ancho, foto.alto)), top: 0, left: 0 }])
    .png()
    .toBuffer();
}
