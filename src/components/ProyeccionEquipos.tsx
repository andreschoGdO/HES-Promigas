'use client';

import { useState } from 'react';
import { Loader2, Sparkles, Save } from 'lucide-react';
import type { Plano } from '@/lib/proyeccion/plano';

interface FotoBase {
  id: string;
  description: string | null;
}

interface Realista {
  url?: string;
  anotaciones?: Plano;
  preview?: string;
  previewCotas?: string;
  error?: string;
}

interface Vista {
  plano: Plano;
  preview: string;
  realista?: Realista;
  costoUsd: number;
  segundos: number;
  ajuste?: string;
}

const CATEGORIA_BASE = 'Proyección ubicación de equipos';
const caja = { marginBottom: 14, padding: 12, background: 'var(--bg-elevated)', border: '1px solid var(--border)', borderRadius: 10, fontSize: '0.85rem' } as const;
const input = { width: '100%', padding: '8px 10px', border: '1px solid var(--border-strong)', borderRadius: 8, background: 'var(--bg-input)', fontSize: '0.85rem' } as const;

/** Genera con IA la proyección de inversor, baterías y rutas sobre una foto del sitio,
 *  muestra la vista previa y la guarda en el acta solo cuando el técnico la aprueba. */
export default function ProyeccionEquipos({ visitId, fotos, onGuardada }: {
  visitId: string;
  fotos: FotoBase[];
  onGuardada: (photo: unknown) => void;
}) {
  const candidatas = fotos.filter((f) => !(f.description ?? '').startsWith('Render'));
  const sugerida = candidatas.find((f) => f.description === CATEGORIA_BASE) ?? candidatas[0];
  const [photoId, setPhotoId] = useState(sugerida?.id ?? '');
  const [inversor, setInversor] = useState('');
  const [baterias, setBaterias] = useState('');
  const [ajuste, setAjuste] = useState('');
  const [vista, setVista] = useState<Vista | null>(null);
  const [estado, setEstado] = useState<'listo' | 'generando' | 'guardando'>('listo');
  const [error, setError] = useState<string | null>(null);

  if (candidatas.length === 0) {
    return <div style={caja}>Sube primero la foto “{CATEGORIA_BASE}” para generar la proyección de equipos.</div>;
  }

  const generar = async (conAjuste: boolean) => {
    setError(null);
    const cantidad = Number(baterias);
    if (!inversor.trim() || !Number.isInteger(cantidad) || cantidad < 0) {
      setError('Indica el modelo del inversor y la cantidad de baterías.');
      return;
    }
    setEstado('generando');
    try {
      const r = await fetch(`/api/visits/${visitId}/render`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          photoId: conAjuste && vista ? photoId : (photoId || sugerida?.id),
          equipos: { inversor_modelo: inversor.trim(), baterias_cantidad: cantidad },
          ...(conAjuste && vista ? { ajuste: ajuste.trim(), planoAnterior: vista.plano } : {}),
        }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error ?? `Error ${r.status}`);
      setVista({ ...j, ajuste: conAjuste ? ajuste.trim() : undefined });
      if (conAjuste) setAjuste('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo generar la proyección');
    } finally {
      setEstado('listo');
    }
  };

  const guardar = async () => {
    if (!vista) return;
    setError(null);
    setEstado('guardando');
    try {
      const r = await fetch(`/api/visits/${visitId}/render`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          photoId, guardar: true, plano: vista.plano, ajuste: vista.ajuste,
          ...(vista.realista?.url && vista.realista.anotaciones
            ? { realistaAprobada: { url: vista.realista.url, anotaciones: vista.realista.anotaciones } }
            : {}),
        }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error ?? `Error ${r.status}`);
      for (const p of (j.photos ?? [j.photo])) onGuardada(p);
      setVista(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo guardar');
    } finally {
      setEstado('listo');
    }
  };

  const ocupado = estado !== 'listo';
  return (
    <div style={caja}>
      <div style={{ fontWeight: 700, marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
        <Sparkles size={16} /> Proyección de equipos con IA
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 8 }}>
        <label>Foto base
          <select style={input} value={photoId} onChange={(e) => setPhotoId(e.target.value)} disabled={ocupado}>
            {candidatas.map((f) => <option key={f.id} value={f.id}>{f.description || 'Sin título'}</option>)}
          </select>
        </label>
        <label>Inversor (marca y modelo)
          <input style={input} value={inversor} onChange={(e) => setInversor(e.target.value)} placeholder="Deye SUN-15K-SG01HP3" disabled={ocupado} />
        </label>
        <label>Cantidad de baterías
          <input style={input} value={baterias} onChange={(e) => setBaterias(e.target.value)} inputMode="numeric" placeholder="4" disabled={ocupado} />
        </label>
      </div>
      <div style={{ marginTop: 10, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button type="button" className="primary-btn" onClick={() => generar(false)} disabled={ocupado}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
          {estado === 'generando' && !vista ? <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} /> : <Sparkles size={16} />}
          {estado === 'generando' && !vista ? 'Generando… (unos 3 minutos)' : vista ? 'Generar de nuevo' : 'Generar proyección'}
        </button>
      </div>
      <p style={{ margin: '8px 0 0', color: 'var(--text-secondary)' }}>
        La IA ubica los equipos y las rutas sobre la foto y marca lo que hay que evitar. No borra objetos de la foto.
        Genera el plano y una foto realista con nombres y medidas. Cada generación cuesta unos US$0,30.
      </p>
      {error && <p style={{ margin: '8px 0 0', color: 'var(--error)' }}>{error}</p>}

      {vista && (
        <div style={{ marginTop: 12 }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {vista.realista?.previewCotas && (
            <>
              <div style={{ fontWeight: 600, margin: '4px 0' }}>Foto realista con nombres y medidas</div>
              <img src={vista.realista.previewCotas} alt="Foto realista con nombres y medidas" style={{ width: '100%', borderRadius: 8, border: '1px solid var(--border)' }} />
              <div style={{ fontWeight: 600, margin: '10px 0 4px' }}>Plano de ubicación</div>
            </>
          )}
          {vista.realista?.error && (
            <p style={{ margin: '4px 0 8px', color: 'var(--error)' }}>No se pudo generar la foto realista: {vista.realista.error}. Se guardará solo el plano.</p>
          )}
          <img src={vista.preview} alt="Plano de ubicación de los equipos" style={{ width: '100%', borderRadius: 8, border: '1px solid var(--border)' }} />
          <p style={{ margin: '6px 0', color: 'var(--text-muted)' }}>
            {vista.segundos} s · US${vista.costoUsd.toFixed(2)} · escala ≈ {Math.round(vista.plano.escala_px_por_metro)} px/m ({vista.plano.referencia_escala})
          </p>
          {vista.plano.notas.length > 0 && (
            <ul style={{ margin: '6px 0 10px', paddingLeft: 18 }}>
              {vista.plano.notas.map((n, i) => <li key={i}>{n}</li>)}
            </ul>
          )}
          <label>Ajuste (opcional)
            <input style={input} value={ajuste} onChange={(e) => setAjuste(e.target.value)} disabled={ocupado}
              placeholder="Ej.: mueve las baterías a la izquierda, no lo pongas sobre el aire" />
          </label>
          <div style={{ marginTop: 8, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button type="button" className="secondary-btn" onClick={() => generar(true)} disabled={ocupado || !ajuste.trim()}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              {estado === 'generando' ? <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} /> : <Sparkles size={16} />}
              {estado === 'generando' ? 'Ajustando…' : 'Aplicar ajuste'}
            </button>
            <button type="button" className="primary-btn" onClick={guardar} disabled={ocupado}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              {estado === 'guardando' ? <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} /> : <Save size={16} />}
              Guardar en el acta
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
