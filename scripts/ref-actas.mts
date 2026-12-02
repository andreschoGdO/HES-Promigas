// Genera las actas con los MISMOS datos de los PDF de referencia del equipo de
// diseño (Casa 108, Reserva de Pance), para compararlas página por página con
// las que produce la app. Gemelo de `sunny_visitas/tool/ref_actas.dart`.
//
//   node scripts/ref-actas.mts <carpeta de imágenes de la referencia> <salida> [1..7]
//
// Requiere Node >= 22.18 (carga los .ts quitando tipos); también corre con
// `npx tsx`. La carpeta de imágenes es la que deja
//   python tool/pdf_recursos.py <Re__Actas_Sunny-Promigas> --imagenes <carpeta>
// (firmas y fotos extraídas de los PDF de referencia). Las fuentes y los
// fondos se leen de `public/pdf/`, igual que en el navegador. Las horas de las
// firmas son de Colombia: si no se indica otra zona, se usa America/Bogota.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import * as nodeModule from 'node:module';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

process.env.TZ ??= 'America/Bogota';

// Los módulos de `src/` se importan entre sí sin extensión (así los resuelve
// Next). Node necesita la extensión: se le añade `.ts` cuando falta.
type Resolver = (specifier: string, context: unknown) => unknown;
const { registerHooks } = nodeModule as unknown as {
  registerHooks?: (hooks: { resolve: (specifier: string, context: unknown, next: Resolver) => unknown }) => void;
};
registerHooks?.({
  resolve(specifier, context, next) {
    try {
      return next(specifier, context);
    } catch (e) {
      if (/^\.{1,2}\//.test(specifier) && !/\.[cm]?[jt]s$/.test(specifier)) return next(`${specifier}.ts`, context);
      throw e;
    }
  },
});

const { findSchema } = await import('../src/lib/visit-schemas');
const { armarActa, armarBitacora } = await import('../src/lib/pdf/acta-builders');
const { ActaCanvas, PdfAssets } = await import('../src/lib/pdf/acta-canvas');
const { layoutActa } = await import('../src/lib/pdf/acta-layout');

type ActaFoto = import('../src/lib/pdf/acta-builders').ActaFoto;
type ActaVisita = import('../src/lib/pdf/acta-builders').ActaVisita;
type BitacoraJornada = import('../src/lib/pdf/acta-builders').BitacoraJornada;
type ActaDoc = import('../src/lib/pdf/acta-doc').ActaDoc;
type VisitType = import('../src/lib/visit-schemas').VisitType;
type VisitTypeSchema = import('../src/lib/visit-schemas').VisitTypeSchema;
type Datos = Record<string, unknown>;

const casa = 'Casa 108 - Reserva de Pance';
const tecnico = 'Ana María Ruiz';
const cliente = 'Carlos Gómez';
const contratista = 'Energía Solar del Valle SAS';
const fecha = '2026-11-20';
const lat = 3.33412;
const lng = -76.53915;

const args = process.argv.slice(2);
if (args.length < 2) {
  console.error('Uso: node scripts/ref-actas.mts <imágenes de la referencia> <salida> [1..7]');
  process.exit(64);
}
const imgDir = args[0];
const salida = args[1];
const solo = args.length > 2 ? args[2] : '';

const img = (nombre: string): Uint8Array => new Uint8Array(readFileSync(join(imgDir, nombre)));

const dataUrl = (nombre: string): string => `data:image/png;base64,${Buffer.from(img(nombre)).toString('base64')}`;

/** Firma certificada a la hora local indicada (la referencia está en hora de Colombia). */
const firma = (archivo: string, h: number, m: number, { gps = true }: { gps?: boolean } = {}): Datos => ({
  png: dataUrl(archivo),
  ts: new Date(2026, 10, 20, h, m).toISOString(),
  lat: gps ? lat : null,
  lng: gps ? lng : null,
});

const acta = (tipo: VisitType, formData: Datos, { visitDate }: { visitDate?: string } = {}): ActaVisita => ({
  visit_type: tipo,
  casa,
  technician_name: tecnico,
  visit_date: visitDate ?? fecha,
  form_data: formData,
  lat,
  lng,
});

const allFields = (s: VisitTypeSchema) => s.sections.flatMap((sec) => sec.fields);

const comentario = 'Aquí iría el comentario de la foto, si el responsable de la visita lo registra.';

const datosPrevia = (): Datos => ({
  nombre_conjunto: 'Reserva de Pance',
  quien_recibe_visita: cliente,
  rol_quien_recibe: 'Propietario',
  ciudad: 'Cali',
  direccion: 'Cra. 122 # 18-45, Casa 108, Pance',
  coordenadas: '3.33412, -76.53915',
  tipo_vivienda: 'Casa en conjunto cerrado',
  estrato_socioeconomico: '5',
  consumo_mes_1: '612', consumo_mes_2: '587', consumo_mes_3: '640',
  consumo_mes_4: '598', consumo_mes_5: '655', consumo_mes_6: '621',
  fecha_ultima_factura: '2026-10-15',
  operador_red: 'EMCALI',
  numero_contrato_or: '4051872',
  capacidad_transformador_kva: '75',
  nivel_tension_v: '208',
  numero_medidor: '18654327',
  tipo_medidor: 'Bifásico',
  tipo_cubierta: 'Losa concreto',
  medio_acceso_cubierta: 'Escalera fija',
  tipo_cerchas: 'No aplica (losa)',
  puntos_anclaje: 'Sí',
  area_propuesta_cubierta_m2: '42',
  presencia_sombras: 'No',
  orientacion_cardinal_cubierta: 'Sur',
  vehiculo_electrico: 'No',
  distancia_cubierta_inversor: '7',
  sistema_puesta_tierra: 'Sí',
  distancia_tablero_inversor: '19',
  proyectan_aumentar_consumos: 'Sí',
  estado_tablero_principal: 'Bueno',
  interconexion_tablero: 'Sí',
  instalacion_equipos_ubicacion: 'Cubierta',
  operador_telefonia_mejor_senal: 'Claro',
  senal_1_operador: 'Claro', senal_1_tecnologia: '4G', senal_1_dbm: '-95',
  senal_2_operador: 'Tigo', senal_2_tecnologia: '4G', senal_2_dbm: '-108',
  senal_hora: '09:41',
  tension_l1_n_v: '121.4', corriente_i1: '18.2', corriente_neutro: '3.1',
  tension_l2_n_v: '120.8', corriente_i2: '15.6', corriente_tierra: '0.2',
  tension_n_pe_v: '0.8', tension_l1_l2_v: '209.5',
  observaciones:
    'Durante la visita se identificó que la terraza técnica cuenta con cuatro unidades exteriores de aire ' +
    'acondicionado (condensadoras) ubicadas sobre el muro donde se proyecta instalar los equipos solares.\n' +
    'La losa se encuentra en buen estado y cuenta con acceso mediante escalera fija.',
  recomendaciones_instalacion:
    'Se requiere reubicar las cuatro unidades exteriores de aire acondicionado (condensadoras), actualmente ' +
    'instaladas sobre el muro de la terraza técnica donde se proyecta ubicar los equipos solares. Este ' +
    'ajuste debe realizarse antes de la instalación.',
  accion_requerida: 'Por esta razón, es necesario reubicar las condensadoras antes de iniciar la instalación.',
  aprobado: 'Aprobado',
  quien_realiza_visita: tecnico,
  firma_tecnico_nombre: tecnico,
  firma_tecnico: firma('1_p3_x18_600x200.png', 10, 42),
  firma_cliente_nombre: cliente,
  firma_cliente: firma('1_p3_x20_600x200.png', 10, 47),
});

const fotosPrevia = (): ActaFoto[] => [
  { bytes: img('1_p4_x24_905x720.png'), titulo: 'Fachada de la casa', comentario },
  { bytes: img('1_p4_x25_960x720.png'), titulo: 'Medidor eléctrico', comentario },
  { bytes: img('1_p4_x26_960x720.png'), titulo: 'Tablero de distribución', comentario },
  { bytes: img('1_p4_x27_905x720.png'), titulo: 'Tipo de cubierta', comentario },
  { bytes: img('1_p4_x28_960x720.png'), titulo: 'Cerchas identificadas', comentario },
  { bytes: img('1_p4_x29_1280x960.png'), titulo: 'Proyección ubicación de equipos', comentario },
  { bytes: img('1_p4_x30_1280x853.png'), titulo: 'Render con cotas' },
];

const datosInstalacion = (): Datos => ({
  fecha_inicio_obra: '2026-11-17',
  fecha_fin_obra: fecha,
  cliente_presente: 'Sí',
  ciudad: 'Cali',
  inv_marca: 'DEYE',
  inv_modelo: 'SUN-8K-SG01LP1-US',
  inv_cantidad: '1',
  inv_serials: ['2306178012'],
  inv_potencia_kw: '8',
  inv_ubicacion: 'Muro de la terraza técnica, costado sur',
  panel_marca: 'JA Solar',
  panel_modelo: 'JAM72S30-550/MR',
  panel_cantidad: '14',
  panel_serials: Array.from({ length: 14 }, (_, i) => `JA2309A${String(4100 + (i + 1) * 7).padStart(6, '0')}`),
  panel_potencia_wp: '550',
  panel_total_kwp: '7.7',
  configuracion_strings: '2 strings de 7 paneles en serie',
  batt_presente: 'Sí',
  batt_marca: 'Pylontech',
  batt_modelo: 'US5000',
  batt_capacidad_kwh: '4.8',
  batt_cantidad: '3',
  batt_serials: ['PPTBH02311A0417', 'PPTBH02311A0418', 'PPTBH02311A0422'],
  bms_marca: 'Pylontech',
  bms_cantidad: '1',
  bms_serials: ['PYLBMS2311A0042'],
  gateway_serial: 'PUL-000483',
  gateway_simcard: '8957 1010 0002 3110 4821',
  meter_solar_serial: 'MS-20231145',
  meter_red_serial: 'MR-20231146',
  cierre_electrico_ok: true, polaridad_dc_ok: true, aterrizaje_ok: true,
  inversor_arranca: true, gateway_online: true, app_cliente_configurada: true,
  lectura_inicial_kwh: '0.4',
  observaciones_pruebas: 'Arranque sin alarmas. Generación de 5,6 kW al momento de la prueba, con cielo despejado.',
  cliente_recibio: 'Sí',
  observaciones_cliente: 'Recibe a satisfacción. Solicita una segunda explicación de la app para su esposa.',
  pendientes: 'Ninguno.',
  quien_realiza_visita: tecnico,
  firma_tecnico_nombre: tecnico,
  firma_tecnico: firma('2_p3_x18_600x200.png', 10, 42),
  firma_cliente_nombre: cliente,
  firma_cliente: firma('2_p3_x20_600x200.png', 11, 5),
});

const fotosDe = (prefijo: string, xrefs: number[], titulos: string[], quien: string): ActaFoto[] =>
  xrefs.map((x, i) => ({
    bytes: img(`${prefijo}_x${x}_960x720.png`),
    titulo: titulos[i],
    comentario: `Aquí iría el comentario de la foto, si el responsable de ${quien} lo registra.`,
  }));

const datosEmergencia = (): Datos => ({
  reportado_por: cliente,
  fecha_reporte: '2026-11-19',
  hora_reporte: '18:40',
  urgencia: 'Media - operativo con falla',
  descripcion_falla: 'La app no muestra datos desde la tarde de ayer. El inversor sigue generando con normalidad.',
  equipo_afectado: 'Gateway Pulsar',
  codigo_falla: 'Sin código (pérdida de comunicación)',
  led_estado: 'LED de red del Pulsar apagado; pantalla del inversor en operación normal',
  diagnostico_inicial:
    'SIM sin registro en la red: la antena 4G quedó desconectada tras un mantenimiento de la cubierta. Por eso ' +
    'los datos dejaron de llegar a la app, aunque el servicio seguía generando energía.',
  acciones: 'Se reconectó y aseguró la antena 4G, se reinició el Pulsar y se verificó el reporte de datos en la plataforma.',
  repuestos_usados: 'Ninguno.',
  duracion_min: '55',
  resuelto: 'Sí, totalmente',
  requiere_repuesto: 'No',
  lectura_post_intervencion: 'Gateway en línea; datos al día en Metrum desde las 10:20 a. m.',
  resumen_cliente: 'El servicio volvió a enviar información a la plataforma de monitoreo desde las 10:20 a. m.',
  firma_cliente: true,
  quien_realiza_visita: tecnico,
  firma_tecnico_nombre: tecnico,
  firma_tecnico: firma('3_p2_x16_600x200.png', 10, 42),
  firma_responsable_nombre: cliente,
  firma_responsable: firma('3_p2_x18_600x200.png', 10, 55, { gps: false }),
});

/** Resumen automático del comisionamiento (lo que la app guarda junto al formulario). */
function comisionamientoSummary(formData: Datos): Datos {
  const totalPuntosComisionamiento = 45;
  let conformes = 0;
  let noConformes = 0;
  let noAplica = 0;
  for (const [key, val] of Object.entries(formData)) {
    if (!key.endsWith('_cumple')) continue;
    if (val === 'Cumple') conformes++;
    else if (val === 'No cumple') noConformes++;
    else if (val === 'No aplica') noAplica++;
  }
  const pct = ((conformes / totalPuntosComisionamiento) * 100).toFixed(1);
  return {
    ...formData,
    resumen_total_puntos: `${totalPuntosComisionamiento}`,
    resumen_conformes: `${conformes}`,
    resumen_no_conformes: `${noConformes}`,
    resumen_no_aplica: `${noAplica}`,
    resumen_pct_cumplimiento: `${pct}%`,
  };
}

function datosComisionamiento(s: VisitTypeSchema): Datos {
  const valores: Record<string, string> = {
    A6: '183 – 229 V', B2: 'SOC 100 %', C1: 'Transferencia en 12 ms', D2: '38 A total', D6: 'L1 21 A · L2 17 A',
    F4: '4,2 ohm', G1: '34 °C', G2: '36 °C', G3: '35 °C', G4: '33 °C', G5: '41 °C',
    G6: '29 °C', G7: '37 °C', H6: 'v2.3.1',
  };
  const data: Datos = {
    nombre_proyecto: 'Reserva de Pance',
    fecha_comisionamiento: fecha,
    cliente_usuario: cliente,
    operador_red: 'EMCALI',
    ciudad: 'Cali',
    contrato_or: '4051872',
    direccion: 'Cra. 122 # 18-45, Casa 108, Pance',
    tipo_medidor: 'Bidireccional bifásico',
    inversor_marca_modelo: 'DEYE SUN-8K-SG01LP1-US',
    potencia_nominal_inversor_kw: '8',
    capacidad_fv_kwp: '7.7',
    capacidad_baterias_kwh: '14.4',
  };
  let foto = 1;
  for (const f of allFields(s).filter((x) => x.key.endsWith('_cumple'))) {
    const id = f.key.split('_')[1];
    const estado = id.startsWith('E') ? 'No aplica' : id === 'H4' ? 'No cumple' : 'Cumple';
    data[`item_${id}_cumple`] = estado;
    data[`item_${id}_resultado`] =
      estado === 'Cumple' ? 'Conforme' : estado === 'No cumple' ? 'Faltan rótulos en el punto de desconexión' : 'La vivienda no tiene cargador de VE';
    if (valores[id] !== undefined) data[`item_${id}_valor`] = valores[id];
    if (estado === 'Cumple' && (id.startsWith('G') || id === 'A4' || id === 'C1')) data[`item_${id}_evidencia`] = `Foto ${foto++}`;
    if (estado === 'No cumple') data[`item_${id}_obs`] = 'Se instalan los rótulos en la próxima visita.';
  }
  Object.assign(data, {
    estado_final_comisionamiento: 'Aprobado con observaciones',
    observaciones_criticas: 'Ninguna que impida la operación.',
    acciones_correctivas_pendientes: 'Instalar rótulos de advertencia en el punto de desconexión (punto H4).',
    responsable_cierre: tecnico,
    fecha_cierre: '2026-11-27',
    ...Object.fromEntries(
      allFields(s)
        .filter((f) => f.key.startsWith('evid_') && f.key.endsWith('_adjunta'))
        .map((f) => [f.key, f.key.includes('remota') ? 'No' : 'Sí']),
    ),
    ...Object.fromEntries(
      allFields(s)
        .filter((f) => f.key.startsWith('evid_') && f.key.endsWith('_ref'))
        .map((f) => [f.key, f.key.includes('remota') ? '' : 'Registro fotográfico de esta acta']),
    ),
    observaciones: 'Sistema comisionado y en operación. Queda una observación menor de rotulado.',
    firma_elaboro_nombre: tecnico,
    firma_elaboro: firma('4_p3_x18_600x200.png', 11, 20),
    firma_reviso_nombre: `Luis Mora (${contratista})`,
    firma_reviso: firma('4_p3_x20_600x200.png', 11, 24),
    firma_recibio_nombre: cliente,
    firma_recibio: firma('4_p3_x22_600x200.png', 11, 30, { gps: false }),
  });
  return comisionamientoSummary(data);
}

const datosNormalizacion = (): Datos => ({
  nombre_cliente: cliente,
  motivo: 'Cumplimiento norma RETIE',
  motivo_detalle: 'Ajustes solicitados por el operador de red tras la visita de inspección previa a la legalización.',
  documento_referencia: 'Oficio GdO-2026-1187',
  estado_general: 'Bueno',
  factor_potencia_medido: '0.97',
  temperatura_inversor_c: '41',
  apriete_borneras_ok: true, limpieza_paneles_ok: true, aterrizaje_ok: true, rotulado_ok: true,
  observaciones_estado: 'Sistema operando con normalidad. Faltaban rótulos de advertencia en el punto de desconexión.',
  config_inversor_modificada: true,
  detalle_config: 'Se ajustó el límite de exportación a cero (Zero Export) según el requerimiento del operador de red.',
  firmware_actualizado: false,
  cambio_equipos: 'Ninguno.',
  rotulado_aplicado: 'Rótulos de advertencia en el tablero SSFV y en el punto de desconexión.',
  prueba_generacion_kw: '5.8',
  fp_final: '0.99',
  lectura_final_solar: '1284.6',
  lectura_final_red: '932.1',
  pruebas_ok: true,
  observaciones_pruebas: 'Sin exportación a la red durante 15 minutos de prueba con carga mínima.',
  acta_entregada: true, manual_entregado: true, capacitacion_cliente: true,
  pendientes: 'Ninguno.',
  quien_realiza_visita: tecnico,
  firma_tecnico_nombre: tecnico,
  firma_tecnico: firma('5_p2_x22_600x200.png', 10, 42),
  firma_contratista_nombre: `Luis Mora (${contratista})`,
  firma_contratista: firma('5_p2_x24_600x200.png', 11, 10),
});

const datosAbastecimiento = (s: VisitTypeSchema): Datos => ({
  nombre_proyecto: 'Reserva de Pance',
  fecha_inspeccion: fecha,
  nombre_cliente: cliente,
  operador_red: 'EMCALI',
  ciudad: 'Cali',
  cantidad_bms: '1',
  direccion: 'Cra. 122 # 18-45, Casa 108, Pance',
  cantidad_baterias: '3',
  inversor_marca_modelo: 'DEYE SUN-8K-SG01LP1-US',
  tipo_estructura: 'Coplanar sobre losa, con contrapesos',
  cantidad_paneles: '14',
  altura_cubierta: '6 m / 2 pisos',
  ...Object.fromEntries(
    allFields(s)
      .filter((f) => f.key.startsWith('chk_'))
      .map((f) => [f.key, f.key === 'chk_1_15' || f.key === 'chk_2_04' ? 'NO' : 'SI']),
  ),
  observaciones:
    'Faltan por llegar el cable de comunicaciones y el kit de rescate para altura. ' +
    'El inicio de obra se reprograma para cuando estén en sitio.',
  firma_elaboro_nombre: tecnico,
  firma_elaboro: firma('6_p2_x22_600x200.png', 10, 42),
  firma_contratista_nombre: `Luis Mora (${contratista})`,
  firma_contratista: firma('6_p2_x24_600x200.png', 10, 50),
});

const local = (dia: number, h: number, m: number): string => new Date(2026, 10, dia, h, m).toISOString();

mkdirSync(salida, { recursive: true });
const pdfDir = fileURLToPath(new URL('../public/pdf/', import.meta.url));
const assets = await PdfAssets.load(async (p) => new Uint8Array(await readFile(join(pdfDir, p))));
const sch = (t: VisitType): VisitTypeSchema => findSchema(t)!;

function escribir(n: string, doc: ActaDoc): void {
  const c = new ActaCanvas(assets, { compress: false });
  const faltan = layoutActa(c, doc);
  writeFileSync(join(salida, `${n}.pdf`), c.save({ title: doc.tituloPdf }));
  console.log(`${n}.pdf  páginas=${c.pageCount}  fotos sin pintar=${faltan}`);
}

const datosMantenimiento = (): Datos => ({
  nombre_cliente: cliente,
  ciudad: 'Cali',
  tipo_mantenimiento: 'Preventivo programado',
  cliente_presente: 'Sí',
  sistema_operando_llegada: 'Sí',
  lavado_paneles_ok: true,
  metodo_lavado: 'Agua y cepillo suave',
  paneles_lavados: '14',
  estado_paneles: 'Bueno',
  paneles_con_dano: '0',
  estructura_anclajes_ok: true,
  observaciones_paneles: 'Suciedad moderada por polvo y hojas. Sin fisuras ni puntos quemados.',
  torque_inversor_ok: true,
  torque_tablero_ok: true,
  torque_baterias_ok: true,
  torque_aplicado: '2,5 N·m en el tablero SSFV; 4 N·m en las borneras del inversor; 8 N·m en los bornes de las baterías',
  conectores_mc4_ok: true,
  cableado_ok: true,
  puesta_tierra_ok: true,
  termografia_ok: true,
  temp_tablero_c: '36',
  temp_inversor_c: '41',
  temp_conexiones_c: '38.5',
  temp_baterias_c: '29',
  temp_ambiente_c: '27',
  puntos_calientes: 'Sí',
  puntos_calientes_detalle: 'Borne de fase L1 del breaker principal del tablero SSFV a 58 °C. Se reapretó y bajó a 37 °C.',
  ventilacion_inversor_ok: true,
  firmware_revisado: true,
  estado_baterias: 'Bueno',
  soc_baterias_pct: '96',
  gateway_online: true,
  medidores_ok: true,
  potencia_generacion_kw: '5.6',
  lectura_solar_kwh: '1284.6',
  resultado: 'Con hallazgos por corregir',
  hallazgos: 'Un punto caliente en el tablero por un borne flojo, corregido durante la visita. Dos amarras plásticas de la bajante DC están resecas.',
  acciones_pendientes: 'Cambiar las amarras de la bajante DC en la próxima visita',
  fecha_proximo_mantenimiento: '2027-05-20',
  quien_realiza_visita: tecnico,
  firma_tecnico_nombre: tecnico,
  firma_tecnico: firma('5_p2_x22_600x200.png', 10, 42),
  firma_cliente_nombre: cliente,
  firma_cliente: firma('5_p2_x24_600x200.png', 11, 10, { gps: false }),
});

function generar(n: string, v: ActaVisita, fotos: ActaFoto[]): void {
  if (solo.length > 0 && solo !== n) return;
  const doc = armarActa(v, fotos, { schema: findSchema(v.visit_type as VisitType) });
  if (doc === null) {
    console.log(`${n}: sin armador para ${v.visit_type}`);
    return;
  }
  escribir(n, doc);
}

generar('1', acta('previa', datosPrevia()), fotosPrevia());
generar(
  '2',
  acta('instalacion', datosInstalacion(), { visitDate: '2026-11-17' }),
  fotosDe(
    '2_p4',
    [24, 25, 26, 27, 28, 29],
    ['Inversor instalado', 'Paneles instalados', 'Tablero conectado', 'Gateway Pulsar', 'Medidor solar', 'Medidor red'],
    'la instalación',
  ),
);
generar(
  '3',
  acta('emergencia', datosEmergencia()),
  fotosDe('3_p3', [22, 23, 24, 25], ['Equipo afectado', 'Daño visible', 'Antes de intervención', 'Durante intervención'], 'la visita'),
);
generar(
  '4',
  acta('comisionamiento', datosComisionamiento(sch('comisionamiento'))),
  (
    [
      [34, 'Fotografías de la instalación'],
      [35, 'Pantallas de configuración del inversor'],
      [36, 'Lecturas de corriente y tensión'],
      [37, 'Mediciones de batería (V y SOC)'],
    ] as [number, string][]
  ).map(([x, t]) => ({
    bytes: img(`4_p8_x${x}_960x720.png`),
    titulo: t,
    comentario: 'Aquí iría el comentario de la foto, si el responsable de la revisión lo registra.',
  })),
);
const comTec = 'Aquí iría el comentario de la foto, si el técnico lo registra.';
generar(
  '5',
  acta('normalizacion', datosNormalizacion()),
  (
    [
      [28, 'Estado inicial'],
      [29, 'Estado final'],
      [30, 'Cambios aplicados'],
      [31, 'Rotulación'],
    ] as [number, string][]
  ).map(([x, t]) => ({ bytes: img(`5_p3_x${x}_960x720.png`), titulo: t, comentario: comTec })),
);
generar(
  '6',
  acta('abastecimiento', datosAbastecimiento(sch('abastecimiento'))),
  (
    [
      [28, 'Materiales y equipos entregados'],
      [29, 'Inversor'],
      [30, 'Baterías y BMS'],
      [31, 'Estructura y accesorios'],
    ] as [number, string][]
  ).map(([x, t]) => ({ bytes: img(`6_p3_x${x}_960x720.png`), titulo: t, comentario: comTec })),
);

generar(
  '8',
  acta('om', datosMantenimiento()),
  (
    [
      [28, 'Paneles antes del lavado'],
      [29, 'Paneles después del lavado'],
      [30, 'Torque de borneras'],
      [31, 'Termografía del tablero'],
    ] as [number, string][]
  ).map(([x, t]) => ({ bytes: img(`5_p3_x${x}_960x720.png`), titulo: t })),
);
generar(
  '9',
  acta(
    'instalacion',
    {
      ...datosInstalacion(),
      elec_nevera: true,
      elec_lavadora: true,
      elec_aire: true,
      elec_aire_cantidad: '4',
      elec_microondas: true,
      elec_televisor: true,
      elec_otros: 'Jacuzzi con calentador eléctrico',
    },
    { visitDate: '2026-11-17' },
  ),
  [],
);

generar(
  '10',
  acta('previa', {
    ...datosPrevia(),
    elec_nevera: true,
    elec_congelador: true,
    elec_lavadora: true,
    elec_aire: true,
    elec_aire_cantidad: '2',
    elec_aire_tipo: 'Inverter',
    elec_ducha: true,
    elec_microondas: true,
    elec_televisor: true,
    elec_computador: true,
    elec_otros: 'Jacuzzi con calentador eléctrico',
    vehiculo_electrico: 'Sí',
    ve_tipo_cargador: 'Cargador de pared nivel 2',
    ve_potencia_cargador_kw: '7.4',
    ve_horario_carga: 'Noche',
  }),
  fotosPrevia(),
);

if (solo.length === 0 || solo === '7') {
  const log = {
    id: 'b1',
    casa,
    contratista,
    status: 'cerrada',
    opened_by: 'ana.ruiz@ejemplo.co',
    opened_at: local(17, 8, 5),
    closed_at: local(20, 16, 10),
  };
  const j = (dia: number, etapa: string, clima: string, desc: string, fotos: string[], obs: string | null = null): BitacoraJornada => ({
    entry: {
      entry_date: `2026-11-${dia}`,
      etapa,
      clima,
      descripcion: desc,
      observaciones: obs,
      lat,
      lng,
      created_by: 'ana.ruiz@ejemplo.co',
      created_at: local(dia, 16, 30),
    },
    fotos: fotos.map((f) => ({ bytes: img(f), titulo: '' })),
  });
  const doc = armarBitacora(log, [
    j(20, 'Puesta en marcha', 'Soleado', 'Arranque del inversor y pruebas de operación. Gateway en línea y app del cliente configurada.', [
      '7_p1_x13_960x720.png',
    ]),
    j(
      19,
      'Cableado DC',
      'Parcialmente nublado',
      'Tendido de los dos strings y bajante DC hasta el inversor. Conexión del banco de baterías.',
      ['7_p1_x15_960x720.png', '7_p1_x16_960x720.png'],
      'Falta marquillar los conductores en el tablero SSFV.',
    ),
    j(18, 'Instalación de paneles', 'Lluvia', 'Se instalaron 10 de los 14 paneles. Se suspendió a las 3 p. m. por lluvia.', ['7_p2_x27_960x720.png'], 'Quedan 4 paneles por montar.'),
    j(17, 'Estructura de montaje', 'Soleado', 'Replanteo sobre la losa y montaje de la estructura coplanar con contrapesos.', ['7_p2_x28_960x720.png']),
  ]);
  escribir('7', doc);
}
