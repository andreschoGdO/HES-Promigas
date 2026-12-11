/**
 * Armadores: convierten una visita en el `ActaDoc` que se dibuja.
 *
 * Aquí vive la redacción de cada acta (títulos, textos de contexto, reglas
 * del resultado), tomada de los PDF aprobados por el equipo de diseño. Los
 * datos, mediciones, fechas y nombres nunca se alteran: solo se les da
 * formato (mes en palabras, decimales con coma). Gemelo en la app:
 * `sunny_visitas/lib/pdf/acta_builders.dart` — cualquier cambio va en los dos.
 */

import { parseSignatureValue, type VisitField, type VisitTypeSchema } from '../visit-schemas';
import {
  ActaDoc,
  Annex,
  type Block,
  BulletsB,
  CalloutB,
  Cell,
  CellKind,
  ChartB,
  InfoB,
  InstitucionalB,
  KvB,
  KvItem,
  KvKind,
  LabelB,
  Marca,
  MetaCol,
  PageBreakB,
  ParaB,
  ParaStyle,
  PhotoItem,
  ResultRow,
  SectionB,
  SerialsB,
  SigItem,
  SignaturesB,
  StatItem,
  StatsB,
  TableB,
  ThemeRow,
  ThemesB,
  TimelineB,
  TimelineEntry,
  TimelinePhoto,
  Tono,
} from './acta-doc';
import {
  aDouble,
  capital,
  conPunto,
  conUnidad,
  coord5,
  coordenadas,
  entreFechas,
  fechaHoraLarga,
  fechaLarga,
  hora12,
  horaCampo,
  mesCorto,
  mismaFecha,
  numero,
  partesFecha,
  rangoFechas,
  txt,
  unir,
  vacio,
} from './acta-format';

/** Una foto del acta. `bytes == null`: no se pudo descargar. */
export interface ActaFoto {
  bytes: Uint8Array | null;
  /** Categoría elegida al tomar la foto. */
  titulo: string;
  comentario?: string | null;
}

/** Lo que el armador necesita de una visita (fila de `field_visits`). */
export interface ActaVisita {
  visit_type: string;
  casa: string | null;
  /** `AAAA-MM-DD`. */
  visit_date: string;
  technician_name: string | null;
  form_data: Record<string, unknown>;
  /** Notas libres (las visitas de O&M creadas desde el CRM solo traen esto). */
  notes?: string | null;
  lat: number | null;
  lng: number | null;
}

export const institucionalCliente =
  'Documento generado por Promigas S.A. E.S.P. · Suscripción Solar · Calle 66 No. 67-123, Barranquilla · ' +
  'NIT 890.105.526-3 · PBX (57-5) 3713444 · www.promigas.com';
export const institucionalInterna =
  'Documento interno · Sunny – Suscripción Solar · Promigas S.A. E.S.P. · Calle 66 No. 67-123, Barranquilla · ' +
  'NIT 890.105.526-3 · PBX (57-5) 3713444 · www.promigas.com';

const _notaRender =
  'Imagen ilustrativa generada con inteligencia artificial que muestra la ubicación propuesta de los equipos y ' +
  'sus distancias aproximadas. La ubicación definitiva se confirmará durante la instalación.';

/** "Casa 108 - Reserva de Pance" → [casa, conjunto]. */
export function partirCasa(s: string | null | undefined): [string, string] {
  const t = (s ?? '').trim();
  for (const sep of [' - ', ' – ', ' · ', ' — ']) {
    const i = t.indexOf(sep);
    if (i > 0) return [t.substring(0, i).trim(), t.substring(i + sep.length).trim()];
  }
  return [t, ''];
}

/** Bytes de un texto en base64; lanza si no es base64. */
function base64Decode(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

/** Momento de un texto ISO, en hora local; null si no se entiende. */
function _instante(iso: string | null | undefined): Date | null {
  if (iso === null || iso === undefined || iso.length === 0) return null;
  // Una fecha sola se toma como medianoche local (así la lee Dart).
  const soloFecha = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  const d = soloFecha ? new Date(parseInt(soloFecha[1], 10), parseInt(soloFecha[2], 10) - 1, parseInt(soloFecha[3], 10)) : new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** `AAAA-MM-DD` de un momento, en hora local. */
const _fechaIsoLocal = (d: Date): string =>
  `${String(d.getFullYear()).padStart(4, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

const _escapeRegExp = (s: string): string => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

const _allFields = (schema: VisitTypeSchema | null | undefined): VisitField[] => (schema?.sections ?? []).flatMap((s) => s.fields);

/**
 * Arma el documento de un acta. `schema` es el formato del catálogo: de ahí
 * salen los puntos de la puesta en marcha y los ítems del checklist.
 * Devuelve null si el tipo no se conoce.
 */
export function armarActa(visit: ActaVisita, fotos: ActaFoto[], { schema }: { schema?: VisitTypeSchema | null } = {}): ActaDoc | null {
  const doc = _armar(visit, fotos, schema ?? null);
  return doc === null ? null : _sinAnexoVacio(doc);
}

/** Sin fotos no hay anexo fotográfico: el índice no lo anuncia. */
function _sinAnexoVacio(doc: ActaDoc): ActaDoc {
  if (doc.anexo) return doc;
  const indice = doc.indice.filter((i) => !i.includes('Registro fotográfico'));
  return indice.length === doc.indice.length ? doc : { ...doc, indice };
}

function _armar(visit: ActaVisita, fotos: ActaFoto[], schema: VisitTypeSchema | null): ActaDoc | null {
  const a = new _Armador(visit, fotos);
  switch (visit.visit_type) {
    case 'previa':
      return a.previa();
    case 'instalacion':
      return a.instalacion();
    case 'emergencia':
      return a.emergencia();
    case 'comisionamiento':
      return a.comisionamiento(schema ?? null);
    case 'normalizacion':
      return a.normalizacion();
    case 'abastecimiento':
      return a.abastecimiento(schema ?? null);
    case 'om':
      return a.mantenimiento();
    default:
      return null;
  }
}

const _ninguno = /^(ningun[oa]s?|no aplica|n\/?a|-+)\.?$/i;

const _temas: Record<string, [string, string]> = {
  A: [
    'Funcionamiento con tu medidor y la red',
    'Que el servicio funcione correctamente con tu medidor y con la red del operador, sin enviar energía a la red ' +
      '(modo Zero Export) y tolerando las variaciones normales de tensión.',
  ],
  B: [
    'Baterías',
    'Que las baterías estén bien configuradas, cargadas y equilibradas entre sí, con su cableado bien conectado y ' +
      'protegido de la humedad, según las indicaciones del fabricante.',
  ],
  C: [
    'Respaldo cuando se va la energía de la red',
    'Que, si se interrumpe la red, el servicio pase a usar la batería sin afectar tus equipos y vuelva a la ' +
      'normalidad cuando la red regrese.',
  ],
  D: [
    'Capacidad frente al consumo de tu vivienda',
    'Que el tablero, el inversor y la batería soporten el consumo máximo de tu vivienda, incluyendo equipos de alto ' +
      'consumo como la plancha o el horno.',
  ],
  E: [
    'Cargador de vehículo eléctrico',
    'Que el cargador del vehículo eléctrico esté bien conectado y no sobrecargue la instalación de tu vivienda.',
  ],
  F: [
    'Puesta a tierra y seguridad eléctrica',
    'Que la instalación tenga una conexión a tierra adecuada, que protege a las personas y a los equipos ante ' +
      'fallas eléctricas.',
  ],
  G: [
    'Revisión con cámara térmica',
    'Que ninguna conexión ni equipo presente calentamiento anormal, revisado con una cámara térmica.',
  ],
  H: [
    'Verificaciones de seguridad y monitoreo',
    'Protecciones, desconexión de emergencia, rótulos de seguridad, monitoreo remoto, estado de los paneles y entrega ' +
      'de información al usuario.',
  ],
};

/** Tema extra del resumen de la puesta en marcha: la tabla "I. Pruebas de aislamiento". */
const _temaAislamiento: [string, string] = [
  'Aislamiento de los cables',
  'Que los cables no tengan fugas de corriente: se midió su aislamiento y su continuidad con un equipo de prueba.',
];

const _electro: [string, string][] = [
  ['elec_nevera', 'Nevera'],
  ['elec_lavadora', 'Lavadora'],
  ['elec_secadora', 'Secadora de ropa'],
  ['elec_aire', 'Aire acondicionado'],
  ['elec_ducha', 'Ducha eléctrica o calentador de agua'],
  ['elec_estufa', 'Estufa eléctrica o de inducción'],
  ['elec_horno', 'Horno eléctrico'],
  ['elec_microondas', 'Microondas'],
  ['elec_bomba', 'Bomba de agua (motobomba)'],
  ['elec_televisor', 'Televisor'],
  ['elec_computador', 'Computador'],
  ['elec_cargador_ve', 'Cargador de vehículo eléctrico'],
];

/** Electrodomésticos del acta de visita técnica: mismas claves de la instalación, más el
 *  congelador; el carro eléctrico va aparte, en "Carga del vehículo eléctrico". */
const _electroVisita: [string, string][] = [
  ['elec_nevera', 'Nevera'],
  ['elec_congelador', 'Congelador adicional'],
  ..._electro.filter(([key]) => key !== 'elec_nevera' && key !== 'elec_cargador_ve'),
];

/** Tipo de aire acondicionado como se escribe después de la cantidad ("Sí · 2 unidades · inverter"). */
const _tipoAire: Record<string, string> = { 'Fijo (convencional)': 'fijo', Inverter: 'inverter' };

const _esRender = (t: string): boolean => t.startsWith('Render de instalación') || t.startsWith('Render con cotas');
/** De la proyección de equipos el acta muestra solo la imagen con cotas; la foto realista limpia queda en la visita. */
const _esRenderSinCotas = (t: string): boolean => t.startsWith('Render de instalación');

const _oNull = (x: string): string | null => (x.length === 0 ? null : x);

function _enLetras(n: number, { fem = true }: { fem?: boolean } = {}): string {
  const f = ['cero', 'una', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve', 'diez'];
  if (n < 0 || n > 10) return `${n}`;
  return n === 1 && !fem ? 'un' : f[n];
}

function _mesAnterior(visitDate: string): [number, number, number] {
  const p = partesFecha(visitDate);
  if (p === null) {
    const n = new Date();
    const anio = n.getFullYear();
    const mes = n.getMonth() + 1;
    return mes === 1 ? [anio - 1, 12, 1] : [anio, mes - 1, 1];
  }
  return p[1] === 1 ? [p[0] - 1, 12, 1] : [p[0], p[1] - 1, 1];
}

class _Armador {
  readonly v: ActaVisita;
  readonly fotos: ActaFoto[];

  constructor(v: ActaVisita, fotos: ActaFoto[]) {
    this.v = v;
    this.fotos = fotos;
  }

  get d(): Record<string, unknown> {
    return this.v.form_data ?? {};
  }
  s(key: string): string {
    return txt(this.d[key]);
  }
  tiene(key: string): boolean {
    return !vacio(this.d[key]);
  }

  // ── piezas comunes ──

  kv(label: string, valor: string, { fem = false, sinDato }: { fem?: boolean; sinDato?: string } = {}): KvItem {
    if (valor.length === 0) return KvItem(label, sinDato ?? (fem ? 'No registrada' : 'No registrado'), { kind: KvKind.vacio });
    return KvItem(label, valor);
  }

  noAplica(label: string): KvItem {
    return KvItem(label, 'No aplica', { kind: KvKind.vacio });
  }

  /** Sí / No de un radio o casilla, como texto. */
  siNoTexto(label: string, key: string): KvItem {
    const raw = this.d[key];
    if (typeof raw === 'boolean') return KvItem(label, raw ? 'Sí' : 'No');
    return this.kv(label, this.s(key));
  }

  coords(label: string, c: [number, number] | null): KvItem {
    if (c === null) return KvItem(label, 'No registradas', { kind: KvKind.vacio });
    const t = `${coord5(c[0])}, ${coord5(c[1])}`;
    return KvItem(label, `${t} · Ver mapa`, { kind: KvKind.enlace, url: `https://maps.google.com/?q=${coord5(c[0])},${coord5(c[1])}` });
  }

  /** Coordenadas del acta: las del campo si existe, si no las del GPS de la visita. */
  get ubicacion(): [number, number] | null {
    const c = coordenadas(this.d['coordenadas']);
    if (c !== null) return c;
    const { lat, lng } = this.v;
    if (lat !== null && lat !== undefined && lng !== null && lng !== undefined) return [lat, lng];
    return null;
  }

  firma(rol: string, keyFirma: string, keyNombre: string): SigItem {
    const p = parseSignatureValue(this.d[keyFirma]);
    let png: Uint8Array | null = null;
    let nota: string | null = null;
    let dataUrl: string | null = null;
    if (p.kind === 'certified') {
      dataUrl = p.value.png;
      const t = _instante(p.value.ts);
      const { lat, lng } = p.value;
      const partes = [
        t !== null ? `Firma certificada el ${fechaHoraLarga(t)}` : 'Firma certificada',
        ...(lat !== null && lng !== null ? [`GPS ${coord5(lat)}, ${coord5(lng)}`] : []),
      ];
      nota = partes.join(' · ');
    } else if (p.kind === 'legacy') {
      dataUrl = p.png;
    }
    if (dataUrl !== null) {
      const coma = dataUrl.indexOf(',');
      try {
        png = base64Decode(dataUrl.substring(coma + 1));
      } catch {
        png = null;
      }
    }
    const nombre = this.s(keyNombre);
    return SigItem({ role: rol, name: nombre.length === 0 ? 'Sin nombre registrado' : nombre, note: nota, image: png });
  }

  anexo({
    chip,
    titulo,
    subtitulo,
    intro,
    titulos = {},
  }: {
    chip: string;
    titulo: string;
    subtitulo: string;
    intro?: string;
    titulos?: Record<string, string>;
  }): Annex | null {
    const fotos = this.fotos.filter((f) => !_esRenderSinCotas(f.titulo));
    if (fotos.length === 0) return null;
    let i = 0;
    return Annex({
      chip,
      titulo,
      subtitulo,
      intro,
      fotos: fotos.map((f) =>
        PhotoItem({
          anchoCompleto: _esRender(f.titulo),
          key: `foto${i++}`,
          bytes: f.bytes,
          title: Object.prototype.hasOwnProperty.call(titulos, f.titulo)
            ? titulos[f.titulo]
            : _esRender(f.titulo)
              ? 'Ubicación proyectada de los equipos'
              : f.titulo,
          comment: (f.comentario ?? '').trim().length > 0 ? f.comentario!.trim() : _esRender(f.titulo) ? _notaRender : null,
        }),
      ),
    });
  }

  // ───────────────────────── Visita técnica ─────────────────────────

  previa(): ActaDoc {
    const { v, d } = this;
    const s = (key: string) => this.s(key);
    const tiene = (key: string) => this.tiene(key);
    const kv = (label: string, valor: string, o: { fem?: boolean; sinDato?: string } = {}) => this.kv(label, valor, o);

    const [casa, conjuntoCasa] = partirCasa(v.casa);
    const conjunto = tiene('nombre_conjunto') ? s('nombre_conjunto') : conjuntoCasa;
    const fecha = fechaLarga(v.visit_date);
    const lugar = unir([conjunto, casa === conjunto ? '' : casa]);
    const viable = s('aprobado') !== 'No aprobado';
    const recomendacion = tiene('recomendaciones_instalacion') ? s('recomendaciones_instalacion') : s('accion_requerida');
    const accion = tiene('accion_requerida') ? s('accion_requerida') : s('recomendaciones_instalacion');

    // Consumo: Mes 6 es el más reciente.
    const consumos: (number | null)[] = [];
    for (let i = 1; i <= 6; i++) consumos.push(aDouble(d[`consumo_mes_${i}`]));
    const hayConsumo = consumos.some((x) => x !== null && x > 0);
    let [anio, mes] = partesFecha(s('fecha_ultima_factura')) ?? _mesAnterior(v.visit_date);
    const etiquetas: string[] = new Array<string>(6).fill('');
    for (let i = 5; i >= 0; i--) {
      etiquetas[i] = mesCorto(anio, mes);
      mes--;
      if (mes === 0) {
        mes = 12;
        anio--;
      }
    }
    const conDato = consumos.filter((x): x is number => x !== null && x > 0);
    const promedio = conDato.length === 0 ? 0 : conDato.reduce((a, b) => a + b) / conDato.length;

    // Mediciones: lo que no aplica según el tipo de conexión.
    const tipo = s('tipo_medidor');
    const fases = tipo === 'Monofásico' ? 1 : tipo === 'Bifásico' ? 2 : 3;
    const med = (label: string, key: string, unidad: string, desdeFases: number, { fem = false }: { fem?: boolean } = {}): KvItem =>
      fases < desdeFases ? this.noAplica(label) : kv(label, conUnidad(d[key], unidad), { fem });
    const notaFases =
      fases === 1
        ? 'Los campos que aparecen como «No aplica» corresponden a mediciones que no se realizan debido a que la ' +
          'vivienda cuenta con una conexión monofásica (una fase).'
        : fases === 2
          ? 'Los campos que aparecen como «No aplica» corresponden a mediciones que no se realizan debido a que la ' +
            'vivienda cuenta con una conexión bifásica (dos fases).'
          : null;

    // Señal móvil medida en sitio.
    const senales: KvItem[] = [];
    for (let i = 1; i <= 3; i++) {
      const dbm = aDouble(d[`senal_${i}_dbm`]);
      if (dbm === null || !tiene(`senal_${i}_operador`)) continue;
      const real = dbm > 0 ? -dbm : dbm;
      const calidad = real >= -85 ? 'excelente' : real >= -100 ? 'buena' : real >= -110 ? 'regular' : 'deficiente';
      senales.push(KvItem(unir([s(`senal_${i}_operador`), s(`senal_${i}_tecnologia`)]), `${numero(txt(real))} dBm · ${calidad}`));
    }
    const internet: KvItem[] = [];
    for (const [key, label, unidad] of [
      ['senal_bajada_mbps', 'Internet móvil: bajada', 'Mbps'],
      ['senal_subida_mbps', 'Internet móvil: subida', 'Mbps'],
      ['senal_latencia_ms', 'Internet móvil: latencia', 'ms'],
    ] as const) {
      if (aDouble(d[key]) !== null) internet.push(kv(label, conUnidad(d[key], unidad)));
    }
    const horaSenal = horaCampo(d['senal_hora']);

    const cubierta = s('tipo_cubierta') === 'Losa concreto' ? 'Losa de concreto' : s('tipo_cubierta');

    return ActaDoc({
      marca: Marca.cliente,
      chip: 'SUSCRIPCIÓN SOLAR · ACTA DE VISITA',
      titulo: 'Acta de visita técnica',
      bajada:
        'Este documento resume la visita técnica realizada en tu vivienda para verificar las condiciones ' +
        'necesarias para instalar el servicio de energía solar. ' +
        (viable
          ? 'Aquí encontrarás la información recopilada, los resultados de la revisión y las recomendaciones que ' +
            'debes tener en cuenta antes de la instalación.'
          : 'Aquí encontrarás la información recopilada, el resultado de la revisión y los motivos que lo sustentan.'),
      encabezado: 'SUSCRIPCIÓN SOLAR · ACTA DE VISITA TÉCNICA',
      pie: unir(['Suscripción Solar', 'Acta de visita técnica', conjunto, casa, fecha]),
      tituloPdf: unir(['Acta de visita técnica', conjunto, casa]),
      meta: [
        MetaCol('Cliente', s('quien_recibe_visita').length === 0 ? 'No registrado' : s('quien_recibe_visita'), s('rol_quien_recibe')),
        MetaCol('Fecha de la visita', fecha),
        MetaCol('Responsable de la visita', this._responsable),
      ],
      indice: [
        'Resultado de la evaluación técnica',
        'Información de tu vivienda y servicio de energía',
        'Condiciones del techo y espacio disponible para los equipos',
        'Revisión de las instalaciones eléctricas y mediciones',
        'Hallazgos y recomendaciones de la visita',
        'Confirmación de la visita y firmas',
        'Anexo: Registro fotográfico de la visita',
      ],
      resultado: [
        ResultRow({
          label: 'Resultado de la evaluación técnica',
          pill: viable ? 'VIABLE' : 'NO VIABLE',
          pillTono: viable ? Tono.teal : Tono.gris,
          text: viable
            ? 'La vivienda cumple con las condiciones técnicas necesarias para avanzar a la siguiente etapa del ' +
              'proceso de instalación del servicio de energía solar.'
            : tiene('motivo_no_aprobado')
              ? conPunto(s('motivo_no_aprobado'))
              : 'Por ahora la vivienda no cumple con las condiciones técnicas necesarias para instalar el ' +
                'servicio de energía solar.',
        }),
        ...(recomendacion.length > 0
          ? [ResultRow({ label: 'Recomendaciones antes de la instalación', text: conPunto(recomendacion), tono: Tono.naranja })]
          : []),
      ],
      bloques: [
        SectionB('02', 'Información de tu vivienda y servicio de energía'),
        LabelB('Datos de tu vivienda'),
        KvB([
          kv('Conjunto', conjunto),
          kv('Tipo de vivienda', s('tipo_vivienda')),
          kv('Dirección', s('direccion'), { fem: true }),
          kv('Estrato', s('estrato_socioeconomico')),
          kv('Ciudad', s('ciudad'), { fem: true }),
          this.coords('Coordenadas', this.ubicacion),
        ]),
        ...(hayConsumo
          ? [
              LabelB('Historial de consumo de energía'),
              ParaB(
                'Este historial muestra el consumo de energía registrado en tus facturas durante los últimos seis ' +
                  'meses y permite identificar tu consumo promedio mensual.',
                ParaStyle.contexto,
              ),
              ChartB({
                labels: etiquetas,
                values: consumos.map((x) => x ?? 0),
                promedio: numero(String(Math.round(promedio))),
                nota:
                  conDato.length === 6
                    ? 'Promedio de los últimos 6 meses'
                    : `Promedio de ${conDato.length} ${conDato.length === 1 ? 'mes' : 'meses'} con dato`,
              }),
            ]
          : []),
        LabelB('Datos de tu servicio de energía actual'),
        KvB([
          kv('Operador de red', s('operador_red')),
          kv('Número de contrato', s('numero_contrato_or')),
          kv('Número del medidor', s('numero_medidor')),
          kv('Tipo de medidor', tipo),
          kv('Capacidad del transformador', conUnidad(d['capacidad_transformador_kva'], 'kVA'), { fem: true }),
          kv('Nivel de tensión', conUnidad(d['nivel_tension_v'], 'V')),
        ]),
        ...this.electrodomesticos(_electroVisita),
        LabelB('Información proporcionada durante la visita'),
        KvB([kv('Vehículo eléctrico', s('vehiculo_electrico')), kv('Proyecta aumentar su consumo', s('proyectan_aumentar_consumos'))]),
        ...this.vehiculoElectrico(),
        SectionB('03', 'Condiciones del techo y espacio disponible para los equipos'),
        KvB([
          kv('Tipo de cubierta', cubierta),
          kv('Acceso a la cubierta', s('medio_acceso_cubierta')),
          kv('Tipo de cerchas', s('tipo_cerchas')),
          kv('Puntos de anclaje', s('puntos_anclaje')),
          kv('Área disponible en cubierta', conUnidad(d['area_propuesta_cubierta_m2'], 'm²'), { fem: true }),
          kv('Presencia de sombras', s('presencia_sombras'), { fem: true }),
          kv('Orientación de la cubierta', s('orientacion_cardinal_cubierta'), { fem: true }),
          kv('Ubicación de los equipos', s('instalacion_equipos_ubicacion'), { fem: true }),
        ]),
        SectionB('04', 'Revisión de las instalaciones eléctricas y mediciones'),
        LabelB('Condiciones de las instalaciones eléctricas'),
        KvB([
          kv('Estado del tablero principal', s('estado_tablero_principal')),
          kv('Interconexión en el tablero', s('interconexion_tablero'), { fem: true }),
          kv('Sistema de puesta a tierra', s('sistema_puesta_tierra')),
          kv('Distancia cubierta – inversor', conUnidad(d['distancia_cubierta_inversor'], 'm'), { fem: true }),
          kv('Distancia tablero – inversor', conUnidad(d['distancia_tablero_inversor'], 'm'), { fem: true }),
          kv('Operador con mejor señal', s('operador_telefonia_mejor_senal')),
        ]),
        ...(senales.length > 0 || internet.length > 0
          ? [
              LabelB('Calidad de la señal móvil en la vivienda'),
              ParaB(
                (senales.length > 0
                  ? 'Se verificó la intensidad de señal de los operadores móviles disponibles para identificar cuál ofrece ' +
                    'mejores condiciones de conectividad en el lugar donde se instalarán los equipos. '
                  : 'Se midió la velocidad del internet móvil en el lugar donde se instalarán los equipos. ') +
                  `Medición realizada el ${horaSenal.length === 0 ? `${fecha}.` : `${fecha} a las ${horaSenal}`}`,
                ParaStyle.contexto,
              ),
              KvB([...senales, ...internet]),
            ]
          : []),
        LabelB('Resultados de las mediciones eléctricas'),
        ParaB(
          'Estas mediciones permiten al equipo de ingeniería conocer las condiciones eléctricas de la vivienda y ' +
            'definir los parámetros necesarios para diseñar la instalación solar. Son datos técnicos de referencia y ' +
            'no requieren ninguna acción por parte del cliente.',
          ParaStyle.contexto,
        ),
        KvB(
          [
            med('Tensión L1–N', 'tension_l1_n_v', 'V', 1, { fem: true }),
            med('Tensión L2–N', 'tension_l2_n_v', 'V', 2, { fem: true }),
            med('Tensión L3–N', 'tension_l3_n_v', 'V', 3, { fem: true }),
            med('Tensión L1–L2', 'tension_l1_l2_v', 'V', 2, { fem: true }),
            med('Tensión L2–L3', 'tension_l2_l3_v', 'V', 3, { fem: true }),
            med('Tensión L3–L1', 'tension_l3_l1_v', 'V', 3, { fem: true }),
            med('Corriente I1', 'corriente_i1', 'A', 1, { fem: true }),
            med('Corriente I2', 'corriente_i2', 'A', 2, { fem: true }),
            med('Corriente I3', 'corriente_i3', 'A', 3, { fem: true }),
            med('Corriente de neutro', 'corriente_neutro', 'A', 1, { fem: true }),
            med('Corriente de tierra', 'corriente_tierra', 'A', 1, { fem: true }),
            med('Tensión N–PE', 'tension_n_pe_v', 'V', 1, { fem: true }),
          ],
          { cols: 3 },
        ),
        ...(notaFases !== null ? [ParaB(notaFases, ParaStyle.nota)] : []),
        SectionB('05', 'Hallazgos y recomendaciones de la visita'),
        CalloutB('Hallazgos', tiene('observaciones') ? s('observaciones') : 'No se registraron hallazgos adicionales durante la visita.', {
          conSiguiente: true,
        }),
        ...(accion.length > 0 ? [CalloutB('Acción requerida antes de la instalación', conPunto(accion), { tono: Tono.naranja })] : []),
        SectionB('06', 'Confirmación de la visita y firmas'),
        ParaB(
          'Con su firma, el responsable de la visita y el cliente (o la persona que atendió la visita en su ' +
            'representación) dejan constancia de que:',
          ParaStyle.constancia,
        ),
        BulletsB([
          `La visita técnica se realizó el ${fecha} en la dirección indicada en este documento.`,
          'La información registrada y las fotografías corresponden a las condiciones encontradas durante la visita.',
          // Si no es viable no hay instalación, ni acciones previas a ella.
          viable
            ? 'El cliente conoce el resultado de la evaluación técnica y las acciones que debe realizar antes de la ' +
              'instalación, si aplica.'
            : 'El cliente conoce el resultado de la evaluación técnica y los motivos por los que la vivienda no es ' +
              'viable para la instalación.',
        ]),
        SignaturesB([
          this.firma('Responsable de la visita', 'firma_tecnico', 'firma_tecnico_nombre'),
          this.firma('Cliente / Responsable en sitio', 'firma_cliente', 'firma_cliente_nombre'),
        ]),
        InfoB('Información importante', [
          'Esta acta deja constancia de la visita técnica realizada y no reemplaza ni modifica las condiciones del ' +
            'contrato del servicio.',
          // Si no es viable no hay diseño ni próximos pasos que coordinar.
          ...(viable
            ? [
                'La información recopilada será utilizada por el equipo de ingeniería para diseñar la instalación solar.',
                'Una vez avance el proceso, nos pondremos en contacto contigo para coordinar los siguientes pasos.',
              ]
            : [
                'La información recopilada sustenta el resultado de la evaluación técnica.',
                'Con este resultado no se continuará con la instalación del servicio en tu vivienda.',
              ]),
          'Si tienes dudas sobre la información registrada en este documento, puedes comunicarte con nosotros a ' +
            'través del WhatsApp de Suscripción Solar.',
        ]),
        InstitucionalB(institucionalCliente),
      ],
      anexo: this.anexo({
        chip: 'ANEXO · ACTA DE VISITA TÉCNICA',
        titulo: 'Registro fotográfico de la visita',
        subtitulo: unir([lugar, fecha]),
        intro:
          'A continuación, encontrarás las fotografías tomadas durante la visita técnica, que permiten ' +
          'identificar las condiciones actuales de la vivienda y los espacios revisados para la instalación solar.',
        titulos: { 'Proyección ubicación de equipos': 'Lugar propuesto para los equipos' },
      }),
    });
  }

  // ───────────────────────── Instalación ─────────────────────────

  /** Líneas de un campo de texto largo, unidas con coma (seriales "uno por línea"). */
  lista(key: string): string {
    return this.s(key)
      .split(/[\r\n]+/)
      .map((x) => x.trim())
      .filter((x) => x.length > 0)
      .join(', ');
  }

  seriales(key: string): string[] {
    const raw = this.d[key];
    if (Array.isArray(raw)) return raw.filter((x) => txt(x).length > 0).map((x) => txt(x));
    return this.s(key)
      .split(/[\r\n,;]+/)
      .map((x) => x.trim())
      .filter((x) => x.length > 0);
  }

  instalacion(): ActaDoc {
    const { v, d } = this;
    const s = (key: string) => this.s(key);
    const tiene = (key: string) => this.tiene(key);
    const kv = (label: string, valor: string, o: { fem?: boolean; sinDato?: string } = {}) => this.kv(label, valor, o);
    const casilla = (label: string, key: string) => this.casilla(label, key);
    const seriales = (key: string) => this.seriales(key);
    const lista = (key: string) => this.lista(key);

    const [casa, conjunto] = partirCasa(v.casa);
    const inicio = tiene('fecha_inicio_obra') ? s('fecha_inicio_obra') : v.visit_date;
    const fin = tiene('fecha_fin_obra') ? s('fecha_fin_obra') : inicio;
    const periodo = rangoFechas(inicio, fin);
    const pi = partesFecha(inicio);
    const pf = partesFecha(fin);
    const unDia = mismaFecha(pi, pf) || pi === null || pf === null;
    const recibio = s('cliente_recibio');
    const pendientes = s('pendientes');
    const sinPendientes = pendientes.length === 0 || _ninguno.test(pendientes);
    const presente = s('cliente_presente');
    const conBateria = s('batt_presente') !== 'No';
    const [pill, pillTono, textoEntrega]: [string, Tono, string] =
      recibio === 'Sí'
        ? [
            'ENTREGADA',
            Tono.teal,
            'La instalación del servicio de energía solar quedó terminada, los equipos pasaron las pruebas de ' +
              'funcionamiento y el cliente la recibió a satisfacción.',
          ]
        : recibio === 'Con observaciones'
          ? [
              'CON OBSERVACIONES',
              Tono.naranja,
              'La instalación del servicio de energía solar quedó terminada y el cliente la recibió con las ' +
                'observaciones registradas en este documento.',
            ]
          : recibio === 'No'
            ? [
                'NO ENTREGADA',
                Tono.gris,
                'La instalación todavía no ha sido recibida por el cliente. Los pendientes por cerrar se indican a ' +
                  'continuación.',
              ]
            : ['SIN CONFIRMAR', Tono.gris, 'No se registró si el cliente recibió la instalación.'];
    const invSeries = seriales('inv_serials');
    const bmsSeries = seriales('bms_serials');

    return ActaDoc({
      marca: Marca.cliente,
      chip: 'SUSCRIPCIÓN SOLAR · ACTA DE INSTALACIÓN',
      titulo: 'Acta de instalación',
      bajada:
        'Este documento resume la instalación del servicio de energía solar en tu vivienda. Aquí encontrarás ' +
        'los equipos instalados con sus números de serie, las pruebas de funcionamiento realizadas y la ' +
        'confirmación de la entrega.',
      encabezado: 'SUSCRIPCIÓN SOLAR · ACTA DE INSTALACIÓN',
      pie: unir(['Suscripción Solar', 'Acta de instalación', conjunto, casa, periodo]),
      tituloPdf: unir(['Acta de instalación', conjunto, casa]),
      meta: [
        MetaCol(
          'Cliente',
          tiene('firma_cliente_nombre') ? s('firma_cliente_nombre') : 'No registrado',
          presente === 'Sí' ? 'Estuvo presente en la instalación' : presente === 'No' ? 'No estuvo presente en la instalación' : null,
        ),
        MetaCol('Fecha de la instalación', periodo),
        MetaCol('Responsable de la instalación', this._responsable),
      ],
      indice: [
        'Resultado de la instalación',
        'Datos de la instalación',
        'Equipos instalados en tu vivienda',
        'Pruebas de funcionamiento y puesta en marcha',
        'Observaciones de la entrega',
        'Confirmación de la entrega y firmas',
        'Anexo: Registro fotográfico de la instalación',
      ],
      resultado: [
        ResultRow({ label: 'Estado de la entrega', pill, pillTono, text: textoEntrega }),
        ResultRow({
          label: 'Pendientes por cerrar',
          text: sinPendientes ? 'Ninguno.' : conPunto(pendientes),
          tono: sinPendientes ? Tono.teal : Tono.naranja,
        }),
      ],
      bloques: [
        SectionB('02', 'Datos de la instalación'),
        LabelB('Datos de tu vivienda'),
        KvB([
          kv('Conjunto', conjunto),
          kv('Casa', casa, { fem: true }),
          ...(tiene('ciudad') ? [kv('Ciudad', s('ciudad'), { fem: true })] : []),
          this.coords('Coordenadas', this.ubicacion),
        ]),
        LabelB('Fechas de la obra'),
        KvB([
          kv('Inicio de la obra', fechaLarga(s('fecha_inicio_obra')), { fem: true }),
          kv('Fin de la obra', fechaLarga(s('fecha_fin_obra')), { fem: true }),
          kv('Cliente presente', presente),
        ]),
        ...this.electrodomesticos(),
        SectionB('03', 'Equipos instalados en tu vivienda'),
        ParaB(
          'Estos son los equipos que quedaron instalados para prestarte el servicio de energía solar. El número ' +
            'de serie identifica cada equipo y sirve como soporte de lo que se instaló en tu vivienda.',
          ParaStyle.introGris,
        ),
        LabelB('Paneles solares'),
        ParaB('Captan la luz del sol y la convierten en energía eléctrica.', ParaStyle.contexto),
        KvB([
          kv('Marca', s('panel_marca'), { fem: true }),
          kv('Modelo', s('panel_modelo')),
          kv('Cantidad instalada', numero(d['panel_cantidad']), { fem: true }),
          kv('Potencia de cada panel', conUnidad(d['panel_potencia_wp'], 'Wp'), { fem: true }),
          kv('Potencia total instalada', conUnidad(d['panel_total_kwp'], 'kWp'), { fem: true }),
          kv('Configuración de strings', s('configuracion_strings'), { fem: true }),
        ]),
        ...(seriales('panel_serials').length > 0 ? [SerialsB('Números de serie de los paneles', seriales('panel_serials'))] : []),
        ParaB(
          'Wp y kWp: potencia máxima que entregan los paneles en condiciones ideales de sol. String: grupo de ' +
            'paneles conectados entre sí.',
          ParaStyle.nota,
        ),
        LabelB('Inversor'),
        ParaB('Convierte la energía de los paneles y de la batería para que pueda usarse en tu vivienda.', ParaStyle.contexto),
        KvB([
          kv('Marca', s('inv_marca'), { fem: true }),
          kv('Modelo', s('inv_modelo')),
          kv('Cantidad', numero(d['inv_cantidad']), { fem: true }),
          kv('Potencia nominal', conUnidad(d['inv_potencia_kw'], 'kW'), { fem: true }),
          kv('Ubicación', s('inv_ubicacion'), { fem: true }),
        ]),
        ...(invSeries.length > 0
          ? [SerialsB(invSeries.length === 1 ? 'Número de serie del inversor' : 'Números de serie de los inversores', invSeries)]
          : []),
        LabelB('Batería'),
        ParaB('Guarda energía para que puedas usarla en la noche o durante un corte de la red.', ParaStyle.contexto),
        ...(!conBateria
          ? [KvB([kv('Lleva batería', 'No')])]
          : [
              KvB([
                kv('Lleva batería', s('batt_presente')),
                kv('Marca', s('batt_marca'), { fem: true }),
                kv('Modelo', s('batt_modelo')),
                kv('Capacidad de cada batería', conUnidad(d['batt_capacidad_kwh'], 'kWh'), { fem: true }),
                kv('Cantidad de baterías', numero(d['batt_cantidad']), { fem: true }),
                kv('Marca del BMS', s('bms_marca'), { fem: true }),
                kv('Cantidad de BMS', numero(d['bms_cantidad']), { fem: true }),
              ]),
              ...(seriales('batt_serials').length > 0 ? [SerialsB('Números de serie de las baterías', seriales('batt_serials'))] : []),
              ...(bmsSeries.length > 0
                ? [SerialsB(bmsSeries.length === 1 ? 'Número de serie del BMS' : 'Números de serie de los BMS', bmsSeries)]
                : []),
              ParaB(
                'BMS (sistema de gestión de la batería): equipo que controla la carga y descarga para proteger las baterías.',
                ParaStyle.nota,
              ),
            ]),
        LabelB('Equipos de comunicación y medición'),
        ParaB(
          'Miden la energía que genera el servicio y la que tomas de la red, y envían la información para ' +
            'monitorear el servicio a distancia.',
          ParaStyle.contexto,
        ),
        KvB([
          kv('Serial del gateway Pulsar', lista('gateway_serial')),
          kv('Número de la SIM card 4G', s('gateway_simcard')),
          kv('Serial del medidor solar', lista('meter_solar_serial')),
          kv('Serial del medidor de red', lista('meter_red_serial')),
        ]),
        ParaB('Gateway: equipo de comunicación que envía los datos de los medidores a la plataforma de monitoreo.', ParaStyle.nota),
        SectionB('04', 'Pruebas de funcionamiento y puesta en marcha'),
        ParaB(
          'Antes de entregar la instalación se verificó que los equipos estuvieran bien conectados, funcionaran ' +
            'de forma segura y enviaran información a la plataforma de monitoreo.',
          ParaStyle.introGris,
        ),
        LabelB('Verificaciones realizadas'),
        KvB([
          casilla('Cierre eléctrico verificado', 'cierre_electrico_ok'),
          casilla('Polaridad DC correcta', 'polaridad_dc_ok'),
          casilla('Puesta a tierra (aterrizaje) verificada', 'aterrizaje_ok'),
          casilla('El inversor arranca correctamente', 'inversor_arranca'),
          casilla('Gateway conectado a Metrum', 'gateway_online'),
          casilla('App del cliente configurada', 'app_cliente_configurada'),
          kv('Lectura inicial de generación', conUnidad(d['lectura_inicial_kwh'], 'kWh'), { fem: true }),
        ]),
        ...(tiene('observaciones_pruebas') ? [CalloutB('Resultado de las pruebas', s('observaciones_pruebas'))] : []),
        SectionB('05', 'Observaciones de la entrega'),
        CalloutB('Observaciones del cliente', tiene('observaciones_cliente') ? s('observaciones_cliente') : 'El cliente no registró observaciones.'),
        SectionB('06', 'Confirmación de la entrega y firmas'),
        ParaB(
          'Con su firma, el responsable de la instalación y el cliente (o la persona que atendió la instalación ' +
            'en su representación) dejan constancia de que:',
          ParaStyle.constancia,
        ),
        BulletsB([
          unDia
            ? `La instalación se realizó el ${fechaLarga(inicio)} en la vivienda indicada en este documento.`
            : `La instalación se realizó ${entreFechas(inicio, fin)} en la vivienda indicada en este documento.`,
          'Los equipos y números de serie registrados corresponden a los instalados en la vivienda.',
          'Se realizaron las pruebas de funcionamiento descritas y el cliente recibió la instalación.',
        ]),
        SignaturesB([
          this.firma('Responsable de la instalación', 'firma_tecnico', 'firma_tecnico_nombre'),
          this.firma('Cliente / Responsable en sitio', 'firma_cliente', 'firma_cliente_nombre'),
        ]),
        InfoB('Información importante', [
          'Esta acta deja constancia de la instalación realizada y no reemplaza ni modifica las condiciones del ' +
            'contrato del servicio.',
          'Los equipos instalados hacen parte del servicio de energía solar. Para tu seguridad, no deben ser ' +
            'manipulados, movidos ni desconectados por personas no autorizadas.',
          'Si notas una alarma, una falla o tienes dudas sobre la información de este documento, puedes ' +
            'comunicarte con nosotros a través del WhatsApp de Suscripción Solar.',
        ]),
        InstitucionalB(institucionalCliente),
      ],
      anexo: this.anexo({
        chip: 'ANEXO · ACTA DE INSTALACIÓN',
        titulo: 'Registro fotográfico de la instalación',
        subtitulo: unir([conjunto, casa, periodo]),
        intro:
          'A continuación, encontrarás las fotografías tomadas durante la instalación, que muestran los equipos ' +
          'instalados y sus conexiones.',
        titulos: { 'Medidor red': 'Medidor de red' },
      }),
    });
  }

  /** Electrodomésticos de la vivienda (actas de instalación y de visita técnica). No sale si no se
   *  marcó ninguno. */
  electrodomesticos(lista: [string, string][] = _electro): Block[] {
    const { d } = this;
    const hay = lista.some(([key]) => d[key] === true) || this.tiene('elec_otros');
    if (!hay) return [];
    const aires = numero(d['elec_aire_cantidad']);
    const tipoAire = _tipoAire[this.s('elec_aire_tipo')] ?? '';
    return [
      LabelB('Electrodomésticos de tu vivienda'),
      ParaB(
        'Estos son los equipos de mayor consumo que hay en la vivienda. Ayudan a entender cómo se usa la energía.',
        ParaStyle.contexto,
      ),
      KvB([
        ...lista.map(([key, label]) =>
          key === 'elec_aire' && d[key] === true && (aires.length > 0 || tipoAire.length > 0)
            ? KvItem(
                label,
                ['Sí', aires.length > 0 ? `${aires} ${aires === '1' ? 'unidad' : 'unidades'}` : '', tipoAire]
                  .filter((x) => x.length > 0)
                  .join(' · '),
              )
            : this.siNo(label, key),
        ),
        ...(this.tiene('elec_otros') ? [KvItem('Otros', this.s('elec_otros'), { full: true })] : []),
      ]),
    ];
  }

  /** Carga del carro eléctrico (acta de visita técnica). Sale solo si tiene carro eléctrico y se
   *  registró algún dato de la carga. */
  vehiculoElectrico(): Block[] {
    const { d } = this;
    const s = (key: string) => this.s(key);
    const claves = ['ve_tipo_cargador', 've_potencia_cargador_kw', 've_horario_carga'];
    if (s('vehiculo_electrico') !== 'Sí' || !claves.some((k) => this.tiene(k))) return [];
    const horario = s('ve_horario_carga');
    return [
      LabelB('Carga del vehículo eléctrico'),
      ParaB(
        'Cargar un carro eléctrico en la vivienda aumenta su consumo de energía. Estos datos ayudan a dimensionar el servicio.',
        ParaStyle.contexto,
      ),
      KvB([
        this.kv('Tipo de cargador', s('ve_tipo_cargador')),
        this.kv('Potencia del cargador', conUnidad(d['ve_potencia_cargador_kw'], 'kW'), { fem: true }),
        this.kv('Horario habitual de carga', horario === 'Día' ? 'De día' : horario === 'Noche' ? 'De noche' : horario),
      ]),
    ];
  }

  /** Casilla de "tiene / no tiene" (electrodomésticos, conformidad): sin marcar es "No". */
  siNo(label: string, key: string): KvItem {
    return KvItem(label, this.d[key] === true || this.s(key) === 'Sí' ? 'Sí' : 'No');
  }

  /**
   * Casilla de verificación técnica como Sí / No en texto. Una casilla que
   * nunca se tocó no es un "No" (no se verificó): sale como «Sin verificar».
   */
  casilla(label: string, key: string): KvItem {
    const raw = this.d[key];
    if (raw === true || this.s(key) === 'Sí') return KvItem(label, 'Sí');
    if (raw === false || this.s(key) === 'No') return KvItem(label, 'No');
    return KvItem(label, 'Sin verificar', { kind: KvKind.vacio });
  }

  // ───────────────────────── Atención técnica ─────────────────────────

  emergencia(): ActaDoc {
    const { v, d } = this;
    const s = (key: string) => this.s(key);
    const tiene = (key: string) => this.tiene(key);
    const kv = (label: string, valor: string, o: { fem?: boolean; sinDato?: string } = {}) => this.kv(label, valor, o);

    const [casa, conjunto] = partirCasa(v.casa);
    const fecha = fechaLarga(v.visit_date);
    const cliente = tiene('firma_responsable_nombre') ? s('firma_responsable_nombre') : s('reportado_por');
    const resuelto = s('resuelto');
    const repuesto = s('requiere_repuesto');
    const seguimiento = fechaLarga(s('fecha_seguimiento'));
    const [pill, pillTono, base]: [string, Tono, string] =
      resuelto === 'Sí, totalmente'
        ? [
            'RESUELTA',
            Tono.teal,
            repuesto === 'Sí'
              ? 'La falla quedó totalmente resuelta. Queda pendiente el cambio de un repuesto.'
              : 'La falla quedó totalmente resuelta y no se requiere cambiar ningún equipo.',
          ]
        : resuelto === 'Parcial - requiere seguimiento'
          ? [
              'RESUELTA PARCIALMENTE',
              Tono.naranja,
              'La falla quedó resuelta de forma parcial y el servicio requiere seguimiento' +
                `${seguimiento.length === 0 ? '.' : `, programado para el ${seguimiento}.`}`,
            ]
          : resuelto === 'No - escala a fábrica'
            ? ['ESCALADA', Tono.naranja, 'La falla no pudo resolverse durante la visita y el caso fue escalado al fabricante.']
            : ['SIN DEFINIR', Tono.gris, 'No se registró el resultado de la atención.'];
    const resumen = s('resumen_cliente');
    const urgencia = s('urgencia');
    const prioridad =
      urgencia === 'Alta - sistema fuera'
        ? 'Alta: el servicio está fuera de operación'
        : urgencia === 'Media - operativo con falla'
          ? 'Media: el servicio opera, pero con falla'
          : urgencia === 'Baja - consulta'
            ? 'Baja: consulta'
            : urgencia;
    const minutos = numero(d['duracion_min']);

    return ActaDoc({
      marca: Marca.cliente,
      chip: 'SUSCRIPCIÓN SOLAR · ATENCIÓN TÉCNICA',
      titulo: 'Acta de atención técnica',
      bajada:
        'Este documento resume la visita realizada en tu vivienda para atender un reporte sobre el servicio de ' +
        'energía solar. Aquí encontrarás el motivo del reporte, lo que se encontró, las acciones realizadas y el ' +
        'resultado de la atención.',
      encabezado: 'SUSCRIPCIÓN SOLAR · ACTA DE ATENCIÓN TÉCNICA',
      pie: unir(['Suscripción Solar', 'Acta de atención técnica', conjunto, casa, fecha]),
      tituloPdf: unir(['Acta de atención técnica', conjunto, casa]),
      meta: [
        MetaCol(
          'Cliente',
          cliente.length === 0 ? 'No registrado' : cliente,
          cliente.length > 0 && cliente === s('reportado_por') ? 'Reportó la falla' : null,
        ),
        MetaCol('Fecha de la visita', fecha),
        MetaCol('Responsable de la visita', this._responsable),
      ],
      indice: [
        'Resultado de la atención',
        'Motivo del reporte',
        'Lo que encontramos en la visita',
        'Acciones realizadas',
        'Estado del servicio después de la atención',
        'Confirmación de la atención y firmas',
        'Anexo: Registro fotográfico de la atención',
      ],
      resultado: [
        ResultRow({
          label: 'Resultado de la atención',
          pill,
          pillTono,
          text: resumen.length === 0 ? base : `${base} ${conPunto(resumen)}`,
        }),
      ],
      bloques: [
        SectionB('02', 'Motivo del reporte'),
        LabelB('Datos del reporte'),
        KvB([
          kv('Reportado por', s('reportado_por')),
          kv('Fecha del reporte', fechaLarga(s('fecha_reporte')), { fem: true }),
          kv('Hora del reporte', horaCampo(d['hora_reporte']), { fem: true }),
          kv('Prioridad', prioridad, { fem: true }),
          this.coords('Coordenadas', this.ubicacion),
        ]),
        CalloutB('Problema reportado', tiene('descripcion_falla') ? s('descripcion_falla') : 'No se registró la descripción del problema.'),
        SectionB('03', 'Lo que encontramos en la visita'),
        ParaB('Esta es la revisión que hizo el responsable de la visita para identificar el origen de la falla.', ParaStyle.introGris),
        LabelB('Estado de los equipos'),
        KvB([
          kv('Equipo afectado', s('equipo_afectado')),
          kv('Código de falla', s('codigo_falla')),
          KvItem('Estado de las luces (LED) y la pantalla', tiene('led_estado') ? s('led_estado') : 'No registrado', {
            kind: tiene('led_estado') ? KvKind.normal : KvKind.vacio,
            full: true,
          }),
        ]),
        ...(s('equipo_afectado') === 'Gateway Pulsar'
          ? [
              ParaB(
                'Gateway Pulsar: equipo de comunicación que envía los datos de los medidores a la plataforma de ' +
                  'monitoreo y a la app.',
                ParaStyle.nota,
              ),
            ]
          : []),
        CalloutB('Diagnóstico', tiene('diagnostico_inicial') ? s('diagnostico_inicial') : 'No se registró el diagnóstico.'),
        SectionB('04', 'Acciones realizadas'),
        CalloutB('Acciones tomadas en sitio', tiene('acciones') ? s('acciones') : 'No se registraron acciones.'),
        KvB([
          kv('Repuestos y consumibles usados', s('repuestos_usados').replace(/\.$/, ''), { sinDato: 'Ninguno' }),
          kv('Tiempo total de intervención', minutos.length === 0 ? '' : `${minutos} ${minutos === '1' ? 'minuto' : 'minutos'}`),
        ]),
        SectionB('05', 'Estado del servicio después de la atención'),
        KvB([
          kv('Quedó resuelto', resuelto),
          kv('Requiere repuesto o RMA', repuesto),
          tiene('descripcion_repuesto')
            ? kv('Detalle del repuesto necesario', s('descripcion_repuesto'))
            : repuesto === 'Sí'
              ? kv('Detalle del repuesto necesario', '')
              : this.noAplica('Detalle del repuesto necesario'),
          kv('Fecha del próximo seguimiento', seguimiento, { fem: true }),
          this.siNo('Cliente firmó conformidad', 'firma_cliente'),
          kv('Estado después de la intervención', s('lectura_post_intervencion')),
        ]),
        ParaB('RMA: envío de un equipo al fabricante para su reparación o cambio.', ParaStyle.nota),
        SectionB('06', 'Confirmación de la atención y firmas'),
        ParaB(
          'Con su firma, el responsable de la visita y el cliente (o la persona que atendió la visita en su ' +
            'representación) dejan constancia de que:',
          ParaStyle.constancia,
        ),
        BulletsB([
          `La visita de atención técnica se realizó el ${fecha} en la vivienda indicada en este documento.`,
          'La información registrada y las fotografías corresponden a la falla encontrada y a las acciones ' +
            'realizadas durante la visita.',
          'El cliente conoce el resultado de la atención y el estado en que quedó el servicio.',
        ]),
        SignaturesB([
          this.firma('Responsable de la visita', 'firma_tecnico', 'firma_tecnico_nombre'),
          this.firma('Cliente / Responsable en sitio', 'firma_responsable', 'firma_responsable_nombre'),
        ]),
        InfoB('Información importante', [
          'Esta acta deja constancia de la atención realizada y no reemplaza ni modifica las condiciones del ' +
            'contrato del servicio.',
          'Si la falla vuelve a presentarse, notas algo diferente en el servicio o tienes dudas sobre este ' +
            'documento, comunícate con nosotros a través del WhatsApp de Suscripción Solar.',
        ]),
        InstitucionalB(institucionalCliente),
      ],
      anexo: this.anexo({
        chip: 'ANEXO · ACTA DE ATENCIÓN TÉCNICA',
        titulo: 'Registro fotográfico de la atención',
        subtitulo: unir([conjunto, casa, fecha]),
        intro:
          'A continuación, encontrarás las fotografías tomadas durante la visita, que muestran el equipo ' +
          'afectado y el antes y durante de la intervención.',
        titulos: {
          'Antes de intervención': 'Antes de la intervención',
          'Durante intervención': 'Durante la intervención',
          'Después de intervención': 'Después de la intervención',
        },
      }),
    });
  }

  // ───────────────────────── Puesta en marcha ─────────────────────────

  /** Chip SÍ / NO de una casilla o de un radio SI/NO. */
  chip(label: string, key: string): KvItem {
    const raw = this.d[key];
    const t = this.s(key).toUpperCase();
    if (raw === true || t === 'SI' || t === 'SÍ') return KvItem(label, 'SÍ', { kind: KvKind.si });
    if (raw === false || t === 'NO') return KvItem(label, 'NO', { kind: KvKind.no });
    return KvItem(label, 'Sin verificar', { kind: KvKind.vacio });
  }

  comisionamiento(schema: VisitTypeSchema | null): ActaDoc {
    const { v, d } = this;
    const s = (key: string) => this.s(key);
    const tiene = (key: string) => this.tiene(key);
    const kv = (label: string, valor: string, o: { fem?: boolean; sinDato?: string } = {}) => this.kv(label, valor, o);

    const [casa, conjuntoCasa] = partirCasa(v.casa);
    const conjunto = tiene('nombre_proyecto') ? s('nombre_proyecto') : conjuntoCasa;
    const fecha = fechaLarga(tiene('fecha_comisionamiento') ? s('fecha_comisionamiento') : v.visit_date);
    const estado = s('estado_final_comisionamiento');
    const pendiente = s('acciones_correctivas_pendientes');
    const hayPendiente = pendiente.length > 0 && !_ninguno.test(pendiente);
    const recibio = parseSignatureValue(d['firma_recibio']).kind !== 'empty';

    // Puntos por grupo, en el orden del formato.
    const grupos: [string, string, VisitField[]][] = []; // [letra, título, puntos]
    for (const sec of schema?.sections ?? []) {
      const puntos = sec.fields.filter((f) => f.key.startsWith('item_') && f.key.endsWith('_cumple'));
      if (puntos.length === 0) continue;
      grupos.push([puntos[0].key.substring(5, 6), sec.title, puntos]);
    }
    let total = 0;
    let cumplen = 0;
    let noCumplen = 0;
    let noAplican = 0;
    const temas: ThemeRow[] = [];
    const tablas: Block[] = [];
    for (const [letra, titulo, puntos] of grupos) {
      let c = 0;
      let nc = 0;
      let na = 0;
      const filas: Cell[][] = [];
      for (const f of puntos) {
        const id = f.key.substring(5, f.key.length - 7);
        const e = s(f.key);
        if (e === 'Cumple') c++;
        if (e === 'No cumple') nc++;
        if (e === 'No aplica') na++;
        const detalle = unir([
          s(`item_${id}_resultado`),
          tiene(`item_${id}_valor`) ? `Valor medido: ${s(`item_${id}_valor`)}` : '',
          tiene(`item_${id}_evidencia`) ? `Evidencia: ${s(`item_${id}_evidencia`)}` : '',
          tiene(`item_${id}_obs`) ? `Observaciones: ${s(`item_${id}_obs`)}` : '',
        ]);
        filas.push([
          Cell(id, { kind: CellKind.id }),
          Cell(f.label.replace(new RegExp(`^${_escapeRegExp(id)}\\.\\s*`), '')),
          e === 'Cumple'
            ? Cell('CUMPLE', { kind: CellKind.chip })
            : e === 'No cumple'
              ? Cell('NO CUMPLE', { kind: CellKind.chip, tono: Tono.naranja })
              : e === 'No aplica'
                ? Cell('NO APLICA', { kind: CellKind.chip, tono: Tono.gris })
                : Cell('SIN DATO', { kind: CellKind.chip, tono: Tono.gris }),
          Cell(detalle.length === 0 ? '—' : detalle, { kind: CellKind.detalle }),
        ]);
      }
      total += puntos.length;
      cumplen += c;
      noCumplen += nc;
      noAplican += na;
      const aplican = puntos.length - na;
      const [tituloTema, textoTema] = Object.prototype.hasOwnProperty.call(_temas, letra)
        ? _temas[letra]
        : [titulo.replace(/^[A-Z]\.\s*/, ''), ''];
      temas.push(
        ThemeRow({
          title: tituloTema,
          text:
            aplican === 0
              ? letra === 'E'
                ? 'No se revisó porque la vivienda no tiene cargador de vehículo eléctrico.'
                : 'No se revisó porque no aplica para esta instalación.'
              : textoTema,
          chip: aplican === 0 ? 'NO APLICA' : `${c} DE ${aplican} ${c === 1 && aplican === 1 ? 'CUMPLE' : 'CUMPLEN'}`,
          chipTono: aplican === 0 ? Tono.gris : c === aplican ? Tono.teal : Tono.naranja,
          sub:
            aplican === 0
              ? `${na} ${na === 1 ? 'punto no aplica' : 'puntos no aplican'}`
              : _oNull(
                  unir(
                    [
                      ...(nc > 0 ? [`${nc} ${nc === 1 ? 'no cumple' : 'no cumplen'}`] : []),
                      ...(aplican - c - nc > 0 ? [`${aplican - c - nc} sin dato`] : []),
                    ],
                    ' · ',
                  ),
                ),
        }),
      );
      tablas.push(LabelB(titulo));
      tablas.push(TableB({ headers: ['Punto', 'Verificación', 'Estado', 'Detalle'], widths: [0.09, 0.5, 0.13, 0.28], rows: filas }));
    }
    // I. Pruebas de aislamiento: solo las filas con algún dato.
    const filasAisl: Cell[][] = [];
    let aislOk = 0;
    let aislNo = 0;
    const chipC = (val: string) =>
      val === 'Cumple'
        ? Cell('CUMPLE', { kind: CellKind.chip })
        : val === 'No cumple'
          ? Cell('NO CUMPLE', { kind: CellKind.chip, tono: Tono.naranja })
          : Cell('SIN DATO', { kind: CellKind.chip, tono: Tono.gris });
    const numsAisl = [...new Set(_allFields(schema).filter((f) => /^aisl_\d+_/.test(f.key)).map((f) => f.key.split('_')[1]))];
    for (const n of numsAisl) {
      const k = (campo: string) => `aisl_${n}_${campo}`;
      if (!_allFields(schema).some((f) => f.key.startsWith(`aisl_${n}_`) && tiene(f.key))) continue;
      const ca = s(k('cumple_aislamiento'));
      const cc = s(k('cumple_continuidad'));
      if (ca === 'Cumple' && cc === 'Cumple') aislOk++;
      if (ca === 'No cumple' || cc === 'No cumple') aislNo++;
      const conductor = unir([
        s(k('referencia')),
        tiene(k('calibre_mm2')) ? `Calibre: ${conUnidad(d[k('calibre_mm2')], 'mm²')}` : '',
        tiene(k('longitud_m')) ? `Longitud: ${conUnidad(d[k('longitud_m')], 'm')}` : '',
      ]);
      const medicion = unir([
        tiene(k('aislamiento_ohm')) ? `Aislamiento: ${s(k('aislamiento_ohm'))}${/[Ωω]|ohm/i.test(s(k('aislamiento_ohm'))) ? '' : ' Ω'}` : '',
        tiene(k('voltaje_v')) ? `Tensión de prueba: ${conUnidad(d[k('voltaje_v')], 'V')}` : '',
        tiene(k('tiempo_min')) ? `Tiempo: ${conUnidad(d[k('tiempo_min')], 'min')}` : '',
        tiene(k('fase')) ? `Fase: ${s(k('fase'))}` : '',
      ]);
      filasAisl.push([
        Cell(n, { kind: CellKind.id }),
        Cell(conductor.length === 0 ? '—' : conductor),
        Cell(medicion.length === 0 ? '—' : medicion, { kind: CellKind.detalle }),
        chipC(ca),
        chipC(cc),
      ]);
    }
    if (filasAisl.length > 0) {
      const nA = filasAisl.length;
      temas.push(
        ThemeRow({
          title: _temaAislamiento[0],
          text: _temaAislamiento[1],
          chip: `${aislOk} DE ${nA} ${aislOk === 1 && nA === 1 ? 'CUMPLE' : 'CUMPLEN'}`,
          chipTono: aislOk === nA ? Tono.teal : Tono.naranja,
          sub: _oNull(
            unir(
              [
                ...(aislNo > 0 ? [`${aislNo} ${aislNo === 1 ? 'no cumple' : 'no cumplen'}`] : []),
                ...(nA - aislOk - aislNo > 0 ? [`${nA - aislOk - aislNo} sin dato`] : []),
              ],
              ' · ',
            ),
          ),
        }),
      );
      tablas.push(LabelB('I. Pruebas de aislamiento'));
      tablas.push(
        TableB({
          headers: ['Prueba', 'Conductor', 'Medición', 'Aislamiento', 'Continuidad'],
          widths: [0.08, 0.3, 0.32, 0.15, 0.15],
          rows: filasAisl,
        }),
      );
    }
    const pct = total === 0 ? '—' : `${((cumplen / total) * 100).toFixed(1).replace(/\./g, ',')} %`;
    // Solo cuenta como verificado lo que tiene respuesta: un punto sin dato no se revisó.
    const sinDato = total - cumplen - noCumplen - noAplican;
    const verificados = total - sinDato;

    const evidencias: Cell[][] = [];
    for (const f of _allFields(schema)) {
      if (!f.key.startsWith('evid_') || !f.key.endsWith('_adjunta')) continue;
      const ref = s(f.key.replace(/_adjunta$/, '_ref'));
      evidencias.push([
        Cell(f.label.replace(/\s+—\s+Adjunta$/, '')),
        Cell(tiene(f.key) ? s(f.key) : '—'),
        Cell(ref.length === 0 ? '—' : ref),
      ]);
    }

    const [pill, pillTono, textoEstado]: [string, Tono, string] =
      estado === 'Aprobado'
        ? ['APROBADO', Tono.teal, 'Aprobado. El servicio de energía solar quedó en operación.']
        : estado === 'Aprobado con pendientes'
          ? [
              'APROBADO CON PENDIENTES',
              Tono.naranja,
              'Aprobado con pendientes. El servicio de energía solar quedó en operación; quedan pendientes por cerrar, ' +
                'indicados en este documento.',
            ]
          : estado === 'Aprobado con observaciones' // valor de actas anteriores al formato de 2026-12-11
          ? [
              'APROBADO',
              Tono.teal,
              'Aprobado con observaciones. El servicio de energía solar quedó en operación y no hay observaciones ' +
                'críticas que impidan su funcionamiento.',
            ]
          : estado === 'No aprobado'
            ? [
                'NO APROBADO',
                Tono.naranja,
                'No aprobado. El servicio de energía solar no queda en operación hasta cerrar los pendientes indicados.',
              ]
            : ['SIN DEFINIR', Tono.gris, 'No se registró el estado final de la puesta en marcha.'];
    const criticas = s('observaciones_criticas').replace(/\.$/, '');

    return ActaDoc({
      marca: Marca.cliente,
      chip: 'SUSCRIPCIÓN SOLAR · PUESTA EN MARCHA',
      titulo: 'Acta de puesta en marcha',
      bajada:
        'Este documento resume la revisión final que se hizo al servicio de energía solar instalado en tu ' +
        'vivienda antes de dejarlo en operación. Aquí encontrarás el resultado general, lo que se verificó explicado ' +
        'de forma sencilla, los pendientes por cerrar y, al final, el detalle técnico completo de cada verificación.',
      encabezado: 'SUSCRIPCIÓN SOLAR · ACTA DE PUESTA EN MARCHA',
      pie: unir(['Suscripción Solar', 'Acta de puesta en marcha', conjunto, casa, fecha]),
      tituloPdf: unir(['Acta de puesta en marcha', conjunto, casa]),
      meta: [
        MetaCol('Cliente', tiene('cliente_usuario') ? s('cliente_usuario') : 'No registrado', recibio ? 'Recibió el servicio' : null),
        MetaCol('Fecha de la revisión', fecha),
        MetaCol('Responsable de la revisión', tiene('firma_elaboro_nombre') ? s('firma_elaboro_nombre') : this._responsable),
      ],
      indice: [
        'Resultado de la puesta en marcha',
        'Datos del servicio instalado',
        'Qué se revisó en tu servicio',
        'Observaciones generales',
        'Confirmación de la entrega y firmas',
        'Anexo 1: Detalle técnico de las verificaciones',
        'Anexo 2: Registro fotográfico',
      ],
      resultado: [
        ResultRow({ label: 'Resultado de la puesta en marcha', pill, pillTono, text: textoEstado }),
        ...(hayPendiente
          ? [
              ResultRow({
                label: 'Pendiente por cerrar',
                tono: Tono.naranja,
                text: [
                  conPunto(pendiente),
                  ...(tiene('responsable_cierre') ? [`Responsable del cierre: ${conPunto(s('responsable_cierre'))}`] : []),
                  ...(tiene('fecha_cierre') ? [`Fecha de cierre: ${fechaLarga(s('fecha_cierre'))}.`] : []),
                ].join(' '),
              }),
            ]
          : []),
      ],
      bloques: [
        SectionB('02', 'Datos del servicio instalado'),
        LabelB('Datos de tu vivienda y del servicio de energía'),
        KvB([
          kv('Proyecto / conjunto', conjunto),
          kv('Cliente / usuario', s('cliente_usuario')),
          kv('Ciudad', s('ciudad'), { fem: true }),
          kv('Dirección', s('direccion'), { fem: true }),
          kv('Operador de red (OR)', s('operador_red')),
          kv('N.° de contrato (OR)', s('contrato_or')),
          kv('Tipo de medidor', s('tipo_medidor')),
          this.coords('Coordenadas', this.ubicacion),
        ]),
        LabelB('Equipos principales'),
        KvB([
          kv('Marca y modelo del inversor', s('inversor_marca_modelo')),
          kv('Potencia nominal del inversor', conUnidad(d['potencia_nominal_inversor_kw'], 'kW'), { fem: true }),
          kv('Capacidad instalada de paneles (FV)', conUnidad(d['capacidad_fv_kwp'], 'kWp'), { fem: true }),
          kv('Capacidad del banco de baterías', conUnidad(d['capacidad_baterias_kwh'], 'kWh'), { fem: true }),
        ]),
        ParaB(
          'FV: fotovoltaico, es decir, los paneles solares. kWp: potencia máxima de los paneles en condiciones ' +
            'ideales de sol.',
          ParaStyle.nota,
        ),
        SectionB('03', 'Qué se revisó en tu servicio'),
        ParaB(
          (sinDato === 0
            ? `Antes de dejar el servicio en operación, el responsable de la revisión verificó ${total} puntos técnicos `
            : `El formato de puesta en marcha tiene ${total} puntos técnicos; el responsable de la revisión registró el ` +
              `resultado de ${verificados} y ${sinDato === 1 ? 'uno quedó' : `${sinDato} quedaron`} sin dato. Los puntos están `) +
            `agrupados en ${_enLetras(grupos.length, { fem: false })} temas` +
            (filasAisl.length === 0
              ? ''
              : `; además, se ${filasAisl.length === 1 ? 'hizo una prueba' : `hicieron ${_enLetras(filasAisl.length, { fem: true })} pruebas`} ` +
                'de aislamiento de los cables') +
            '. Aquí te explicamos qué se revisó en cada tema y su resultado. El ' +
            'detalle de cada punto está en el Anexo 1.',
          ParaStyle.introGris,
        ),
        LabelB(`Resumen de los ${total} puntos`),
        StatsB([
          StatItem(sinDato === 0 ? `${total}` : `${verificados} de ${total}`, 'Puntos verificados'),
          StatItem(`${cumplen}`, cumplen === 1 ? 'Cumple' : 'Cumplen', Tono.teal),
          StatItem(`${noCumplen}`, noCumplen === 1 ? 'No cumple' : 'No cumplen', noCumplen > 0 ? Tono.naranja : null),
          StatItem(`${noAplican}`, noAplican === 1 ? 'No aplica' : 'No aplican'),
          StatItem(pct, 'Cumplimiento', Tono.teal),
        ]),
        LabelB('Resultado por tema'),
        ThemesB(temas),
        SectionB('04', 'Observaciones generales'),
        CalloutB('Observaciones generales', tiene('observaciones') ? s('observaciones') : 'Sin observaciones generales.'),
        KvB([KvItem('Observaciones críticas', criticas.length === 0 ? 'Ninguna' : criticas, { full: true })]),
        SectionB('05', 'Confirmación de la entrega y firmas'),
        ParaB(
          'Con su firma, quien realizó la revisión, quien la revisó y aprobó, y el cliente (o la persona que recibió ' +
            'el servicio en su representación) dejan constancia de que:',
          ParaStyle.constancia,
        ),
        BulletsB([
          `La revisión final del servicio se realizó el ${fecha} en la vivienda indicada en este documento.`,
          'Los resultados registrados corresponden a las verificaciones realizadas al servicio instalado.',
          hayPendiente
            ? 'El cliente conoce el resultado de la puesta en marcha y el pendiente por cerrar.'
            : 'El cliente conoce el resultado de la puesta en marcha.',
        ]),
        SignaturesB([
          this.firma('Elaboró / Realizó la revisión', 'firma_elaboro', 'firma_elaboro_nombre'),
          this.firma('Revisó / Aprobó', 'firma_reviso', 'firma_reviso_nombre'),
          this.firma('Recibió (cliente)', 'firma_recibio', 'firma_recibio_nombre'),
        ]),
        InfoB('Información importante', [
          'Esta acta deja constancia de la puesta en marcha del servicio y no reemplaza ni modifica las condiciones ' +
            'del contrato del servicio.',
          ...(hayPendiente ? ['Te informaremos cuando se cierre el pendiente indicado en este documento.'] : []),
          'Si notas una alarma, una falla o tienes dudas sobre este documento, comunícate con nosotros a través del ' +
            'WhatsApp de Suscripción Solar.',
        ]),
        InstitucionalB(institucionalCliente),
        ...(tablas.length > 0
          ? [
              PageBreakB(),
              SectionB('Anexo 1', 'Detalle técnico de las verificaciones'),
              ParaB(
                `Registro completo de los ${total} puntos del formato de comisionamiento` +
                  (sinDato === 0 ? ', todos verificados durante la puesta en marcha' : ` (${verificados} verificados y ${sinDato} sin dato)`) +
                  '. Son datos técnicos de referencia para el equipo de ingeniería y no requieren ninguna ' +
                  `acción de tu parte${hayPendiente ? ', salvo el pendiente indicado en el resultado' : ''}.`,
                ParaStyle.introGris,
              ),
              ...tablas,
              ...(evidencias.length > 0
                ? [
                    LabelB('Evidencias asociadas'),
                    TableB({
                      headers: ['Evidencia', 'Adjunta', 'Referencia / archivo / enlace'],
                      widths: [0.45, 0.15, 0.4],
                      rows: evidencias,
                    }),
                  ]
                : []),
            ]
          : []),
      ],
      anexo: this.anexo({
        chip: 'ANEXO · ACTA DE PUESTA EN MARCHA',
        titulo: 'Anexo 2 · Registro fotográfico',
        subtitulo: unir([conjunto, casa, fecha]),
        intro:
          'A continuación, encontrarás las fotografías tomadas durante la puesta en marcha, que sirven como ' +
          'evidencia de las verificaciones realizadas.',
      }),
    });
  }

  // ───────────────────────── Normalización (interna) ─────────────────────────

  normalizacion(): ActaDoc {
    const { v, d } = this;
    const s = (key: string) => this.s(key);
    const tiene = (key: string) => this.tiene(key);
    const kv = (label: string, valor: string, o: { fem?: boolean; sinDato?: string } = {}) => this.kv(label, valor, o);
    const chip = (label: string, key: string) => this.chip(label, key);

    const [casa, conjunto] = partirCasa(v.casa);
    const fecha = fechaLarga(v.visit_date);
    const lugar = unir([conjunto, casa]);
    const ok = d['pruebas_ok'] === true || s('pruebas_ok') === 'Sí';
    const pendientes = s('pendientes');
    const sinPendientes = pendientes.length === 0 || _ninguno.test(pendientes);
    const cliente = s('nombre_cliente');
    // Sin la casilla marcada y sin pendientes no hay nada que afirmar: ni que
    // fallaron pruebas ni que quedaron pendientes.
    const sinConfirmar = !ok && sinPendientes;
    const textoPruebas = [
      ok ? 'Todas las pruebas pasaron.' : 'No se confirmó que todas las pruebas pasaran.',
      ...(tiene('observaciones_pruebas') ? [conPunto(s('observaciones_pruebas'))] : []),
      sinPendientes ? (ok ? 'Pendientes: ninguno.' : 'No se registraron pendientes.') : `Pendientes: ${conPunto(pendientes)}`,
    ].join(' ');
    const sinPunto = (key: string): string => s(key).replace(/\.$/, '');

    return ActaDoc({
      marca: Marca.interna,
      chip: 'SUNNY · USO INTERNO · NORMALIZACIÓN',
      titulo: 'Acta de normalización',
      bajada:
        'Registro de los ajustes realizados al sistema para cumplir un requerimiento técnico o normativo: estado ' +
        'encontrado, cambios aplicados, pruebas finales y documentación entregada.',
      encabezado: 'SUNNY · USO INTERNO · ACTA DE NORMALIZACIÓN',
      pie: unir(['Sunny', 'Uso interno', 'Acta de normalización', conjunto, casa, fecha]),
      tituloPdf: unir(['Acta de normalización', conjunto, casa]),
      meta: [
        cliente.length === 0 ? MetaCol('Vivienda', casa.length === 0 ? 'No registrada' : casa, conjunto) : MetaCol('Cliente', cliente, lugar),
        MetaCol('Fecha de la visita', fecha),
        MetaCol('Responsable de la visita', this._responsable),
      ],
      resultado: [
        ResultRow({
          label: 'Pruebas finales',
          pill: ok ? 'APROBADAS' : sinConfirmar ? 'SIN CONFIRMAR' : 'CON PENDIENTES',
          pillTono: ok ? Tono.teal : sinConfirmar ? Tono.gris : Tono.naranja,
          text: textoPruebas,
        }),
      ],
      bloques: [
        SectionB('01', 'Razón de la normalización'),
        KvB([
          kv('Motivo principal', s('motivo')),
          kv('Documento de referencia', s('documento_referencia')),
          this.coords('Coordenadas', this.ubicacion),
        ]),
        ...(tiene('motivo_detalle') ? [CalloutB('Detalle del motivo', s('motivo_detalle'))] : []),
        SectionB('02', 'Estado encontrado'),
        KvB([
          kv('Estado general del sistema', s('estado_general')),
          kv('Factor de potencia medido', numero(d['factor_potencia_medido'])),
          kv('Temperatura del inversor', conUnidad(d['temperatura_inversor_c'], '°C'), { fem: true }),
          chip('Apriete de borneras revisado', 'apriete_borneras_ok'),
          chip('Limpieza de paneles ejecutada', 'limpieza_paneles_ok'),
          chip('Aterrizaje verificado', 'aterrizaje_ok'),
          chip('Rotulación según norma RETIE', 'rotulado_ok'),
        ]),
        ...(tiene('observaciones_estado') ? [CalloutB('Observaciones del estado', s('observaciones_estado'))] : []),
        SectionB('03', 'Cambios aplicados'),
        KvB([
          chip('Configuración del inversor modificada', 'config_inversor_modificada'),
          chip('Firmware actualizado', 'firmware_actualizado'),
          kv('Equipos reemplazados', sinPunto('cambio_equipos'), { sinDato: 'Ninguno' }),
        ]),
        ...(tiene('detalle_config') ? [CalloutB('Detalle de cambios de configuración', s('detalle_config'))] : []),
        ...(tiene('rotulado_aplicado') ? [CalloutB('Rotulación añadida', s('rotulado_aplicado'))] : []),
        SectionB('04', 'Pruebas finales'),
        KvB([
          kv('Potencia de generación medida', conUnidad(d['prueba_generacion_kw'], 'kW'), { fem: true }),
          kv('Factor de potencia final', numero(d['fp_final'])),
          kv('Lectura medidor solar', conUnidad(d['lectura_final_solar'], 'kWh'), { fem: true }),
          kv('Lectura medidor red', conUnidad(d['lectura_final_red'], 'kWh'), { fem: true }),
          chip('Todas las pruebas pasaron', 'pruebas_ok'),
        ]),
        ...(tiene('observaciones_pruebas') ? [CalloutB('Observaciones', s('observaciones_pruebas'))] : []),
        SectionB('05', 'Documentación'),
        KvB([
          chip('Acta entregada al cliente', 'acta_entregada'),
          chip('Manual de operación entregado', 'manual_entregado'),
          chip('Capacitación al cliente realizada', 'capacitacion_cliente'),
          kv('Pendientes', sinPunto('pendientes'), { sinDato: 'Ninguno' }),
        ]),
        SectionB('06', 'Firmas'),
        SignaturesB([
          this.firma('Técnico', 'firma_tecnico', 'firma_tecnico_nombre'),
          this.firma('Contratista', 'firma_contratista', 'firma_contratista_nombre'),
        ]),
        InstitucionalB(institucionalInterna),
      ],
      anexo: this.anexo({ chip: 'ANEXO · ACTA DE NORMALIZACIÓN', titulo: 'Registro fotográfico', subtitulo: unir([lugar, fecha]) }),
    });
  }

  // ───────────────────────── Abastecimiento (interna) ─────────────────────────

  abastecimiento(schema: VisitTypeSchema | null): ActaDoc {
    const { v, d } = this;
    const s = (key: string) => this.s(key);
    const tiene = (key: string) => this.tiene(key);
    const kv = (label: string, valor: string, o: { fem?: boolean; sinDato?: string } = {}) => this.kv(label, valor, o);
    const chip = (label: string, key: string) => this.chip(label, key);

    const [casa, conjuntoCasa] = partirCasa(v.casa);
    const conjunto = tiene('nombre_proyecto') ? s('nombre_proyecto') : conjuntoCasa;
    const fecha = fechaLarga(tiene('fecha_inspeccion') ? s('fecha_inspeccion') : v.visit_date);
    const lugar = unir([conjunto, casa === conjunto ? '' : casa]);
    const items = _allFields(schema).filter((f) => f.key.startsWith('chk_'));
    const faltan = items.filter((f) => s(f.key).toUpperCase() === 'NO').map((f) => f.label);
    const sinVerificar = items.filter((f) => !tiene(f.key)).length;
    const enumerar = (xs: string[]): string =>
      xs.length <= 1 ? xs.join('') : `${xs.slice(0, xs.length - 1).join(', ')} y ${xs[xs.length - 1]}`;
    const [pill, pillTono, textoResultado]: [string, Tono, string] =
      faltan.length > 0
        ? [
            'CON FALTANTES',
            Tono.naranja,
            `${faltan.length === 1 ? 'Falta' : 'Faltan'} ${faltan.length} de ${items.length} ítems: ${enumerar(faltan)}.` +
              (sinVerificar === 0
                ? ''
                : ` Además, ${sinVerificar === 1 ? 'quedó 1 ítem' : `quedaron ${sinVerificar} ítems`} sin verificar.`),
          ]
        : sinVerificar > 0
          ? [
              'INCOMPLETO',
              Tono.gris,
              `${sinVerificar === 1 ? 'Queda 1 ítem' : `Quedan ${sinVerificar} ítems`} sin verificar de ${items.length}.`,
            ]
          : ['COMPLETO', Tono.teal, `Los ${items.length} ítems verificados están en sitio.`];

    return ActaDoc({
      marca: Marca.interna,
      chip: 'SUNNY · USO INTERNO · ABASTECIMIENTO',
      titulo: 'Checklist de abastecimiento',
      bajada: 'Verificación de que los equipos, materiales y herramientas necesarios estén en sitio antes de iniciar la obra.',
      encabezado: 'SUNNY · USO INTERNO · CHECKLIST DE ABASTECIMIENTO',
      pie: unir(['Sunny', 'Uso interno', 'Checklist de abastecimiento', conjunto, casa, fecha]),
      tituloPdf: unir(['Checklist de abastecimiento', conjunto, casa]),
      meta: [
        MetaCol('Cliente / usuario', tiene('nombre_cliente') ? s('nombre_cliente') : 'No registrado', lugar),
        MetaCol('Fecha de inspección', fecha),
        MetaCol('Elaboró / Realizó verificación', tiene('firma_elaboro_nombre') ? s('firma_elaboro_nombre') : this._responsable),
      ],
      resultado: [
        ResultRow({ label: 'Resultado de la verificación', pill, pillTono, text: textoResultado }),
        ...(tiene('observaciones') ? [ResultRow({ label: 'Observaciones', text: s('observaciones'), tono: Tono.naranja })] : []),
      ],
      bloques: [
        SectionB('01', 'Información general del proyecto'),
        KvB([
          kv('Proyecto / conjunto', conjunto),
          kv('Fecha de inspección', fecha, { fem: true }),
          kv('Cliente / usuario', s('nombre_cliente')),
          kv('Operador de red (OR)', s('operador_red')),
          kv('Ciudad', s('ciudad'), { fem: true }),
          kv('Dirección', s('direccion'), { fem: true }),
          this.coords('Coordenadas', this.ubicacion),
        ]),
        LabelB('Datos del diseño'),
        KvB([
          kv('Marca y modelo del inversor', s('inversor_marca_modelo')),
          kv('Cantidad de paneles a instalar', numero(d['cantidad_paneles']), { fem: true }),
          kv('Cantidad de baterías', numero(d['cantidad_baterias']), { fem: true }),
          kv('Cantidad de BMS', numero(d['cantidad_bms']), { fem: true }),
          kv('Tipo de estructura a instalar', s('tipo_estructura')),
          kv('Altura de cubierta', s('altura_cubierta'), { fem: true }),
        ]),
        SectionB('02', 'Equipos y materiales'),
        KvB(items.filter((f) => f.key.startsWith('chk_1_')).map((f) => chip(f.label, f.key))),
        SectionB('03', 'Herramientas y equipos de altura'),
        KvB(items.filter((f) => f.key.startsWith('chk_2_')).map((f) => chip(f.label, f.key))),
        SectionB('04', 'Firmas'),
        SignaturesB([
          this.firma('Elaboró / Realizó verificación', 'firma_elaboro', 'firma_elaboro_nombre'),
          this.firma('Responsable contratista', 'firma_contratista', 'firma_contratista_nombre'),
        ]),
        InstitucionalB(institucionalInterna),
      ],
      anexo: this.anexo({ chip: 'ANEXO · CHECKLIST DE ABASTECIMIENTO', titulo: 'Registro fotográfico', subtitulo: unir([lugar, fecha]) }),
    });
  }

  // ───────────────────────── Mantenimiento ─────────────────────────
  //
  // Tipo `om` (Operación y Mantenimiento). El equipo de diseño todavía no ha
  // hecho este documento: sigue la misma plantilla de las actas de cliente y
  // su redacción está pendiente de validar.

  mantenimiento(): ActaDoc {
    const { v, d } = this;
    const s = (key: string) => this.s(key);
    const tiene = (key: string) => this.tiene(key);
    const kv = (label: string, valor: string, o: { fem?: boolean; sinDato?: string } = {}) => this.kv(label, valor, o);
    const casilla = (label: string, key: string) => this.casilla(label, key);

    const [casa, conjunto] = partirCasa(v.casa);
    const fecha = fechaLarga(v.visit_date);
    const cliente = tiene('nombre_cliente') ? s('nombre_cliente') : s('firma_cliente_nombre');
    const presente = s('cliente_presente');
    const resultado = s('resultado');
    const pendientes = s('acciones_pendientes');
    const hayPendientes = pendientes.length > 0 && !_ninguno.test(pendientes);
    const notas = (v.notes ?? '').trim();
    const hallazgos = tiene('hallazgos') ? s('hallazgos') : notas;
    const hayPuntos = s('puntos_calientes') === 'Sí';
    const proximo = fechaLarga(s('fecha_proximo_mantenimiento'));
    const sinBaterias = s('estado_baterias') === 'No tiene baterías';
    // Lo que los datos muestran aunque no se haya escrito en "Hallazgos".
    const danados = aDouble(d['paneles_con_dano']) ?? 0;
    const senales = [
      danados > 0 ? `${numero(d['paneles_con_dano'])} ${danados === 1 ? 'panel con daño visible' : 'paneles con daño visible'}` : '',
      s('sistema_operando_llegada') === 'No' ? 'el servicio no estaba operando al llegar' : '',
      hayPuntos ? 'se encontraron puntos calientes' : '',
      ['Regular', 'Malo'].includes(s('estado_paneles')) ? `paneles en estado ${s('estado_paneles').toLowerCase()}` : '',
      !sinBaterias && ['Regular', 'Malo'].includes(s('estado_baterias')) ? `baterías en estado ${s('estado_baterias').toLowerCase()}` : '',
    ].filter((x) => x.length > 0);
    const textoHallazgos =
      hallazgos.length > 0
        ? hallazgos
        : senales.length === 0
          ? 'No se encontraron hallazgos durante el mantenimiento.'
          : `No se registró el detalle de los hallazgos. Según los datos del mantenimiento: ${senales.join('; ')}.`;
    const [pill, pillTono, textoResultado]: [string, Tono, string] =
      resultado === 'En buen estado'
        ? [
            'EN BUEN ESTADO',
            Tono.teal,
            'El servicio de energía solar quedó en buen estado después del mantenimiento y no requiere ninguna acción ' +
              'de tu parte.',
          ]
        : resultado === 'Con hallazgos por corregir'
          ? [
              'CON HALLAZGOS',
              Tono.naranja,
              'El mantenimiento se realizó y se encontraron hallazgos que deben corregirse. El detalle está en la sección ' +
                'de hallazgos y próximos pasos.',
            ]
          : resultado === 'Requiere atención técnica'
            ? [
                'REQUIERE ATENCIÓN',
                Tono.naranja,
                'El mantenimiento encontró una condición que requiere una visita de atención técnica. Nos pondremos en ' +
                  'contacto contigo para programarla.',
              ]
            : ['SIN DEFINIR', Tono.gris, 'No se registró el resultado del mantenimiento.'];
    const alarmas = s('alarmas_llegada').replace(/\.$/, '');

    return ActaDoc({
      marca: Marca.cliente,
      chip: 'SUSCRIPCIÓN SOLAR · MANTENIMIENTO',
      titulo: 'Acta de mantenimiento',
      bajada:
        'Este documento resume el mantenimiento realizado al servicio de energía solar de tu vivienda. Aquí ' +
        'encontrarás la limpieza de los paneles, el ajuste de las conexiones, la revisión con cámara térmica y el ' +
        'estado en que quedó el servicio.',
      encabezado: 'SUSCRIPCIÓN SOLAR · ACTA DE MANTENIMIENTO',
      pie: unir(['Suscripción Solar', 'Acta de mantenimiento', conjunto, casa, fecha]),
      tituloPdf: unir(['Acta de mantenimiento', conjunto, casa]),
      meta: [
        MetaCol(
          'Cliente',
          cliente.length === 0 ? 'No registrado' : cliente,
          presente === 'Sí' ? 'Estuvo presente en el mantenimiento' : presente === 'No' ? 'No estuvo presente' : null,
        ),
        MetaCol('Fecha del mantenimiento', fecha),
        MetaCol('Responsable del mantenimiento', this._responsable),
      ],
      indice: [
        'Resultado del mantenimiento',
        'Datos del mantenimiento',
        'Limpieza y revisión de los paneles',
        'Ajuste de las conexiones (torque)',
        'Revisión con cámara térmica',
        'Equipos y monitoreo',
        'Hallazgos y próximos pasos',
        'Confirmación del mantenimiento y firmas',
        'Anexo: Registro fotográfico del mantenimiento',
      ],
      resultado: [
        ResultRow({ label: 'Resultado del mantenimiento', pill, pillTono, text: textoResultado }),
        ...(hayPendientes ? [ResultRow({ label: 'Pendientes por cerrar', text: conPunto(pendientes), tono: Tono.naranja })] : []),
      ],
      bloques: [
        SectionB('02', 'Datos del mantenimiento'),
        LabelB('Datos de tu vivienda'),
        KvB([
          kv('Conjunto', conjunto),
          kv('Casa', casa, { fem: true }),
          ...(tiene('ciudad') ? [kv('Ciudad', s('ciudad'), { fem: true })] : []),
          kv('Tipo de mantenimiento', s('tipo_mantenimiento')),
          kv('Cliente presente', presente),
          this.coords('Coordenadas', this.ubicacion),
        ]),
        LabelB('Estado al llegar'),
        KvB([
          kv('El servicio estaba operando', s('sistema_operando_llegada')),
          kv('Alarmas o avisos', alarmas, { sinDato: 'Ninguno' }),
        ]),
        SectionB('03', 'Limpieza y revisión de los paneles'),
        ParaB('La limpieza retira el polvo y la suciedad que reducen la energía que producen los paneles.', ParaStyle.introGris),
        KvB([
          casilla('Lavado de paneles realizado', 'lavado_paneles_ok'),
          kv('Método de lavado', s('metodo_lavado')),
          kv('Paneles lavados', numero(d['paneles_lavados'])),
          kv('Estado de los paneles', s('estado_paneles')),
          kv('Paneles con daño visible', numero(d['paneles_con_dano'])),
          casilla('Estructura y anclajes revisados', 'estructura_anclajes_ok'),
        ]),
        ...(tiene('observaciones_paneles') ? [CalloutB('Observaciones de los paneles', s('observaciones_paneles'))] : []),
        SectionB('04', 'Ajuste de las conexiones (torque)'),
        ParaB(
          'Se verificó que los tornillos de las conexiones eléctricas tuvieran el apriete correcto. Una conexión ' +
            'floja se calienta y puede dañar los equipos.',
          ParaStyle.introGris,
        ),
        KvB([
          casilla('Borneras del inversor', 'torque_inversor_ok'),
          casilla('Borneras del tablero', 'torque_tablero_ok'),
          sinBaterias ? this.noAplica('Bornes de las baterías') : casilla('Bornes de las baterías', 'torque_baterias_ok'),
          casilla('Conectores de los paneles (MC4)', 'conectores_mc4_ok'),
          casilla('Cableado y canalizaciones en buen estado', 'cableado_ok'),
          casilla('Puesta a tierra verificada', 'puesta_tierra_ok'),
          KvItem('Torque aplicado', tiene('torque_aplicado') ? s('torque_aplicado') : 'No registrado', {
            kind: tiene('torque_aplicado') ? KvKind.normal : KvKind.vacio,
            full: true,
          }),
        ]),
        ParaB('Torque: fuerza de apriete de un tornillo, medida en newton metro (N·m).', ParaStyle.nota),
        ...(tiene('observaciones_conexiones') ? [CalloutB('Observaciones de las conexiones', s('observaciones_conexiones'))] : []),
        SectionB('05', 'Revisión con cámara térmica'),
        ParaB(
          'La cámara térmica muestra si alguna conexión o equipo se está calentando más de lo normal. A eso se le ' +
            'llama punto caliente.',
          ParaStyle.introGris,
        ),
        KvB([
          casilla('Termografía realizada', 'termografia_ok'),
          kv('Puntos calientes encontrados', s('puntos_calientes')),
          kv('Temperatura máxima en el tablero', conUnidad(d['temp_tablero_c'], '°C'), { fem: true }),
          kv('Temperatura máxima en el inversor', conUnidad(d['temp_inversor_c'], '°C'), { fem: true }),
          kv('Temperatura máxima en las conexiones', conUnidad(d['temp_conexiones_c'], '°C'), { fem: true }),
          sinBaterias
            ? this.noAplica('Temperatura máxima en las baterías')
            : kv('Temperatura máxima en las baterías', conUnidad(d['temp_baterias_c'], '°C'), { fem: true }),
          kv('Temperatura ambiente', conUnidad(d['temp_ambiente_c'], '°C'), { fem: true }),
        ]),
        ...(hayPuntos
          ? [
              CalloutB(
                'Puntos calientes encontrados',
                tiene('puntos_calientes_detalle') ? s('puntos_calientes_detalle') : 'No se registró el detalle de los puntos calientes.',
                { tono: Tono.naranja },
              ),
            ]
          : []),
        SectionB('06', 'Equipos y monitoreo'),
        KvB([
          casilla('Ventilación del inversor limpia', 'ventilacion_inversor_ok'),
          casilla('Firmware revisado', 'firmware_revisado'),
          kv('Estado de las baterías', s('estado_baterias')),
          sinBaterias
            ? this.noAplica('Carga de las baterías (SOC)')
            : kv('Carga de las baterías (SOC)', conUnidad(d['soc_baterias_pct'], '%'), { fem: true }),
          casilla('Gateway en línea', 'gateway_online'),
          casilla('Medidores comunicando', 'medidores_ok'),
          kv('Potencia de generación medida', conUnidad(d['potencia_generacion_kw'], 'kW'), { fem: true }),
          kv('Lectura del medidor solar', conUnidad(d['lectura_solar_kwh'], 'kWh'), { fem: true }),
        ]),
        ParaB(
          'SOC: porcentaje de carga de las baterías. Gateway: equipo de comunicación que envía los datos a la ' +
            'plataforma de monitoreo.',
          ParaStyle.nota,
        ),
        SectionB('07', 'Hallazgos y próximos pasos'),
        CalloutB('Hallazgos', textoHallazgos, {
          tono: hallazgos.length === 0 && senales.length > 0 ? Tono.naranja : Tono.gris,
          conSiguiente: hayPendientes,
        }),
        ...(hayPendientes ? [CalloutB('Pendientes por cerrar', conPunto(pendientes), { tono: Tono.naranja })] : []),
        ...(proximo.length > 0 ? [KvB([KvItem('Próximo mantenimiento sugerido', proximo, { full: true })])] : []),
        SectionB('08', 'Confirmación del mantenimiento y firmas'),
        ParaB(
          'Con su firma, el responsable del mantenimiento y el cliente (o la persona que atendió la visita en su ' +
            'representación) dejan constancia de que:',
          ParaStyle.constancia,
        ),
        BulletsB([
          `El mantenimiento se realizó el ${fecha} en la vivienda indicada en este documento.`,
          'Las actividades y mediciones registradas corresponden a lo realizado durante la visita.',
          'El cliente conoce el resultado del mantenimiento y los pendientes por cerrar, si aplica.',
        ]),
        SignaturesB([
          this.firma('Responsable del mantenimiento', 'firma_tecnico', 'firma_tecnico_nombre'),
          this.firma('Cliente / Responsable en sitio', 'firma_cliente', 'firma_cliente_nombre'),
        ]),
        InfoB('Información importante', [
          'Esta acta deja constancia del mantenimiento realizado y no reemplaza ni modifica las condiciones del ' +
            'contrato del servicio.',
          'Los equipos hacen parte del servicio de energía solar. Para tu seguridad, no deben ser manipulados, ' +
            'movidos ni desconectados por personas no autorizadas.',
          'Si notas una alarma, una falla o tienes dudas sobre este documento, comunícate con nosotros a través del ' +
            'WhatsApp de Suscripción Solar.',
        ]),
        InstitucionalB(institucionalCliente),
      ],
      anexo: this.anexo({
        chip: 'ANEXO · ACTA DE MANTENIMIENTO',
        titulo: 'Registro fotográfico del mantenimiento',
        subtitulo: unir([conjunto, casa, fecha]),
        intro:
          'A continuación, encontrarás las fotografías tomadas durante el mantenimiento, que muestran la limpieza ' +
          'de los paneles y la revisión de las conexiones y los equipos.',
      }),
    });
  }

  get _responsable(): string {
    const r = this.s('quien_realiza_visita');
    if (r.length > 0) return r;
    return (this.v.technician_name ?? '').trim().length === 0 ? 'No registrado' : this.v.technician_name!.trim();
  }
}

// ───────────────────────── Bitácora de construcción (interna) ─────────────────────────

/** Lo que el armador necesita de una bitácora (fila de `construction_logs`). */
export interface BitacoraLog {
  casa: string;
  contratista: string | null;
  /** `abierta` | `cerrada`. */
  status: string;
  opened_at?: string | null;
  closed_at?: string | null;
  created_at?: string | null;
}

/** Una entrada de la bitácora (fila de `construction_log_entries`). */
export interface BitacoraEntrada {
  /** Día de obra que describe la entrada (`AAAA-MM-DD`). */
  entry_date: string;
  etapa: string | null;
  clima: string | null;
  descripcion: string;
  observaciones: string | null;
  lat: number | null;
  lng: number | null;
  created_by: string | null;
  /** Momento real de digitación. */
  created_at?: string | null;
}

/** Una jornada de la bitácora con sus fotos. */
export interface BitacoraJornada {
  entry: BitacoraEntrada;
  fotos: ActaFoto[];
}

const _cmp = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

export function armarBitacora(log: BitacoraLog, jornadas: BitacoraJornada[]): ActaDoc {
  const [casa, conjunto] = partirCasa(log.casa);
  const lugar = unir([conjunto, casa]);
  const abierta = _instante(log.opened_at ?? log.created_at);
  const cerrada = log.status === 'abierta' ? null : _instante(log.closed_at);
  // Más reciente primero, como en la web.
  const orden = [...jornadas].sort((a, b) => {
    const c = _cmp(b.entry.entry_date, a.entry.entry_date);
    return c !== 0 ? c : _cmp(b.entry.created_at ?? '', a.entry.created_at ?? '');
  });
  const fechas = orden.map((j) => j.entry.entry_date).sort(_cmp);
  const periodo =
    fechas.length === 0 ? (abierta === null ? '' : fechaLarga(_fechaIsoLocal(abierta))) : rangoFechas(fechas[0], fechas[fechas.length - 1]);
  const cuando = (t: Date): string => `${fechaLarga(_fechaIsoLocal(t))} a las ${hora12(t.getHours(), t.getMinutes())}`;
  const n = orden.length;
  const cuantas =
    n === 0 ? 'Sin jornadas registradas.' : `${capital(_enLetras(n))} ${n === 1 ? 'jornada registrada' : 'jornadas registradas'}.`;
  const texto = [
    ...(abierta !== null && cerrada !== null ? [conPunto(`Abierta el ${cuando(abierta)} y cerrada el ${cuando(cerrada)}`)] : []),
    ...(abierta !== null && cerrada === null ? [`${conPunto(`Abierta el ${cuando(abierta)}`)} Sigue en curso.`] : []),
    cuantas,
  ].join(' ');

  let k = 0;
  return ActaDoc({
    marca: Marca.interna,
    chip: 'SUNNY · USO INTERNO · BITÁCORA',
    titulo: 'Bitácora de construcción',
    bajada:
      'Registro diario de la obra: actividades realizadas, condiciones del clima, pendientes y fotografías de ' +
      'cada jornada.',
    encabezado: 'SUNNY · USO INTERNO · BITÁCORA DE CONSTRUCCIÓN',
    pie: unir(['Sunny', 'Uso interno', 'Bitácora de construcción', conjunto, casa, periodo]),
    tituloPdf: unir(['Bitácora de construcción', conjunto, casa]),
    meta: [
      MetaCol('Contratista', (log.contratista ?? '').trim().length === 0 ? 'No registrado' : log.contratista!.trim(), lugar),
      MetaCol('Abierta', abierta === null ? 'No registrada' : fechaHoraLarga(abierta)),
      MetaCol('Cerrada', cerrada === null ? 'En curso' : fechaHoraLarga(cerrada)),
    ],
    resultado: [
      ResultRow({
        label: 'Estado de la bitácora',
        pill: cerrada === null ? 'ABIERTA' : 'CERRADA',
        pillTono: cerrada === null ? Tono.naranja : Tono.teal,
        text: texto,
      }),
    ],
    bloques: [
      SectionB('01', 'Registro diario'),
      orden.length === 0
        ? ParaB('Todavía no hay jornadas registradas en esta bitácora.', ParaStyle.introGris)
        : TimelineB(
            orden.map((j) => {
              const digitado = _instante(j.entry.created_at);
              const conGps = j.entry.lat !== null && j.entry.lat !== undefined && j.entry.lng !== null && j.entry.lng !== undefined;
              return TimelineEntry({
                fecha: fechaLarga(j.entry.entry_date),
                etiqueta: unir([j.entry.etapa, j.entry.clima]),
                texto: j.entry.descripcion,
                pendientes: (j.entry.observaciones ?? '').trim().length === 0 ? null : j.entry.observaciones!.trim(),
                fotos: j.fotos.map((f) => TimelinePhoto(`bit${k++}`, f.bytes)),
                pie: unir([digitado === null ? '' : `Digitado el ${fechaHoraLarga(digitado)}`, j.entry.created_by]),
                enlace: conGps ? 'Ver ubicación' : null,
                url: conGps ? `https://maps.google.com/?q=${coord5(j.entry.lat!)},${coord5(j.entry.lng!)}` : null,
              });
            }),
          ),
      InstitucionalB(institucionalInterna),
    ],
  });
}
