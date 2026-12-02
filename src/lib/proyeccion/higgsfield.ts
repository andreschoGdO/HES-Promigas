// Solo servidor: foto realista con el modelo de edición de Higgsfield (Grok Imagine 2.0).
// Credenciales en HF_CREDENTIALS ("key-id:key-secret"); nunca se envían al cliente.
import { config, higgsfield } from '@higgsfield/client/v2';

const API = 'https://api.higgsfield.ai';
export const MODELO_REALISTA = 'xai/grok-imagine-image-2.0';
/** Precio publicado por Higgsfield para 2k calidad media (2026-12). */
export const COSTO_REALISTA_USD = 0.08;

export class RealistaFallido extends Error {}

export function hayHiggsfield(): boolean {
  return Boolean(process.env.HF_CREDENTIALS);
}

function auth(): string {
  return `Key ${process.env.HF_CREDENTIALS}`;
}

/** Sube una imagen al almacenamiento temporal de Higgsfield y devuelve su URL pública. */
async function subir(datos: Buffer, tipo: 'image/jpeg' | 'image/png'): Promise<string> {
  const r = await fetch(`${API}/files/generate-upload-url`, {
    method: 'POST',
    headers: { Authorization: auth(), 'Content-Type': 'application/json' },
    body: JSON.stringify({ content_type: tipo }),
  });
  if (!r.ok) throw new RealistaFallido(`Higgsfield no entregó URL de subida (${r.status})`);
  const u = (await r.json()) as { public_url: string; upload_url: string; upload_headers?: Record<string, string> };
  // A la URL firmada solo van sus propios encabezados, nunca las credenciales.
  const put = await fetch(u.upload_url, { method: 'PUT', headers: u.upload_headers ?? { 'Content-Type': tipo }, body: new Uint8Array(datos) });
  if (!put.ok) throw new RealistaFallido(`No se pudo subir la imagen a Higgsfield (${put.status})`);
  return u.public_url;
}

/** Edita la foto del sitio con la guía de ubicación y devuelve la URL de la imagen realista. */
export async function generarRealista(foto: Buffer, guia: Buffer, prompt: string, aspecto: string): Promise<string> {
  config({ credentials: process.env.HF_CREDENTIALS, maxPollTime: 4 * 60_000, pollInterval: 3_000 });
  const urls = [await subir(foto, 'image/jpeg'), await subir(guia, 'image/png')];
  const result = await higgsfield.subscribe(MODELO_REALISTA, {
    input: { prompt, image_urls: urls, resolution: '2k', aspect_ratio: aspecto, quality: 'medium' },
    withPolling: true,
  });
  const url = result.images?.[0]?.url;
  if (result.status !== 'completed' || !url) {
    const motivo = result.status === 'nsfw' ? 'la moderación rechazó la imagen' : `estado ${result.status}`;
    throw new RealistaFallido(`Higgsfield no entregó la foto realista: ${motivo}`);
  }
  return url;
}

/** Relación de aspecto admitida por el modelo más cercana a la de la foto. */
export function aspectoCercano(ancho: number, alto: number): string {
  const opciones: [string, number][] = [['1:1', 1], ['3:4', 3 / 4], ['4:3', 4 / 3], ['2:3', 2 / 3], ['3:2', 3 / 2], ['9:16', 9 / 16], ['16:9', 16 / 9]];
  const r = ancho / alto;
  return opciones.reduce((a, b) => (Math.abs(b[1] - r) < Math.abs(a[1] - r) ? b : a))[0];
}
