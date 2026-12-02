import { randomBytes } from 'node:crypto';
import { NextResponse } from 'next/server';
import { requireUser } from '@/lib/api-auth';
import { MAX_BYTES_BAJADA, MAX_BYTES_SUBIDA } from '@/lib/prueba-internet';

// Prueba de internet móvil del acta de visita técnica. Solo usuarios con sesión
// (o el Bearer de la app), para que no sirva de descarga libre.
//   GET ?bytes=N  -> N bytes aleatorios (0 = latencia)
//   POST cuerpo   -> responde cuántos bytes llegaron (subida)

const SIN_CACHE = { 'Cache-Control': 'no-store, no-transform', 'Content-Encoding': 'identity' };

export async function GET(request: Request) {
  const auth = await requireUser(request);
  if ('response' in auth) return auth.response;
  const pedidos = Number(new URL(request.url).searchParams.get('bytes') ?? 0);
  const n = Number.isFinite(pedidos) ? Math.min(Math.max(0, Math.floor(pedidos)), MAX_BYTES_BAJADA) : 0;
  // Aleatorios para que ningún proxy los comprima y la medida sea real.
  return new Response(new Uint8Array(randomBytes(n)), {
    headers: { ...SIN_CACHE, 'Content-Type': 'application/octet-stream', 'Content-Length': String(n) },
  });
}

export async function POST(request: Request) {
  const auth = await requireUser(request);
  if ('response' in auth) return auth.response;
  const largo = Number(request.headers.get('content-length') ?? 0);
  if (largo > MAX_BYTES_SUBIDA) return NextResponse.json({ error: 'Cuerpo demasiado grande' }, { status: 413 });
  const buf = await request.arrayBuffer();
  if (buf.byteLength > MAX_BYTES_SUBIDA) return NextResponse.json({ error: 'Cuerpo demasiado grande' }, { status: 413 });
  return NextResponse.json({ bytes: buf.byteLength }, { headers: SIN_CACHE });
}
