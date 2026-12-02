'use client';

import { useState } from 'react';
import { Wifi, Loader2 } from 'lucide-react';
import { correrPrueba, type ResultadoPrueba } from '@/lib/prueba-internet';

/** Botón de la sección "Señal móvil medida en sitio": mide bajada, subida y latencia
 *  contra nuestro servidor y entrega el resultado para llenar los campos. */
export default function PruebaInternet({ onResultado }: { onResultado: (r: ResultadoPrueba, hora: string) => void }) {
  const [estado, setEstado] = useState<'listo' | 'midiendo' | 'error'>('listo');
  const [ultimo, setUltimo] = useState<ResultadoPrueba | null>(null);

  const medir = async () => {
    setEstado('midiendo');
    try {
      const r = await correrPrueba();
      const ahora = new Date();
      const hora = `${String(ahora.getHours()).padStart(2, '0')}:${String(ahora.getMinutes()).padStart(2, '0')}`;
      setUltimo(r);
      onResultado(r, hora);
      setEstado(r.bajadaMbps === null && r.subidaMbps === null ? 'error' : 'listo');
    } catch {
      setEstado('error');
    }
  };

  const fmt = (n: number | null, u: string) => (n === null ? '—' : `${String(n).replace('.', ',')} ${u}`);

  return (
    <div className="mb-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
      <button
        type="button"
        onClick={medir}
        disabled={estado === 'midiendo'}
        className="inline-flex items-center gap-2 rounded-md bg-emerald-700 px-3 py-2 font-medium text-white disabled:opacity-60"
      >
        {estado === 'midiendo' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wifi className="h-4 w-4" />}
        {estado === 'midiendo' ? 'Midiendo… (unos 15 s)' : 'Medir internet desde este celular'}
      </button>
      <p className="mt-2 text-slate-600">
        Usa los datos móviles del celular, con el wifi apagado, en el lugar donde irán los equipos. Gasta unos 6 MB. Llena
        bajada, subida, latencia y hora. El operador y la intensidad en dBm se digitan: el navegador no puede leerlos.
      </p>
      {ultimo && (
        <p className="mt-1 font-medium text-slate-800">
          Bajada {fmt(ultimo.bajadaMbps, 'Mbps')} · Subida {fmt(ultimo.subidaMbps, 'Mbps')} · Latencia {fmt(ultimo.latenciaMs, 'ms')}
        </p>
      )}
      {estado === 'error' && <p className="mt-1 text-red-700">No se pudo completar la medición. Revisa la conexión e intenta de nuevo.</p>}
    </div>
  );
}
