'use client';

import { useEffect, useState, useMemo, useRef, useCallback, memo } from 'react';
import { createBrowserClient } from '@supabase/ssr';
import { ClipboardCheck, Hammer, Plus, Camera, Save, Trash2, ChevronRight, ChevronDown, FileDown, ArrowLeft, X, MapPin, FileText, History, AlertOctagon, Settings2, Wrench, Pencil, ImagePlus, Check, ExternalLink, PackageCheck, Eraser, NotebookPen, ShieldCheck, FileCheck2 } from 'lucide-react';
import { VISIT_SCHEMAS, findSchema, parseSignatureValue, type VisitType, type VisitTypeSchema, type VisitField, type SignatureValue } from '@/lib/visit-schemas';
import { generateVisitPDF, type VisitPDFData, type VisitPhoto } from '@/lib/visit-pdf';
import { bloquea, mensajeFaltantes, revisarParaCompletar } from '@/lib/visit-validation';
import ConstructionLog from '@/components/ConstructionLog';
import PruebaInternet from '@/components/PruebaInternet';
import ProyeccionEquipos from '@/components/ProyeccionEquipos';
import { compressImageIfNeeded } from '@/lib/image-compress';

const VISIT_ICONS: Record<VisitType, typeof FileText> = {
  previa: FileText,
  instalacion: Wrench,
  emergencia: AlertOctagon,
  normalizacion: Settings2,
  abastecimiento: PackageCheck,
  comisionamiento: FileCheck2,
  om: Hammer,
};

type Tab = VisitType | 'historial' | 'bitacora';

interface VisitListItem {
  id: string;
  visit_type: VisitType;
  casa: string | null;
  technician_name: string | null;
  contratista: string | null;
  visit_date: string;
  status: 'draft' | 'completed' | 'cancelled';
  notes: string | null;
  created_at: string;
  updated_at: string;
}

interface HouseRow { id: string; casa: string; location: string | null; }

const supa = () => createBrowserClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
);

/**
 * Comprime una imagen del teléfono a un tamaño razonable antes de subirla.
 * Las fotos de cámara modernas pesan 3-10 MB; comprimidas a 1920px JPEG 85%
 * quedan en ~300-600 KB sin pérdida visible. Esto hace los uploads en mobile
 * 10x más rápidos y evita que la app se sienta congelada.
 *
 * Si el archivo NO es imagen, o ya es <500 KB, lo devuelve tal cual.
 */
// Determina si un campo se renderiza ancho completo (textarea, radios con muchas opciones, etc.)
const isFullWidthField = (f: VisitField) => {
  if (f.type === 'textarea') return true;
  if (f.type === 'radio' && (f.options?.length ?? 0) > 3) return true;
  return false;
};

export default function VisitasPage() {
  const [tab, setTab] = useState<Tab>('historial');
  const [activeVisitId, setActiveVisitId] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string>('');

  useEffect(() => {
    supa().auth.getUser().then(({ data }) => {
      if (data.user?.email) setUserEmail(data.user.email);
    });
  }, []);

  return (
    <div style={{ maxWidth: 980, margin: '0 auto', paddingBottom: 60 }}>
      {/* HEADER */}
      <div style={{ marginBottom: 22 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <ClipboardCheck size={24} style={{ color: 'var(--accent-text)' }} />
          <h1 style={{ margin: 0 }}>Visitas en Campo</h1>
        </div>
        <p style={{ color: 'var(--text-secondary)', marginTop: 4, fontSize: '0.88rem' }}>
          Registra y consulta las actas de visitas técnicas. Optimizado para celular.
        </p>
      </div>

      {/* TABS — primary navigation */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 24 }}>
        {VISIT_SCHEMAS.map((s) => {
          const Icon = VISIT_ICONS[s.type];
          const active = tab === s.type;
          return (
            <button key={s.type}
              onClick={() => { setTab(s.type); setActiveVisitId(null); }}
              className={`chip ${active ? 'active' : ''}`}
              style={{ fontSize: '0.85rem', padding: '10px 14px', borderLeft: `4px solid ${s.color}`, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <Icon size={14} /> {s.shortLabel}
            </button>
          );
        })}
        <button
          onClick={() => { setTab('bitacora'); setActiveVisitId(null); }}
          className={`chip ${tab === 'bitacora' ? 'active' : ''}`}
          style={{ fontSize: '0.85rem', padding: '10px 14px', borderLeft: '4px solid #748FFA', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <NotebookPen size={14} /> Bitácora
        </button>
        <button
          onClick={() => { setTab('historial'); setActiveVisitId(null); }}
          className={`chip ${tab === 'historial' ? 'active' : ''}`}
          style={{ fontSize: '0.85rem', padding: '10px 14px', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <History size={14} /> Historial
        </button>
      </div>

      {tab !== 'historial' && tab !== 'bitacora' && (
        activeVisitId
          ? <VisitForm visitId={activeVisitId} schema={findSchema(tab)!} userEmail={userEmail} onBack={() => setActiveVisitId(null)} />
          : <VisitTypeView type={tab} userEmail={userEmail} onOpen={setActiveVisitId} />
      )}

      {tab === 'bitacora' && <ConstructionLog userEmail={userEmail} />}

      {tab === 'historial' && (
        activeVisitId
          ? <VisitForm visitId={activeVisitId} schema={findSchema('previa')!} userEmail={userEmail} onBack={() => setActiveVisitId(null)} loadOnMount />
          : <HistorialTable onOpen={(id) => setActiveVisitId(id)} />
      )}
    </div>
  );
}

/* ───────────────────── Vista por tipo ───────────────────── */
function VisitTypeView({ type, userEmail, onOpen }: { type: VisitType; userEmail: string; onOpen: (id: string) => void }) {
  const [items, setItems] = useState<VisitListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const schema = findSchema(type)!;

  const load = async () => {
    setLoading(true);
    const r = await fetch(`/api/visits?type=${type}&limit=20`);
    const j = await r.json();
    setItems(j.visits ?? []);
    setLoading(false);
  };
  useEffect(() => { load(); }, [type]);

  const createNew = async () => {
    setCreating(true);
    try {
      const r = await fetch('/api/visits', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ visit_type: type, technician_email: userEmail, status: 'draft' }),
      });
      const j = await r.json();
      if (j.visit?.id) onOpen(j.visit.id);
    } finally { setCreating(false); }
  };

  return (
    <>
      <div className="glass-panel" style={{ padding: 22, borderLeft: `4px solid ${schema.color}` }}>
        <h2 style={{ margin: 0, fontSize: '1.15rem' }}>{schema.label}</h2>
        <p style={{ margin: '6px 0 14px', color: 'var(--text-secondary)', fontSize: '0.88rem' }}>{schema.description}</p>
        <button onClick={createNew} disabled={creating} className="primary-btn"
          style={{ width: '100%', justifyContent: 'center', padding: '14px', fontSize: '0.95rem', fontWeight: 600 }}>
          <Plus size={18} /> {creating ? 'Creando…' : `Nueva ${schema.shortLabel.toLowerCase()}`}
        </button>
      </div>

      <div style={{ marginTop: 18, marginBottom: 8, fontSize: '0.78rem', color: 'var(--text-muted)', fontWeight: 600, letterSpacing: '0.04em', textTransform: 'uppercase' }}>
        Últimas {items.length} {schema.shortLabel.toLowerCase()}{items.length !== 1 ? 's' : ''}
      </div>
      {loading ? (
        <div className="glass-panel" style={{ textAlign: 'center', padding: 24, color: 'var(--text-muted)' }}>Cargando…</div>
      ) : items.length === 0 ? (
        <div className="alert-warning" style={{ fontSize: '0.85rem' }}>Aún no hay actas de este tipo.</div>
      ) : (
        items.map((it) => <VisitCard key={it.id} item={it} onClick={() => onOpen(it.id)} />)
      )}
    </>
  );
}

/* ───────────────────── Tabla del Historial ───────────────────── */
function HistorialTable({ onOpen }: { onOpen: (id: string) => void }) {
  const [items, setItems] = useState<VisitListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterType, setFilterType] = useState<VisitType | 'all'>('all');
  const [filterStatus, setFilterStatus] = useState<'all' | 'draft' | 'completed'>('all');
  const [filterCasa, setFilterCasa] = useState<string>('');
  const [filterFrom, setFilterFrom] = useState<string>('');
  const [filterTo, setFilterTo] = useState<string>('');
  const [filterContratista, setFilterContratista] = useState<string>('');
  const [filterTechnician, setFilterTechnician] = useState<string>('');
  const [zipBusy, setZipBusy] = useState(false);
  const [zipProgress, setZipProgress] = useState<{ done: number; total: number } | null>(null);

  // Solo cuenta la respuesta de la última petición: al escribir en los
  // filtros sale una por tecla y pueden llegar en desorden (el ZIP descarga
  // lo que quede en `items`).
  const loadSeq = useRef(0);
  const load = async () => {
    const seq = ++loadSeq.current;
    setLoading(true);
    const params = new URLSearchParams({ limit: '500' });
    if (filterType !== 'all') params.set('type', filterType);
    if (filterStatus !== 'all') params.set('status', filterStatus);
    if (filterCasa) params.set('casa', filterCasa);
    if (filterFrom) params.set('from', filterFrom);
    if (filterTo) params.set('to', filterTo);
    if (filterContratista) params.set('contratista', filterContratista);
    if (filterTechnician) params.set('technician', filterTechnician);
    const r = await fetch(`/api/visits?${params}`);
    const j = await r.json();
    if (seq !== loadSeq.current) return;
    setItems(j.visits ?? []);
    setLoading(false);
  };
  useEffect(() => { load(); }, [filterType, filterStatus, filterCasa, filterFrom, filterTo, filterContratista, filterTechnician]);

  const handleDownloadPDF = async (id: string) => {
    try {
      const r = await fetch(`/api/visits/${id}`);
      const j = await r.json();
      if (!r.ok) throw new Error(j.error ?? 'Error');
      await generateVisitPDF(j.visit as VisitPDFData, (j.photos ?? []) as VisitPhoto[]);
    } catch (e) {
      alert('Error generando PDF: ' + (e instanceof Error ? e.message : 'desconocido'));
    }
  };

  // Descarga masiva: empaqueta cada acta completada (de las filtradas) en su PDF
  // y junta todo en un .zip. JSZip se carga lazy (1ª vez ~50KB) para no inflar el bundle.
  const handleDownloadZip = async () => {
    const completed = items.filter((it) => it.status === 'completed');
    if (completed.length === 0) {
      alert('No hay actas completadas en los filtros actuales.');
      return;
    }
    if (!confirm(`Se generará un .zip con ${completed.length} acta(s) en PDF. Puede tardar 1-2 min. ¿Continuar?`)) return;

    setZipBusy(true);
    setZipProgress({ done: 0, total: completed.length });
    try {
      const { default: JSZip } = await import('jszip');
      const { buildVisitPDFBlob } = await import('@/lib/visit-pdf');
      const zip = new JSZip();
      let done = 0;
      for (const it of completed) {
        try {
          const r = await fetch(`/api/visits/${it.id}`);
          const j = await r.json();
          if (!r.ok) throw new Error(j.error ?? 'fetch fallo');
          const { blob, filename } = await buildVisitPDFBlob(j.visit as VisitPDFData, (j.photos ?? []) as VisitPhoto[]);
          zip.file(filename, blob);
        } catch (e) {
          console.error(`Acta ${it.id} fallida:`, e);
        }
        done++;
        setZipProgress({ done, total: completed.length });
      }
      const zipBlob = await zip.generateAsync({ type: 'blob' });
      const url = URL.createObjectURL(zipBlob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `actas-${new Date().toISOString().slice(0, 10)}.zip`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (e) {
      alert('Error generando ZIP: ' + (e instanceof Error ? e.message : 'desconocido'));
    } finally {
      setZipBusy(false);
      setZipProgress(null);
    }
  };

  const clearFilters = () => {
    setFilterType('all');
    setFilterStatus('all');
    setFilterCasa('');
    setFilterFrom('');
    setFilterTo('');
    setFilterContratista('');
    setFilterTechnician('');
  };
  const hasActiveFilters = filterType !== 'all' || filterStatus !== 'all' || filterCasa || filterFrom || filterTo || filterContratista || filterTechnician;
  const completedCount = items.filter((it) => it.status === 'completed').length;

  const handleDelete = async (item: VisitListItem) => {
    const label = `${findSchema(item.visit_type)?.shortLabel ?? item.visit_type}${item.casa ? ' · ' + item.casa : ''}`;
    if (!confirm(`¿Eliminar el acta "${label}" del ${item.visit_date}?\n\nEsto borra también todas sus fotos. NO se puede deshacer.`)) return;
    const r = await fetch(`/api/visits/${item.id}`, { method: 'DELETE' });
    if (r.ok) {
      setItems((prev) => prev.filter((v) => v.id !== item.id));
    } else {
      const j = await r.json().catch(() => ({}));
      alert('Error eliminando: ' + (j.error ?? 'desconocido'));
    }
  };

  return (
    <>
      {/* Filtros */}
      <div className="glass-panel" style={{ padding: 16, marginBottom: 16 }}>
        <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>Tipo</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
          <button className={`chip ${filterType === 'all' ? 'active' : ''}`} onClick={() => setFilterType('all')}>Todas</button>
          {VISIT_SCHEMAS.map((s) => {
            const Icon = VISIT_ICONS[s.type];
            return (
              <button key={s.type} className={`chip ${filterType === s.type ? 'active' : ''}`} onClick={() => setFilterType(s.type)} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <Icon size={12} /> {s.shortLabel}
              </button>
            );
          })}
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14, marginBottom: 14, alignItems: 'flex-end' }}>
          <div style={{ flex: '0 0 auto' }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 6 }}>Estado</div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <button className={`chip ${filterStatus === 'all' ? 'active' : ''}`} onClick={() => setFilterStatus('all')}>Todos</button>
              <button className={`chip ${filterStatus === 'draft' ? 'active' : ''}`} onClick={() => setFilterStatus('draft')}>Borradores</button>
              <button className={`chip ${filterStatus === 'completed' ? 'active' : ''}`} onClick={() => setFilterStatus('completed')}>Completadas</button>
            </div>
          </div>

          <div style={{ flex: '1 1 220px', minWidth: 220 }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 6 }}>Rango de fechas</div>
            <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
              <input type="date" value={filterFrom} max={filterTo || undefined} onChange={(e) => setFilterFrom(e.target.value)} style={{ flex: 1, minWidth: 0 }} />
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>→</span>
              <input type="date" value={filterTo} min={filterFrom || undefined} onChange={(e) => setFilterTo(e.target.value)} style={{ flex: 1, minWidth: 0 }} />
            </div>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10, marginBottom: 14 }}>
          <input type="text" placeholder="Buscar por casa…" value={filterCasa} onChange={(e) => setFilterCasa(e.target.value)} />
          <input type="text" placeholder="Contratista (empresa)…" value={filterContratista} onChange={(e) => setFilterContratista(e.target.value)} />
          <input type="text" placeholder="Quien llena el acta (técnico)…" value={filterTechnician} onChange={(e) => setFilterTechnician(e.target.value)} />
        </div>

        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
            {items.length} resultado{items.length === 1 ? '' : 's'} · {completedCount} completada{completedCount === 1 ? '' : 's'}
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {hasActiveFilters && (
              <button onClick={clearFilters} className="chip" style={{ fontSize: '0.78rem', padding: '6px 10px' }}>
                Limpiar filtros
              </button>
            )}
            <button
              onClick={handleDownloadZip}
              disabled={zipBusy || completedCount === 0}
              className="primary-btn"
              style={{ fontSize: '0.82rem', padding: '6px 14px', display: 'inline-flex', alignItems: 'center', gap: 6 }}
              title={completedCount === 0 ? 'No hay actas completadas en los filtros' : `Descargar ${completedCount} acta(s) completadas en .zip`}
            >
              <FileDown size={14} />
              {zipBusy && zipProgress
                ? `Generando… ${zipProgress.done}/${zipProgress.total}`
                : `Descargar ${completedCount} acta(s) en ZIP`}
            </button>
          </div>
        </div>
      </div>

      {/* Tabla en desktop / cards en móvil */}
      {loading ? (
        <div className="glass-panel" style={{ textAlign: 'center', padding: 24, color: 'var(--text-muted)' }}>Cargando…</div>
      ) : items.length === 0 ? (
        <div className="alert-warning" style={{ fontSize: '0.85rem' }}>Sin actas para los filtros actuales.</div>
      ) : (
        <>
          {/* Desktop: tabla */}
          <div className="glass-panel hist-desktop" style={{ padding: 0, overflow: 'hidden' }}>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', fontSize: '0.82rem' }}>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Tipo</th>
                    <th>Fecha</th>
                    <th>Casa</th>
                    <th>Realizado por</th>
                    <th>Estado</th>
                    <th style={{ width: 110, textAlign: 'right' }}>Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((it) => {
                    const schema = findSchema(it.visit_type)!;
                    const Icon = VISIT_ICONS[it.visit_type];
                    const shortId = it.id.slice(0, 8).toUpperCase();
                    const statusColor = it.status === 'completed' ? '#004526' : it.status === 'cancelled' ? '#86857E' : '#EC9B09';
                    const statusLabel = it.status === 'completed' ? 'Completada' : it.status === 'cancelled' ? 'Cancelada' : 'Borrador';
                    return (
                      <tr key={it.id} style={{ borderLeft: `3px solid ${schema.color}` }}>
                        <td style={{ fontFamily: 'var(--fuente-mono)', fontSize: '0.72rem', color: 'var(--text-muted)' }}>{shortId}</td>
                        <td>
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '0.8rem' }}>
                            <Icon size={14} style={{ color: schema.color }} /> {schema.shortLabel}
                          </span>
                        </td>
                        <td style={{ fontFamily: 'var(--fuente-mono)', fontSize: '0.78rem' }}>{it.visit_date}</td>
                        <td><strong>{it.casa ?? <em style={{ color: 'var(--text-muted)' }}>sin casa</em>}</strong></td>
                        <td style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{it.technician_name ?? '—'}</td>
                        <td>
                          <span style={{ padding: '2px 10px', borderRadius: 10, background: statusColor + '20', color: statusColor, fontSize: '0.7rem', fontWeight: 700 }}>{statusLabel}</span>
                        </td>
                        <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                          <button onClick={() => handleDownloadPDF(it.id)} title="Descargar PDF"
                            style={{ padding: 6, background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', borderRadius: 4 }}>
                            <FileDown size={16} />
                          </button>
                          <button onClick={() => onOpen(it.id)} title="Ver / Editar"
                            style={{ padding: 6, background: 'transparent', border: 'none', color: 'var(--accent-text)', cursor: 'pointer', borderRadius: 4 }}>
                            <Pencil size={16} />
                          </button>
                          <button onClick={(e) => { e.stopPropagation(); handleDelete(it); }} title="Eliminar"
                            style={{ padding: 6, background: 'transparent', border: 'none', color: '#B3261E', cursor: 'pointer', borderRadius: 4 }}>
                            <Trash2 size={16} />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Mobile: cards */}
          <div className="hist-mobile">
            {items.map((it) => <VisitCard key={it.id} item={it} onClick={() => onOpen(it.id)} />)}
          </div>
        </>
      )}
      <style jsx>{`
        .hist-desktop { display: block; }
        .hist-mobile { display: none; }
        @media (max-width: 768px) {
          .hist-desktop { display: none; }
          .hist-mobile { display: block; }
        }
      `}</style>
    </>
  );
}

/* ───────────── Card resumen (usado solo en mobile y en TypeView) ───────────── */
function VisitCard({ item, onClick }: { item: VisitListItem; onClick: () => void }) {
  const schema = findSchema(item.visit_type)!;
  const Icon = VISIT_ICONS[item.visit_type];
  const statusColor = item.status === 'completed' ? '#004526' : item.status === 'cancelled' ? '#86857E' : '#EC9B09';
  const statusLabel = item.status === 'completed' ? 'Completada' : item.status === 'cancelled' ? 'Cancelada' : 'Borrador';
  return (
    <button onClick={onClick} className="glass-panel"
      style={{ width: '100%', textAlign: 'left', padding: 14, marginTop: 10, cursor: 'pointer', border: 'none', display: 'flex', alignItems: 'center', gap: 12, borderLeft: `4px solid ${schema.color}` }}>
      <Icon size={22} style={{ color: schema.color, flexShrink: 0 }} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
          <strong style={{ fontSize: '0.95rem' }}>{schema.shortLabel}</strong>
          <span style={{ fontSize: '0.7rem', padding: '1px 8px', borderRadius: 10, background: statusColor + '20', color: statusColor, fontWeight: 700 }}>{statusLabel}</span>
        </div>
        <div style={{ marginTop: 4, fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
          {item.casa ?? <em style={{ color: 'var(--text-muted)' }}>(sin casa)</em>}{item.technician_name && <> · {item.technician_name}</>}
        </div>
        <div style={{ marginTop: 4, fontSize: '0.7rem', color: 'var(--text-muted)', fontFamily: 'var(--fuente-mono)' }}>
          {item.visit_date} · ID {item.id.slice(0, 8).toUpperCase()}
        </div>
      </div>
      <ChevronRight size={18} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
    </button>
  );
}

/* ───────────────────── Formulario de visita ───────────────────── */
interface VisitFull {
  id: string;
  visit_type: VisitType;
  house_id: string | null;
  casa: string | null;
  technician_name: string | null;
  technician_email: string | null;
  contratista: string | null;
  visit_date: string;
  visit_time: string | null;
  status: 'draft' | 'completed' | 'cancelled';
  form_data: Record<string, unknown>;
  notes: string | null;
  lat: number | null;
  lng: number | null;
}

interface Photo {
  id: string;
  storage_path: string;
  filename: string | null;
  description: string | null;
  url: string | null;
  uploaded_at: string;
}

function VisitForm({ visitId, schema: schemaProp, userEmail, onBack, loadOnMount }: {
  visitId: string;
  schema: VisitTypeSchema;
  userEmail: string;
  onBack: () => void;
  loadOnMount?: boolean;
}) {
  const [visit, setVisit] = useState<VisitFull | null>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [houses, setHouses] = useState<HouseRow[]>([]);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState<{ kind: 'success' | 'error' | 'info'; text: string } | null>(null);
  const [photoCategory, setPhotoCategory] = useState<string>('');
  const [customCategory, setCustomCategory] = useState<string>('');
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({});
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const galleryInputRef = useRef<HTMLInputElement>(null);

  const schema = visit ? findSchema(visit.visit_type) ?? schemaProp : schemaProp;

  // Re-inicializa al cambiar de visita: primera sección abierta, demás cerradas.
  // Importante resetear: las section keys son distintas entre tipos de visita, no deben filtrarse.
  useEffect(() => {
    if (!visit || !schema) return;
    const init: Record<string, boolean> = { __ident: true };
    schema.sections.forEach((s, i) => { init[s.title] = i === 0; });
    setOpenSections(init);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visit?.id, visit?.visit_type]);

  // Evita pedir el nombre del técnico dos veces: "Técnico que realiza la
  // visita" (arriba, siempre visible) y el nombre del firmante "técnico" de
  // la sección Firmas (que según la acta se llama "Técnico — Nombre" o,
  // en Abastecimiento, "Elaboró / Realizó verificación — Nombre") suelen
  // ser la misma persona. Este ref recuerda el último valor que SE
  // SINCRONIZÓ automáticamente — si el usuario edita ese campo a mano y ya
  // no coincide con lo sincronizado, se respeta esa edición y se deja de
  // sobreescribir.
  const TECH_NAME_ALIAS_KEYS = ['firma_tecnico_nombre', 'firma_elaboro_nombre'];
  const lastSyncedTechName = useRef<string>('');

  const load = async () => {
    const r = await fetch(`/api/visits/${visitId}`);
    const j = await r.json();
    const v = j.visit as VisitFull | null;
    if (v) {
      const techName = v.technician_name ?? '';
      let synced = '';
      for (const key of TECH_NAME_ALIAS_KEYS) {
        if (key in v.form_data || findSchema(v.visit_type)?.sections.some((s) => s.fields.some((f) => f.key === key))) {
          if (techName && !v.form_data[key]) v.form_data = { ...v.form_data, [key]: techName };
          synced = String(v.form_data[key] ?? '');
        }
      }
      lastSyncedTechName.current = synced;
    }
    setVisit(v);
    setPhotos(j.photos ?? []);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [visitId, loadOnMount]);

  useEffect(() => {
    supa().from('client_houses').select('id, casa, location').order('casa').then(({ data }) => {
      setHouses((data ?? []) as HouseRow[]);
    });
  }, []);

  // setField estable: identidad no cambia entre renders. IMPORTANTE: este hook
  // DEBE estar antes de cualquier early return — Rules of Hooks: el orden de
  // hooks debe ser consistente en cada render. Si visit es null al inicio y
  // luego se carga, mover esto debajo del early return causa React error #310
  // ("Rendered fewer hooks than expected") y la app crashea.
  const setField = useCallback((key: string, value: unknown) => {
    setVisit((v) => {
      if (!v) return v;
      const next = { ...v, form_data: { ...v.form_data, [key]: value } };
      // Instalación no muestra un campo "Fecha" genérico aparte (ver
      // identityFields más abajo) — "Fecha inicio de obra" hace las
      // veces de fecha oficial de la visita, usada en el PDF y en listados.
      if (v.visit_type === 'instalacion' && key === 'fecha_inicio_obra' && typeof value === 'string' && value) {
        next.visit_date = value;
      }
      return next;
    });
  }, []);

  if (!visit || !schema) {
    return <div className="glass-panel" style={{ textAlign: 'center', padding: 30, color: 'var(--text-muted)' }}>Cargando visita…</div>;
  }

  const save = async (finalize = false) => {
    if (!visit) return;
    if (finalize) {
      // Igual que la app: lo que falta o se contradice bloquea (el PDF diría
      // algo falso); lo dudoso se confirma.
      const r = revisarParaCompletar(schema, visit);
      if (bloquea(r)) {
        const partes = [
          r.faltan.length > 0 ? mensajeFaltantes(r.faltan) : '',
          ...r.errores,
          'Guarda como borrador y complétala cuando tengas los datos.',
        ].filter((x) => x !== '');
        setMsg({ kind: 'error', text: partes.join(' ') });
        return;
      }
      if (r.avisos.length > 0 && !confirm(`Antes de completar, revisa:\n\n• ${r.avisos.join('\n• ')}\n\n¿Completar de todas formas?`)) {
        return;
      }
    }
    setSaving(true); setMsg(null);
    try {
      // Comisionamiento: el resumen (conformes/no conformes/no aplica/%)
      // se recalcula solo a partir de los campos item_*_cumple — nadie
      // tiene que sumarlos a mano, ni se puede desincronizar del detalle.
      let formDataToSave = visit.form_data;
      if (visit.visit_type === 'comisionamiento') {
        // Total = puntos del formato según visit-schemas.ts (41 desde el
        // Excel de 2026-12-11) — no "los que ya se contestaron", así el %
        // refleja avance real aunque el acta todavía esté a medio llenar.
        const TOTAL_PUNTOS_COMISIONAMIENTO = (schema?.sections ?? [])
          .flatMap((sec) => sec.fields)
          .filter((f) => f.key.startsWith('item_') && f.key.endsWith('_cumple')).length;
        let conformes = 0, noConformes = 0, noAplica = 0;
        for (const [key, val] of Object.entries(visit.form_data)) {
          if (!key.startsWith('item_') || !key.endsWith('_cumple')) continue;
          if (val === 'Cumple') conformes++;
          else if (val === 'No cumple') noConformes++;
          else if (val === 'No aplica') noAplica++;
        }
        const pct = ((conformes / TOTAL_PUNTOS_COMISIONAMIENTO) * 100).toFixed(1);
        formDataToSave = {
          ...visit.form_data,
          resumen_total_puntos: String(TOTAL_PUNTOS_COMISIONAMIENTO),
          resumen_conformes: String(conformes),
          resumen_no_conformes: String(noConformes),
          resumen_no_aplica: String(noAplica),
          resumen_pct_cumplimiento: `${pct}%`,
        };
      }
      const r = await fetch(`/api/visits/${visitId}`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          casa: visit.casa, house_id: visit.house_id,
          technician_name: visit.technician_name, technician_email: visit.technician_email || userEmail,
          contratista: visit.contratista,
          visit_date: visit.visit_date, visit_time: visit.visit_time,
          form_data: formDataToSave, notes: visit.notes,
          lat: visit.lat, lng: visit.lng,
          status: finalize ? 'completed' : visit.status,
        }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error ?? 'Error');
      setVisit(j.visit);
      const linked = j.inventoryLink?.linked ?? [];
      const okMsg = finalize
        ? linked.length > 0
          ? `Acta completada · ${linked.length} equipo${linked.length === 1 ? '' : 's'} enlazado${linked.length === 1 ? '' : 's'} al inventario`
          : 'Acta marcada como completada'
        : 'Guardado';
      setMsg({ kind: 'success', text: okMsg });
    } catch (e) {
      setMsg({ kind: 'error', text: e instanceof Error ? e.message : 'Error al guardar' });
    } finally { setSaving(false); }
  };

  const clearFileInputs = () => {
    if (cameraInputRef.current) cameraInputRef.current.value = '';
    if (galleryInputRef.current) galleryInputRef.current.value = '';
  };

  const handlePhotoUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const catToUse = photoCategory === 'Otro' ? customCategory.trim() : photoCategory;
    if (!catToUse) {
      setMsg({ kind: 'error', text: 'Selecciona una categoría antes de subir la foto' });
      clearFileInputs();
      return;
    }
    setUploading(true); setMsg(null);
    let okCount = 0;
    let nullUrlCount = 0;
    try {
      for (const file of Array.from(files)) {
        // Comprimir antes de subir — fotos de cámara mobile son 3-10 MB,
        // comprimidas pesan ~500 KB y suben 10x más rápido.
        const { blob, filename } = await compressImageIfNeeded(file);
        const fd = new FormData();
        fd.append('file', blob, filename);
        fd.append('description', catToUse);
        fd.append('uploaded_by', userEmail || 'unknown');
        const r = await fetch(`/api/visits/${visitId}/photos`, { method: 'POST', body: fd });
        const j = await r.json();
        if (!r.ok) throw new Error(j.error ?? 'Error subiendo foto');
        if (!j.photo?.url) nullUrlCount++;
        setPhotos((prev) => [...prev, j.photo]);
        okCount++;
      }
      if (nullUrlCount > 0) {
        setMsg({ kind: 'error', text: `${okCount} foto${okCount !== 1 ? 's subidas' : ' subida'}, pero ${nullUrlCount} sin URL — revisa permisos del bucket "visit-photos" en Supabase Storage.` });
      } else {
        setMsg({ kind: 'success', text: `${okCount} foto${okCount !== 1 ? 's' : ''} subida${okCount !== 1 ? 's' : ''} como "${catToUse}"` });
      }
    } catch (e) {
      setMsg({ kind: 'error', text: e instanceof Error ? e.message : 'Error subiendo' });
    } finally {
      setUploading(false);
      clearFileInputs();
    }
  };

  const updatePhotoDescription = async (photoId: string, newDescription: string) => {
    const prevPhoto = photos.find((p) => p.id === photoId);
    if (prevPhoto?.description === newDescription) return;
    setPhotos((prev) => prev.map((p) => p.id === photoId ? { ...p, description: newDescription } : p));
    const { error } = await supa().from('field_visit_photos').update({ description: newDescription }).eq('id', photoId);
    if (error) {
      setPhotos((prev) => prev.map((p) => p.id === photoId ? { ...p, description: prevPhoto?.description ?? null } : p));
      setMsg({ kind: 'error', text: 'No se pudo guardar la descripción de la foto' });
    }
  };

  const deletePhoto = async (photoId: string) => {
    if (!confirm('¿Eliminar esta foto?')) return;
    const r = await fetch(`/api/visits/${visitId}/photos?photo_id=${photoId}`, { method: 'DELETE' });
    if (r.ok) setPhotos((prev) => prev.filter((p) => p.id !== photoId));
  };

  const deleteVisit = async () => {
    if (!confirm('¿Eliminar esta acta? NO se puede deshacer.')) return;
    const r = await fetch(`/api/visits/${visitId}`, { method: 'DELETE' });
    if (r.ok) onBack();
  };

  const captureGeo = () => {
    if (!navigator.geolocation) { setMsg({ kind: 'error', text: 'GPS no disponible' }); return; }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;
        const coordStr = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
        setVisit((v) => v ? {
          ...v,
          lat,
          lng,
          // Autocompleta el campo de form_data "coordenadas" si existe en el schema actual
          form_data: { ...v.form_data, coordenadas: coordStr },
        } : v);
        setMsg({ kind: 'success', text: `GPS guardado (${coordStr})` });
      },
      (err) => setMsg({ kind: 'error', text: `GPS error: ${err.message}` }),
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const downloadPDF = async () => {
    try { await generateVisitPDF(visit as unknown as VisitPDFData, photos as unknown as VisitPhoto[]); }
    catch (e) { setMsg({ kind: 'error', text: e instanceof Error ? e.message : 'Error generando PDF' }); }
  };

  const toggleSection = (title: string) => setOpenSections((s) => ({ ...s, [title]: !s[title] }));

  const statusColor = visit.status === 'completed' ? '#004526' : '#EC9B09';
  const statusLabel = visit.status === 'completed' ? 'Completada' : 'Borrador';

  // Campos de identificación de la visita (Casa, técnico, contratista, fecha,
  // hora, GPS). Para la mayoría de tipos se muestran en su propio panel fijo,
  // en un solo bloque (identityFields). Para "instalación" se fusionan dentro
  // de "I. Identificación de la instalación" (ver render más abajo) pero SIN
  // "Fecha"/"Hora" genéricas: esas quedarían redundantes con "Fecha inicio/
  // fin de obra" del schema, así que se omiten ahí (ver setField, que
  // sincroniza fecha_inicio_obra → visit.visit_date automáticamente).
  const casaField = (
    // Casa — texto libre para TODOS los tipos de acta.
    // Antes: Previa usaba texto libre y los demás tipos usaban un dropdown
    // de client_houses. Ahora todos son input de texto para que el técnico
    // pueda escribir libremente el nombre completo (ej: "Casa 108 - Reserva
    // de Pance") sin depender de que la casa esté cargada previamente.
    <FieldWrapper label="Casa" required>
      <input type="text"
        placeholder="Casa 108 - Reserva de Pance"
        value={visit.casa ?? ''}
        onChange={(e) => setVisit((v) => v ? { ...v, casa: e.target.value, house_id: null } : v)}
        style={{ minHeight: 44 }} />
    </FieldWrapper>
  );

  const technicianField = (
    <FieldWrapper label="Técnico que realiza la visita" required>
      <input type="text" value={visit.technician_name ?? ''}
        onChange={(e) => {
          const val = e.target.value;
          setVisit((v) => {
            if (!v) return v;
            const next = { ...v, technician_name: val };
            // Si el schema tiene un campo "Nombre" del firmante técnico
            // (sección Firmas — "Técnico — Nombre" o, en Abastecimiento,
            // "Elaboró / Realizó verificación — Nombre") y no se editó a
            // mano por separado, se mantiene igual a este campo — evita
            // pedir el mismo nombre dos veces para poder certificar.
            let formData = v.form_data;
            for (const key of TECH_NAME_ALIAS_KEYS) {
              if (String(v.form_data[key] ?? '') === lastSyncedTechName.current) {
                formData = { ...formData, [key]: val };
              }
            }
            next.form_data = formData;
            lastSyncedTechName.current = val;
            return next;
          });
        }}
        placeholder="Nombre completo (persona que firma el acta)" />
    </FieldWrapper>
  );

  const contratistaField = (
    <FieldWrapper label="Empresa contratista">
      <input type="text" value={visit.contratista ?? ''}
        onChange={(e) => setVisit((v) => v ? { ...v, contratista: e.target.value } : v)}
        placeholder="Ej. Energía Solar SAS (empresa que ejecuta)" />
    </FieldWrapper>
  );

  const fechaHoraFields = (
    <>
      <FieldWrapper label="Fecha">
        <input type="date" value={visit.visit_date}
          onChange={(e) => setVisit((v) => v ? { ...v, visit_date: e.target.value } : v)} />
      </FieldWrapper>

      <FieldWrapper label="Hora">
        <input type="time" value={visit.visit_time ?? ''}
          onChange={(e) => setVisit((v) => v ? { ...v, visit_time: e.target.value } : v)} />
      </FieldWrapper>
    </>
  );

  const gpsField = (
    <FieldWrapper label="Ubicación GPS" fullWidth>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button onClick={captureGeo} className="secondary-btn" type="button" style={{ flex: 1, minWidth: 200, justifyContent: 'center' }}>
          <MapPin size={14} /> {visit.lat && visit.lng ? `${visit.lat.toFixed(5)}, ${visit.lng.toFixed(5)}` : 'Capturar ubicación GPS'}
        </button>
        {visit.lat !== null && visit.lng !== null && (
          <a
            href={`https://www.google.com/maps?q=${visit.lat},${visit.lng}`}
            target="_blank"
            rel="noreferrer"
            className="primary-btn"
            style={{ justifyContent: 'center', textDecoration: 'none', padding: '8px 14px', display: 'inline-flex', alignItems: 'center', gap: 6 }}
          >
            <ExternalLink size={14} /> Abrir en Maps
          </a>
        )}
      </div>
    </FieldWrapper>
  );

  const identityFields = <>{casaField}{technicianField}{contratistaField}{fechaHoraFields}{gpsField}</>;

  const renderSchemaField = (f: VisitField) => (
    <FieldWrapper key={f.key} label={f.label} required={f.required} unit={f.unit} fullWidth={isFullWidthField(f)} help={f.help}>
      <FieldInput field={f} value={visit.form_data[f.key]} onChange={(v) => setField(f.key, v)} formData={visit.form_data} />
    </FieldWrapper>
  );

  return (
    <>
      {/* Volver — botón siempre visible arriba */}
      <button onClick={onBack} className="secondary-btn" style={{ marginBottom: 14, fontSize: '0.85rem', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
        <ArrowLeft size={14} /> Volver al listado
      </button>

      {/* Strip de identidad del acta */}
      <div className="glass-panel" style={{ padding: 16, borderLeft: `4px solid ${schema.color}`, marginBottom: 14 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          {(() => { const Icon = VISIT_ICONS[visit.visit_type]; return <Icon size={28} style={{ color: schema.color, flexShrink: 0 }} />; })()}
          <div style={{ flex: 1, minWidth: 0 }}>
            <h2 style={{ margin: 0, fontSize: '1.05rem' }}>{schema.label}</h2>
            <div style={{ marginTop: 4, display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontFamily: 'var(--fuente-mono)' }}>ID {visit.id.slice(0, 8).toUpperCase()}</span>
              <span style={{ fontSize: '0.72rem', padding: '2px 8px', borderRadius: 10, background: statusColor + '20', color: statusColor, fontWeight: 700 }}>{statusLabel}</span>
            </div>
          </div>
          <button onClick={downloadPDF} className="secondary-btn" style={{ fontSize: '0.82rem' }}>
            <FileDown size={14} /> PDF
          </button>
        </div>
      </div>

      {msg && (
        <div className={msg.kind === 'success' ? 'alert-success' : msg.kind === 'error' ? 'alert-error' : 'alert-warning'} style={{ fontSize: '0.85rem' }}>
          {msg.text}
        </div>
      )}

      {/* Identificación general (siempre visible, no colapsable).
          Para "instalación" estos campos se fusionan dentro de la sección
          "I. Identificación de la instalación" del schema (ver más abajo)
          en vez de mostrarse en un panel aparte. */}
      {visit.visit_type !== 'instalacion' && (
        <CollapsibleSection
          title="Identificación de la visita"
          open={openSections.__ident ?? true}
          onToggle={() => toggleSection('__ident')}>
          <FieldsGrid>
            {identityFields}
          </FieldsGrid>
        </CollapsibleSection>
      )}

      {/* Secciones del schema, colapsables */}
      {schema.sections.map((sec, idx) => {
        const isInstalacionIdent = visit.visit_type === 'instalacion' && idx === 0;
        return (
          <CollapsibleSection
            key={sec.title}
            title={sec.title}
            open={openSections[sec.title] ?? isInstalacionIdent}
            onToggle={() => toggleSection(sec.title)}>
            {sec.fields.some((f) => f.key === 'senal_bajada_mbps') && (
              <PruebaInternet
                onResultado={(r, hora) => {
                  if (r.bajadaMbps !== null) setField('senal_bajada_mbps', String(r.bajadaMbps));
                  if (r.subidaMbps !== null) setField('senal_subida_mbps', String(r.subidaMbps));
                  if (r.latenciaMs !== null) setField('senal_latencia_ms', String(r.latenciaMs));
                  setField('senal_hora', hora);
                }}
              />
            )}
            <FieldsGrid>
              {isInstalacionIdent ? (
                // Orden pensado para no repetir info: identificación → fechas
                // de obra → técnico → presencia cliente → ubicación.
                // "Fecha"/"Hora" genéricas se omiten aquí (ver fechaHoraFields)
                // porque quedan redundantes con "Fecha inicio/fin de obra".
                <>
                  {casaField}
                  {sec.fields.filter((f) => f.key === 'fecha_inicio_obra' || f.key === 'fecha_fin_obra').map(renderSchemaField)}
                  {technicianField}
                  {contratistaField}
                  {sec.fields.filter((f) => f.key === 'cliente_presente').map(renderSchemaField)}
                  {gpsField}
                </>
              ) : (
                sec.fields.map(renderSchemaField)
              )}
            </FieldsGrid>
          </CollapsibleSection>
        );
      })}

      {/* Fotos */}
      <CollapsibleSection title={`Registro fotográfico (${photos.length})`} open={openSections['__fotos'] ?? true} onToggle={() => toggleSection('__fotos')}>
        {visit.visit_type === 'previa' && (
          <ProyeccionEquipos
            visitId={visit.id}
            fotos={photos}
            onGuardada={(photo) => setPhotos((prev) => [...prev, photo as Photo])}
          />
        )}
        {/* Checklist visual de categorías esperadas */}
        {schema.photoCategories.filter((c) => c !== 'Otro').length > 0 && (() => {
          const covered = new Set(photos.map((p) => (p.description ?? '').trim()).filter(Boolean));
          const expected = schema.photoCategories.filter((c) => c !== 'Otro');
          const coveredCount = expected.filter((c) => covered.has(c)).length;
          return (
            <div style={{ marginBottom: 14, padding: 12, background: 'var(--bg-elevated)', borderRadius: 8, borderLeft: `3px solid ${coveredCount === expected.length ? '#004526' : '#EC9B09'}` }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 8, gap: 8, flexWrap: 'wrap' }}>
                <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--text-primary)' }}>Categorías esperadas</div>
                <div style={{ fontSize: '0.74rem', color: coveredCount === expected.length ? '#004526' : '#EC9B09', fontWeight: 600 }}>
                  {coveredCount} de {expected.length} cubiertas
                </div>
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                {expected.map((cat) => {
                  const has = covered.has(cat);
                  return (
                    <button key={cat} type="button" onClick={() => setPhotoCategory(cat)}
                      style={{
                        display: 'inline-flex', alignItems: 'center', gap: 4,
                        padding: '4px 10px',
                        borderRadius: 12,
                        fontSize: '0.72rem',
                        fontWeight: 500,
                        border: '1px solid ' + (photoCategory === cat ? '#0F94A0' : has ? '#00452640' : 'var(--border)'),
                        background: photoCategory === cat ? '#0F94A020' : has ? '#00452615' : 'var(--bg-surface)',
                        color: has ? '#004526' : 'var(--text-secondary)',
                        cursor: 'pointer',
                      }}>
                      {has && <Check size={11} />} {cat}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })()}

        <div style={{ marginBottom: 12 }}>
          <label className="input-label" style={{ fontSize: '0.78rem' }}>Categoría de la(s) próxima(s) foto(s)</label>
          <select value={photoCategory} onChange={(e) => setPhotoCategory(e.target.value)} style={{ marginBottom: 8 }}>
            <option value="">— Selecciona categoría —</option>
            {schema.photoCategories.map((cat) => <option key={cat} value={cat}>{cat}</option>)}
          </select>
          {photoCategory === 'Otro' && (
            <input type="text" placeholder="Describe la categoría" value={customCategory} onChange={(e) => setCustomCategory(e.target.value)} style={{ marginTop: 4 }} />
          )}
        </div>

        {/* Inputs ocultos: uno con `capture` para cámara, otro sin para galería */}
        <input ref={cameraInputRef} type="file" accept="image/*" capture="environment" multiple
          onChange={(e) => handlePhotoUpload(e.target.files)}
          style={{ display: 'none' }} />
        <input ref={galleryInputRef} type="file" accept="image/*" multiple
          onChange={(e) => handlePhotoUpload(e.target.files)}
          style={{ display: 'none' }} />

        <div style={{ display: 'flex', gap: 8 }}>
          <button onClick={() => cameraInputRef.current?.click()} disabled={uploading || !photoCategory}
            className="primary-btn" style={{ flex: 1, justifyContent: 'center', padding: '14px', fontSize: '0.9rem' }}>
            <Camera size={16} /> {uploading ? 'Subiendo…' : 'Tomar foto'}
          </button>
          <button onClick={() => galleryInputRef.current?.click()} disabled={uploading || !photoCategory}
            className="secondary-btn" style={{ flex: 1, justifyContent: 'center', padding: '14px', fontSize: '0.9rem' }}>
            <ImagePlus size={16} /> Galería
          </button>
        </div>

        {photos.length > 0 && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: 10, marginTop: 14 }}>
            {photos.map((p) => (
              <div key={p.id} style={{ border: '1px solid var(--border)', borderRadius: 10, overflow: 'hidden', background: 'var(--bg-elevated)' }}>
                <div style={{ position: 'relative', aspectRatio: '1/1' }}>
                  {p.url && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={p.url} alt={p.description ?? p.filename ?? ''}
                      loading="lazy" decoding="async"
                      style={{ width: '100%', height: '100%', objectFit: 'cover', cursor: 'pointer' }}
                      onClick={() => window.open(p.url ?? '', '_blank')} />
                  )}
                  <button onClick={() => deletePhoto(p.id)} title="Eliminar"
                    style={{ position: 'absolute', top: 4, right: 4, background: 'rgba(0,0,0,0.7)', color: 'white', border: 'none', borderRadius: '50%', width: 24, height: 24, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <X size={12} />
                  </button>
                </div>
                <PhotoDescriptionInput photo={p} onCommit={(val) => updatePhotoDescription(p.id, val)} />
              </div>
            ))}
          </div>
        )}
      </CollapsibleSection>

      {/* Botones de acción al final del formulario (no sticky para no montarse sobre el contenido) */}
      <div style={{ padding: '18px 0 4px', marginTop: 18, borderTop: '1px solid var(--border)' }}>
        {/* El aviso también aquí: quien pulsa "Marcar completada" está al final del formulario. */}
        {msg && msg.kind === 'error' && (
          <div className="alert-error" style={{ fontSize: '0.85rem', marginBottom: 10 }}>{msg.text}</div>
        )}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button onClick={onBack} className="secondary-btn" style={{ minWidth: 120, justifyContent: 'center', padding: '12px' }}>
            <ArrowLeft size={14} /> Volver
          </button>
          <button onClick={() => save(false)} disabled={saving} className="secondary-btn" style={{ flex: 1, minWidth: 140, justifyContent: 'center', padding: '12px' }}>
            <Save size={14} /> Guardar borrador
          </button>
          {visit.status !== 'completed' && (
            <button onClick={() => save(true)} disabled={saving} className="primary-btn" style={{ flex: 2, minWidth: 180, justifyContent: 'center', padding: '12px', fontWeight: 600 }}>
              Marcar completada
            </button>
          )}
        </div>
        <button onClick={deleteVisit} style={{ marginTop: 10, width: '100%', background: 'transparent', color: '#B3261E', border: '1px solid #B3261E40', borderRadius: 8, padding: 10, cursor: 'pointer', fontSize: '0.85rem' }}>
          <Trash2 size={14} style={{ verticalAlign: 'middle', marginRight: 4 }} /> Eliminar acta
        </button>
      </div>
    </>
  );
}

/* ───────────── Input de descripción de foto (local state + onBlur) ───────────── */
function PhotoDescriptionInput({ photo, onCommit }: { photo: Photo; onCommit: (val: string) => void }) {
  const [value, setValue] = useState(photo.description ?? '');
  useEffect(() => { setValue(photo.description ?? ''); }, [photo.id, photo.description]);
  return (
    <input type="text" value={value}
      onChange={(e) => setValue(e.target.value)}
      onBlur={() => onCommit(value.trim())}
      placeholder="Título / categoría"
      style={{ width: '100%', border: 'none', padding: '6px 8px', fontSize: '0.72rem', background: 'transparent', borderTop: '1px solid var(--border)' }} />
  );
}

/* ───────────── Componente sección colapsable ───────────── */
function CollapsibleSection({ title, open, onToggle, children }: {
  title: string; open: boolean; onToggle: () => void; children: React.ReactNode;
}) {
  return (
    <div className="glass-panel" style={{ padding: 0, marginBottom: 12, overflow: 'hidden' }}>
      <button onClick={onToggle}
        style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', border: 'none', background: 'transparent', cursor: 'pointer', color: 'var(--text-primary)', textAlign: 'left' }}>
        <span style={{ fontSize: '0.95rem', fontWeight: 600 }}>{title}</span>
        {open ? <ChevronDown size={18} style={{ color: 'var(--text-muted)' }} /> : <ChevronRight size={18} style={{ color: 'var(--text-muted)' }} />}
      </button>
      {open && (
        <div style={{ padding: '0 18px 18px', borderTop: '1px solid var(--border)' }}>
          <div style={{ paddingTop: 14 }}>{children}</div>
        </div>
      )}
    </div>
  );
}

/* ───────────── Grid 2 columnas para campos cortos ───────────── */
function FieldsGrid({ children }: { children: React.ReactNode }) {
  return (
    <div className="fields-grid">
      {children}
      <style jsx>{`
        .fields-grid {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 14px;
        }
        @media (max-width: 600px) {
          .fields-grid { grid-template-columns: 1fr; }
        }
      `}</style>
    </div>
  );
}

/* ───────────── Wrapper de un campo con label + help ───────────── */
function FieldWrapper({ label, required, unit, fullWidth, help, children }: {
  label: string; required?: boolean; unit?: string; fullWidth?: boolean; help?: string; children: React.ReactNode;
}) {
  return (
    <div style={{ gridColumn: fullWidth ? '1 / -1' : 'auto', display: 'flex', flexDirection: 'column' }}>
      <label className="input-label" style={{ fontSize: '0.78rem', fontWeight: 600, marginBottom: 6 }}>
        {label}{required && <span style={{ color: '#B3261E', marginLeft: 3 }}>*</span>}
        {unit && <span style={{ color: 'var(--text-muted)', fontWeight: 400 }}> ({unit})</span>}
      </label>
      {help && <p style={{ fontSize: '0.7rem', color: 'var(--text-muted)', margin: '0 0 6px', lineHeight: 1.4 }}>{help}</p>}
      {children}
    </div>
  );
}

/* ───────────── Firma certificada ─────────────
 * Canvas de tamaño lógico fijo (600×200) escalado por CSS al ancho de la
 * columna; funciona con mouse, dedo y lápiz (Pointer Events). Al certificar
 * se captura GPS + fecha/hora y el trazo queda guardado como SignatureValue
 * (ver visit-schemas.ts) — el PDF inserta el PNG con doc.addImage y agrega
 * el sello (nombre + fecha/hora + GPS) debajo. Formato viejo (string plano)
 * se sigue mostrando sin sello, ver parseSignatureValue. */
const SIG_W = 600;
const SIG_H = 200;

function SignaturePad({ value, onChange, nombre, nameFieldLabel }: { value: unknown; onChange: (v: unknown) => void; nombre?: string; nameFieldLabel?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);
  // Último PNG ya pintado en el canvas: evita re-dibujar (y borrar el trazo
  // en curso) cuando el value que vuelve del padre es el que acabamos de emitir.
  const painted = useRef('');
  const [hasInk, setHasInk] = useState(false);
  const [certifyError, setCertifyError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const parsed = parseSignatureValue(value);
  const locked = parsed.kind !== 'empty';
  const png = parsed.kind === 'certified' ? parsed.value.png : parsed.kind === 'legacy' ? parsed.png : '';

  useEffect(() => {
    const c = canvasRef.current;
    const ctx = c?.getContext('2d');
    if (!c || !ctx || png === painted.current) return;
    ctx.clearRect(0, 0, SIG_W, SIG_H);
    if (png) {
      const img = new Image();
      img.onload = () => ctx.drawImage(img, 0, 0, SIG_W, SIG_H);
      img.src = png;
    }
    painted.current = png;
  }, [png]);

  const pos = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const c = canvasRef.current!;
    const r = c.getBoundingClientRect();
    return { x: ((e.clientX - r.left) * SIG_W) / r.width, y: ((e.clientY - r.top) * SIG_H) / r.height };
  };

  const start = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (locked) return;
    const ctx = canvasRef.current?.getContext('2d');
    if (!ctx) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drawing.current = true;
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = '#152C2E';
    const { x, y } = pos(e);
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + 0.01, y); // un toque suelto deja un punto
    ctx.stroke();
    setHasInk(true);
  };
  const move = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!drawing.current || locked) return;
    const ctx = canvasRef.current?.getContext('2d');
    if (!ctx) return;
    const { x, y } = pos(e);
    ctx.lineTo(x, y);
    ctx.stroke();
  };
  const end = () => { drawing.current = false; };

  const clearCanvas = () => {
    canvasRef.current?.getContext('2d')?.clearRect(0, 0, SIG_W, SIG_H);
    painted.current = '';
    setHasInk(false);
  };

  const certificar = () => {
    setCertifyError(null);
    if (!hasInk) return;
    if (!nombre || !nombre.trim()) {
      setCertifyError(`Escribe el nombre en "${nameFieldLabel ?? 'Nombre'}" antes de certificar`);
      return;
    }
    const pngNow = canvasRef.current!.toDataURL('image/png');
    // `done` evita certificar dos veces si el callback del navegador y el
    // timeout de seguridad de abajo disparan los dos (o en cualquier orden).
    let done = false;
    const finish = (lat: number | null, lng: number | null) => {
      if (done) return;
      done = true;
      const sv: SignatureValue = { png: pngNow, ts: new Date().toISOString(), lat, lng };
      painted.current = pngNow;
      setBusy(false);
      onChange(sv);
    };
    setBusy(true);
    if (!navigator.geolocation) { finish(null, null); return; }
    // Algunos navegadores (sobre todo móviles) NO cuentan el tiempo que el
    // permiso de ubicación queda esperando respuesta dentro del `timeout` de
    // getCurrentPosition — si el usuario deja el diálogo sin responder, el
    // callback de error puede no dispararse nunca y "Certificar" se queda
    // colgado en "Certificando…" para siempre. Este timeout manual garantiza
    // que la firma se certifica igual (sin ubicación) a los 8s como máximo.
    const safetyTimeout = setTimeout(() => finish(null, null), 8000);
    navigator.geolocation.getCurrentPosition(
      (p) => { clearTimeout(safetyTimeout); finish(p.coords.latitude, p.coords.longitude); },
      () => { clearTimeout(safetyTimeout); finish(null, null); }, // GPS negado/falló: certifica igual, sin ubicación
      { enableHighAccuracy: true, timeout: 7000 }
    );
  };

  const revocar = () => {
    if (!confirm('¿Revocar esta firma? Se borra el trazo y hay que volver a firmar y certificar.')) return;
    painted.current = '';
    setHasInk(false);
    setCertifyError(null);
    onChange('');
  };

  if (locked) {
    const cert = parsed.kind === 'certified' ? parsed.value : null;
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <img src={png} alt="Firma" style={{ width: '100%', maxWidth: SIG_W, background: '#fff', border: '1px solid var(--border-strong)', borderRadius: 8 }} />
        {cert ? (
          <div style={{ display: 'flex', gap: 8, alignItems: 'flex-start', background: 'rgba(0,69,38,0.08)', border: '1px solid rgba(0,69,38,0.3)', borderRadius: 8, padding: '8px 10px' }}>
            <ShieldCheck size={16} style={{ color: '#004526', flexShrink: 0, marginTop: 1 }} />
            <div style={{ fontSize: '0.72rem', lineHeight: 1.5 }}>
              <div style={{ fontWeight: 700 }}>Firma certificada</div>
              <div>{nombre || '—'}</div>
              <div>
                {cert.ts ? new Date(cert.ts).toLocaleDateString('es-CO', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'}
                {' · '}
                {cert.ts ? new Date(cert.ts).toLocaleTimeString('es-CO', { hour: '2-digit', minute: '2-digit' }) : ''}
              </div>
              {cert.lat !== null && cert.lng !== null ? (
                <div>
                  <MapPin size={10} style={{ display: 'inline', marginRight: 3, verticalAlign: -1 }} />
                  {cert.lat.toFixed(5)}, {cert.lng.toFixed(5)} ·{' '}
                  <a href={`https://www.google.com/maps?q=${cert.lat},${cert.lng}`} target="_blank" rel="noreferrer">Ver en mapa</a>
                </div>
              ) : (
                <div style={{ color: 'var(--text-muted)' }}>Ubicación no disponible</div>
              )}
            </div>
          </div>
        ) : (
          <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>
            Firma registrada antes de esta función — sin datos de certificación.
          </div>
        )}
        <button type="button" onClick={revocar} className="secondary-btn" style={{ fontSize: '0.75rem', padding: '4px 10px', alignSelf: 'flex-start', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          <Eraser size={12} /> Revocar y volver a firmar
        </button>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <canvas
        ref={canvasRef}
        width={SIG_W}
        height={SIG_H}
        onPointerDown={start}
        onPointerMove={move}
        onPointerUp={end}
        onPointerCancel={end}
        style={{ width: '100%', aspectRatio: `${SIG_W} / ${SIG_H}`, touchAction: 'none', cursor: 'crosshair', background: '#fff', border: '1px dashed var(--border-strong)', borderRadius: 8 }}
      />
      {certifyError && <span style={{ fontSize: '0.72rem', color: '#B3261E' }}>{certifyError}</span>}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, fontSize: '0.72rem', color: 'var(--text-muted)', flexWrap: 'wrap' }}>
        <span>{hasInk ? 'Firma lista — presiona Certificar' : 'Firma aquí con el dedo o el mouse'}</span>
        <div style={{ display: 'flex', gap: 6 }}>
          <button type="button" onClick={clearCanvas} disabled={!hasInk} className="secondary-btn" style={{ fontSize: '0.75rem', padding: '4px 10px', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
            <Eraser size={12} /> Borrar
          </button>
          <button type="button" onClick={certificar} disabled={!hasInk || busy} className="primary-btn" style={{ fontSize: '0.75rem', padding: '4px 10px', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
            <ShieldCheck size={12} /> {busy ? 'Certificando…' : 'Certificar firma'}
          </button>
        </div>
      </div>
    </div>
  );
}

/* ───────────── Render del input según tipo ───────────── */
function FieldInput({ field, value, onChange, formData }: {
  field: VisitField;
  value: unknown;
  onChange: (v: unknown) => void;
  formData?: Record<string, unknown>;
}) {
  const v = value ?? (field.type === 'checkbox' ? false : field.type === 'serial_list' ? [] : '');

  if (field.type === 'signature') {
    const nombre = field.nameKey && formData ? String(formData[field.nameKey] ?? '') : undefined;
    // Nombre del field hermano para el mensaje de error ("Técnico — Nombre",
    // etc.) — se deriva del label de la propia firma por convención
    // (firmaFields() siempre genera "<rol> — Firma" / "<rol> — Nombre").
    const nameFieldLabel = field.label.replace(/ — Firma$/, ' — Nombre');
    return <SignaturePad value={v} onChange={onChange} nombre={nombre} nameFieldLabel={nameFieldLabel} />;
  }

  // ─── serial_list: N inputs según qtyKey del form_data ───
  if (field.type === 'serial_list') {
    const rawQty = field.qtyKey && formData ? formData[field.qtyKey] : undefined;
    const qty = (() => {
      const n = Number(rawQty);
      if (Number.isFinite(n) && n > 0 && n <= 100) return Math.floor(n);
      return field.qtyFallback ?? 0;
    })();
    const arr: string[] = Array.isArray(v) ? v.map(String) : [];
    // Normalizar longitud: pad con '' si qty > arr.length, truncar si sobra
    const padded = qty > 0
      ? [...arr, ...Array(Math.max(0, qty - arr.length)).fill('')].slice(0, qty)
      : arr;
    if (qty === 0) {
      return (
        <div style={{ padding: '10px 12px', background: 'var(--bg-elevated)', border: '1px dashed var(--border-strong)', borderRadius: 8, fontSize: '0.82rem', color: 'var(--text-muted)' }}>
          Ingresá la cantidad en el campo <strong>&quot;{field.qtyKey}&quot;</strong> más arriba para habilitar los seriales.
        </div>
      );
    }
    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', gap: 8 }}>
        {padded.map((serial, i) => (
          <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', minWidth: 22, fontWeight: 600 }}>#{i + 1}</span>
            <input
              type="text"
              value={serial}
              onChange={(e) => {
                const next = [...padded];
                next[i] = e.target.value.trim();
                onChange(next);
              }}
              placeholder="Serial…"
              style={{ flex: 1, minHeight: 40, fontFamily: 'var(--fuente-mono)', fontSize: '0.82rem' }}
            />
          </div>
        ))}
      </div>
    );
  }

  if (field.type === 'textarea') {
    return <textarea value={String(v)} onChange={(e) => onChange(e.target.value)} placeholder={field.placeholder} rows={3} style={{ width: '100%' }} />;
  }
  // Soporte para "Otro" con texto libre: si options incluye "Otro" y el value
  // actual empieza con "Otro" (con o sin ": <texto>"), mostramos un input
  // adicional. Se guarda como "Otro: <texto>" — el dropdown muestra "Otro"
  // seleccionado y el input muestra el texto. Sin texto se guarda "Otro".
  const hasOtroOption = field.options?.includes('Otro');
  const valueStr = String(v);
  const isOtroSelected = hasOtroOption && (valueStr === 'Otro' || valueStr.startsWith('Otro: '));
  const otroText = valueStr.startsWith('Otro: ') ? valueStr.slice(6) : '';
  const selectValue = isOtroSelected ? 'Otro' : valueStr;

  if (field.type === 'select') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <select value={selectValue} onChange={(e) => onChange(e.target.value)}>
          <option value="">— Selecciona —</option>
          {field.options?.map((opt) => <option key={opt} value={opt}>{opt}</option>)}
        </select>
        {isOtroSelected && (
          <input
            type="text"
            value={otroText}
            onChange={(e) => onChange(e.target.value ? `Otro: ${e.target.value}` : 'Otro')}
            placeholder="Especifica cuál…"
            style={{ width: '100%', minHeight: 44 }}
          />
        )}
      </div>
    );
  }
  if (field.type === 'radio') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {field.options?.map((opt) => (
            <button key={opt} type="button" onClick={() => onChange(opt)}
              className={`chip ${(opt === 'Otro' ? isOtroSelected : v === opt) ? 'active' : ''}`}
              style={{ fontSize: '0.82rem', padding: '8px 14px' }}>
              {opt}
            </button>
          ))}
        </div>
        {isOtroSelected && (
          <input
            type="text"
            value={otroText}
            onChange={(e) => onChange(e.target.value ? `Otro: ${e.target.value}` : 'Otro')}
            placeholder="Especifica cuál…"
            style={{ width: '100%', minHeight: 44 }}
          />
        )}
      </div>
    );
  }
  if (field.type === 'checkbox') {
    return (
      <label style={{ display: 'flex', alignItems: 'center', gap: 10, cursor: 'pointer', padding: '8px 12px', background: v ? 'var(--accent)20' : 'var(--bg-elevated)', borderRadius: 8, border: `1px solid ${v ? 'var(--accent)' : 'var(--border)'}` }}>
        <input type="checkbox" checked={!!v} onChange={(e) => onChange(e.target.checked)} style={{ width: 20, height: 20, cursor: 'pointer' }} />
        <span style={{ fontSize: '0.85rem' }}>{v ? 'Sí' : 'Marcar como sí'}</span>
      </label>
    );
  }
  return (
    <input
      type={field.type === 'tel' || field.type === 'email' ? field.type : (field.type === 'number' ? 'text' : field.type)}
      inputMode={field.inputMode}
      value={String(v)}
      onChange={(e) => {
        if (field.type !== 'number') return onChange(e.target.value);
        const raw = e.target.value.replace(',', '.');
        if (raw === '') return onChange('');
        if (!/^-?\d*\.?\d*$/.test(raw)) return;
        onChange(raw);
      }}
      placeholder={field.placeholder}
      required={field.required}
      style={{ width: '100%', minHeight: 44 }}
    />
  );
}
