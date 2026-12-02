// Prototipo: foto realista de la Casa 55 con los equipos instalados (Grok Imagine 2.0 en Higgsfield).
// Sube la foto del sitio y el plano de Claude como guía, y pide la edición. Se cobra (~US$0,08).
//   node --no-warnings --env-file=.env.local scripts/higgsfield/casa55-realista.ts <foto> <guia> <salida.jpg>
import fs from 'node:fs';
import { config, higgsfield, HiggsfieldError } from '@higgsfield/client/v2';

const API = 'https://api.higgsfield.ai';
const MODELO = 'xai/grok-imagine-image-2.0';

const PROMPT = `Photorealistic edit of the FIRST image (a real photo of an exterior red-brick wall in a garden).
Keep everything else in the photo exactly as it is: same framing, camera angle, lighting, plants, cactus, bench,
pots, glass door, trees and sky. Do not remove, move or restyle any existing object.

Use the SECOND image only as a placement guide: the blue box marks where the inverter goes and the green box marks
where the battery tower goes. Do not copy any boxes, labels, arrows, text, dashed lines or colored overlays.

Add, on the brick wall:
1. A white wall-mounted hybrid solar inverter (Deye SUN-15K style), about 53 cm wide and 70 cm tall, with a dark
   grey lower band and a small display, where the blue box is, its bottom edge about 1 m above the ground.
2. To its left, a floor-standing stack of 4 white rectangular lithium battery modules with a small control module
   on top, about 55 cm wide and 1 m tall, where the green box is, standing on the ground.
3. Grey metal electrical conduit: one vertical run coming down from the top of the wall (from the roof slab) into
   the top of the inverter, a short run between the batteries and the inverter, and one run leaving the inverter
   to the right along the wall towards the glass door.

Realistic scale, contact shadows, perspective and light matching the photo. Clean, professional installation.`;

async function subir(ruta: string, tipo: string, auth: string): Promise<string> {
  const r = await fetch(`${API}/files/generate-upload-url`, {
    method: 'POST',
    headers: { Authorization: auth, 'Content-Type': 'application/json' },
    body: JSON.stringify({ content_type: tipo }),
  });
  if (!r.ok) throw new Error(`No se pudo pedir la URL de subida (${r.status})`);
  const u = (await r.json()) as { public_url: string; upload_url: string; upload_headers?: Record<string, string> };
  // A la URL firmada no se le envían credenciales de Higgsfield, solo sus encabezados.
  const put = await fetch(u.upload_url, { method: 'PUT', headers: u.upload_headers ?? { 'Content-Type': tipo }, body: fs.readFileSync(ruta) });
  if (!put.ok) throw new Error(`No se pudo subir ${ruta} (${put.status})`);
  return u.public_url;
}

async function main(): Promise<number> {
  const [foto, guia, salida, promptArchivo] = process.argv.slice(2);
  const prompt = promptArchivo ? fs.readFileSync(promptArchivo, 'utf8') : PROMPT;
  if (!foto || !guia || !salida) {
    console.error('Uso: casa55-realista.ts <foto> <guia> <salida.jpg>');
    return 2;
  }
  if (!process.env.HF_CREDENTIALS) {
    console.error('Falta HF_CREDENTIALS en .env.local.');
    return 2;
  }
  const auth = `Key ${process.env.HF_CREDENTIALS}`;
  config({ credentials: process.env.HF_CREDENTIALS, maxPollTime: 15 * 60_000, pollInterval: 4_000 });

  const urls = [await subir(foto, foto.endsWith('.png') ? 'image/png' : 'image/jpeg', auth)];
  if (guia !== '-') urls.push(await subir(guia, 'image/png', auth));

  const inicio = Date.now();
  const result = await higgsfield.subscribe(MODELO, {
    input: { prompt, image_urls: urls, resolution: '2k', aspect_ratio: '3:4', quality: 'medium' },
    withPolling: true,
  });
  const estado: string = result.status;
  const url = result.images?.[0]?.url;
  if (estado !== 'completed' || !url) {
    console.error(`Sin imagen: estado "${estado}" (solicitud ${result.request_id}).`);
    return 1;
  }
  const img = await fetch(url);
  fs.writeFileSync(salida, Buffer.from(await img.arrayBuffer()));
  console.log(`Imagen lista en ${Math.round((Date.now() - inicio) / 1000)} s (solicitud ${result.request_id})`);
  console.log(url);
  return 0;
}

main()
  .then((c) => process.exit(c))
  .catch((e) => {
    console.error(e instanceof HiggsfieldError ? `Error de Higgsfield: ${e.name}: ${e.message}` : e instanceof Error ? e.message : e);
    process.exit(1);
  });
