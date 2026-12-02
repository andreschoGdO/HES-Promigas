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
    <div style={{ marginBottom: 14, padding: 12, background: 'var(--bg-elevated)', border: '1px solid var(--border)', borderRadius: 10, fontSize: '0.85rem' }}>
      <button type="button" className="primary-btn" onClick={medir} disabled={estado === 'midiendo'}
        style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
        {estado === 'midiendo' ? <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} /> : <Wifi size={16} />}
        {estado === 'midiendo' ? 'Midiendo… (unos 15 s)' : 'Medir internet desde este celular'}
      </button>
      <p style={{ margin: '8px 0 0', color: 'var(--text-secondary)' }}>
        Usa los datos móviles del celular, con el wifi apagado, en el lugar donde irán los equipos. Gasta unos 6 MB. Llena
        bajada, subida, latencia y hora. El operador y la intensidad en dBm se digitan: el navegador no puede leerlos.
      </p>
      {ultimo && (
        <p style={{ margin: '6px 0 0', fontWeight: 600, color: 'var(--text-primary)' }}>
          Bajada {fmt(ultimo.bajadaMbps, 'Mbps')} · Subida {fmt(ultimo.subidaMbps, 'Mbps')} · Latencia {fmt(ultimo.latenciaMs, 'ms')}
        </p>
      )}
      {estado === 'error' && (
        <p style={{ margin: '6px 0 0', color: 'var(--error)' }}>No se pudo completar la medición. Revisa la conexión e intenta de nuevo.</p>
      )}
    </div>
  );
}
