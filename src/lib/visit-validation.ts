/**
 * Reglas para marcar un acta como completada. Las usan la web (antes de
 * enviar) y el servidor (PATCH /api/visits/[id]), así un acta no puede quedar
 * completada con obligatorios vacíos o sin la firma de quien la hizo.
 */
import { parseSignatureValue, type VisitTypeSchema } from './visit-schemas';

/** Estados que acepta una visita. */
export const ESTADOS_VISITA = ['draft', 'completed', 'cancelled'] as const;
export type EstadoVisita = (typeof ESTADOS_VISITA)[number];

export const esEstadoVisita = (s: unknown): s is EstadoVisita =>
  typeof s === 'string' && (ESTADOS_VISITA as readonly string[]).includes(s);

const vacio = (x: unknown): boolean => {
  if (x === undefined || x === null) return true;
  if (typeof x === 'string') return x.trim() === '';
  if (typeof x === 'number') return !Number.isFinite(x);
  if (typeof x === 'boolean') return x === false;
  // serial_list: lista de seriales; basta con que haya al menos uno.
  if (Array.isArray(x)) return x.every((s) => vacio(s));
  return false;
};

export interface DatosParaCompletar {
  casa: string | null | undefined;
  technician_name: string | null | undefined;
  form_data: Record<string, unknown> | null | undefined;
}

/**
 * Lo que falta para poder completar el acta, con el nombre que ve el técnico.
 * Lista vacía = se puede completar.
 *
 * Una firma es obligatoria cuando el nombre de su firmante lo es (la del
 * técnico o de quien elabora el acta). La del cliente sigue siendo opcional.
 */
export function faltantesParaCompletar(schema: VisitTypeSchema, visita: DatosParaCompletar): string[] {
  const fd = visita.form_data ?? {};
  const faltan: string[] = [];
  if (vacio(visita.casa)) faltan.push('Casa');
  if (vacio(visita.technician_name)) faltan.push('Técnico que realiza la visita');

  const campos = schema.sections.flatMap((s) => s.fields);
  const requerido = new Set(campos.filter((f) => f.required).map((f) => f.key));
  for (const f of campos) {
    if (f.type === 'signature') {
      if (f.nameKey && requerido.has(f.nameKey) && parseSignatureValue(fd[f.key]).kind === 'empty') faltan.push(f.label);
    } else if (f.required && vacio(fd[f.key])) {
      faltan.push(f.label);
    }
  }
  return faltan;
}

/** Mensaje corto para mostrar: los primeros faltantes y cuántos más hay. */
export function mensajeFaltantes(faltan: string[], max = 6): string {
  const lista = faltan.slice(0, max).join(', ');
  const resto = faltan.length > max ? ` y ${faltan.length - max} más` : '';
  return `Para completar el acta falta: ${lista}${resto}.`;
}

// ───────────── Revisión completa antes de completar ─────────────
// Gemela de `revisarParaCompletar` en la app (lib/domain/acta_validation.dart).
// El servidor solo exige los faltantes (faltantesParaCompletar); esto lo usa
// el formulario para no completar actas cuyo PDF afirmaría algo falso.

export interface DatosParaRevisar extends DatosParaCompletar {
  visit_type: string;
  visit_date: string | null | undefined;
}

export interface RevisionActa {
  /** Obligatorios vacíos y firmas obligatorias (misma regla del servidor). */
  faltan: string[];
  /** Datos que se contradicen: bloquean. */
  errores: string[];
  /** Raros pero posibles: se confirman. */
  avisos: string[];
}

export const bloquea = (r: RevisionActa): boolean => r.faltan.length > 0 || r.errores.length > 0;

const num = (raw: unknown): number | null => {
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null;
  const s = String(raw ?? '').trim().replace(',', '.');
  if (s === '') return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
};

const fecha = (raw: unknown): Date | null => {
  const s = String(raw ?? '').trim();
  if (s.length < 10 || !/^\d{4}-\d{2}-\d{2}/.test(s)) return null;
  const d = new Date(`${s.slice(0, 10)}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? null : d;
};

const txt = (raw: unknown): string => String(raw ?? '').trim();

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const corta = (d: Date): string => `${d.getUTCDate()} ${MESES[d.getUTCMonth()]} ${d.getUTCFullYear()}`;

const fmt = (n: number): string => (Number.isInteger(n) ? String(n) : String(n).replace('.', ','));

const seriales = (raw: unknown): string[] => (Array.isArray(raw) ? raw.map(txt).filter((s) => s !== '') : []);

export function revisarParaCompletar(schema: VisitTypeSchema, visita: DatosParaRevisar): RevisionActa {
  const fd = visita.form_data ?? {};
  const errores: string[] = [];
  const avisos: string[] = [];
  const campos = schema.sections.flatMap((s) => s.fields);
  const label = (key: string, fallback: string) => campos.find((f) => f.key === key)?.label ?? fallback;

  // Números: cantidades enteras y no negativas, porcentajes 0–100, factor de
  // potencia entre -1 y 1, duraciones positivas.
  for (const f of campos.filter((f) => f.type === 'number')) {
    const n = num(fd[f.key]);
    if (n === null) continue;
    const k = f.key;
    if (k.includes('cantidad') || k.startsWith('paneles_')) {
      if (n < 0 || !Number.isInteger(n)) errores.push(`${f.label}: debe ser un número entero (escribiste ${fmt(n)}).`);
    } else if (f.unit === '%') {
      if (n < 0 || n > 100) errores.push(`${f.label}: debe estar entre 0 y 100 % (escribiste ${fmt(n)}).`);
    } else if (k.startsWith('factor_potencia') || k.startsWith('fp_')) {
      if (Math.abs(n) > 1) errores.push(`${f.label}: el factor de potencia va de 0 a 1 (escribiste ${fmt(n)}).`);
    } else if (f.unit === 'min' || k.startsWith('aisl_')) {
      // Duraciones y datos de la prueba de aislamiento (calibre, longitud, tensión).
      if (n <= 0) errores.push(`${f.label}: debe ser mayor que 0 (escribiste ${fmt(n)}).`);
    }
  }

  // Seriales: repetidos y menos de los declarados.
  const vistos = new Map<string, string>();
  for (const f of campos.filter((f) => f.type === 'serial_list')) {
    const lista = seriales(fd[f.key]);
    for (const s of lista) {
      const norm = s.toUpperCase().replace(/\s/g, '');
      const previo = vistos.get(norm);
      if (previo !== undefined) {
        errores.push(
          previo === f.label
            ? `${f.label}: el serial ${s} está repetido.`
            : `El serial ${s} aparece en ${previo.toLowerCase()} y en ${f.label.toLowerCase()}.`,
        );
      } else {
        vistos.set(norm, f.label);
      }
    }
    const qty = f.qtyKey ? num(fd[f.qtyKey]) : null;
    if (f.qtyKey && qty !== null && qty > 0 && qty <= 100 && lista.length < qty) {
      avisos.push(`${f.label}: hay ${lista.length} de ${Math.floor(qty)} (según «${label(f.qtyKey, 'la cantidad')}»).`);
    }
  }

  const dia = fecha(visita.visit_date);
  switch (visita.visit_type) {
    case 'instalacion': {
      const ini = fecha(fd.fecha_inicio_obra);
      const fin = fecha(fd.fecha_fin_obra);
      if (ini && fin && fin < ini) {
        errores.push(`La fecha fin de obra (${corta(fin)}) es anterior a la fecha de inicio (${corta(ini)}).`);
      }
      const cant = num(fd.panel_cantidad), wp = num(fd.panel_potencia_wp), kwp = num(fd.panel_total_kwp);
      if (cant !== null && wp !== null && kwp !== null && cant > 0 && wp > 0) {
        const esperado = (cant * wp) / 1000;
        if (Math.abs(kwp - esperado) > esperado * 0.05) {
          avisos.push(
            `Total kWp instalados (${fmt(kwp)}) no coincide con ${fmt(cant)} paneles × ${fmt(wp)} Wp ` +
              `= ${fmt(Number(esperado.toFixed(2)))} kWp.`,
          );
        }
      }
      break;
    }
    case 'emergencia': {
      const reporte = fecha(fd.fecha_reporte);
      const seguimiento = fecha(fd.fecha_seguimiento);
      if (dia && reporte && reporte > dia) {
        errores.push(`La fecha del reporte (${corta(reporte)}) es posterior a la visita (${corta(dia)}).`);
      }
      if (dia && seguimiento && seguimiento < dia) {
        errores.push(`La fecha del próximo seguimiento (${corta(seguimiento)}) es anterior a la visita (${corta(dia)}).`);
      }
      const resuelto = txt(fd.resuelto);
      if (resuelto !== '' && !resuelto.startsWith('Sí') && !seguimiento) {
        avisos.push('El problema no quedó resuelto totalmente y no hay fecha de próximo seguimiento.');
      }
      if (fd.firma_cliente === true && parseSignatureValue(fd.firma_responsable).kind === 'empty') {
        errores.push(
          `Marcaste «${label('firma_cliente', 'Cliente firmó conformidad')}» pero falta la firma del responsable en sitio.`,
        );
      }
      break;
    }
    case 'comisionamiento': {
      let noCumple = 0, sinDato = 0;
      for (const f of campos.filter((f) => f.key.startsWith('item_') && f.key.endsWith('_cumple'))) {
        const val = txt(fd[f.key]);
        if (val === 'No cumple') noCumple++;
        if (val === '') sinDato++;
      }
      const estado = txt(fd.estado_final_comisionamiento);
      if (estado === 'Aprobado' && noCumple > 0) {
        errores.push(
          `Hay ${noCumple} ${noCumple === 1 ? 'punto que no cumple' : 'puntos que no cumplen'}: ` +
            'el estado final no puede ser «Aprobado». Usa «Aprobado con pendientes» o «No aprobado».',
        );
      }
      if (estado === 'Aprobado' && sinDato > 0) {
        errores.push(`Hay ${sinDato} ${sinDato === 1 ? 'punto' : 'puntos'} sin verificar: el estado final no puede ser «Aprobado».`);
      }
      // I. Pruebas de aislamiento: una prueba que no cumple tampoco deja el acta «Aprobado».
      const pruebas = [...new Set(campos.filter((f) => /^aisl_\d+_/.test(f.key)).map((f) => f.key.split('_')[1]))];
      const fallidas: string[] = [];
      for (const n of pruebas) {
        const ref = txt(fd[`aisl_${n}_referencia`]);
        const medida = txt(fd[`aisl_${n}_aislamiento_ohm`]);
        const ca = txt(fd[`aisl_${n}_cumple_aislamiento`]);
        const cc = txt(fd[`aisl_${n}_cumple_continuidad`]);
        if (ca === 'No cumple' || cc === 'No cumple') fallidas.push(n);
        const algo = campos.some((f) => f.key.startsWith(`aisl_${n}_`) && txt(fd[f.key]) !== '');
        if (algo && (ref === '' || medida === '' || ca === '' || cc === '')) {
          avisos.push(`La prueba de aislamiento ${n} está incompleta (falta referencia, valor de aislamiento o cumplimiento).`);
        }
      }
      if (estado === 'Aprobado' && fallidas.length > 0) {
        errores.push(
          `${fallidas.length === 1 ? `La prueba de aislamiento ${fallidas[0]} no cumple` : `Las pruebas de aislamiento ${fallidas.join(', ')} no cumplen`}: ` +
            'el estado final no puede ser «Aprobado».',
        );
      }
      if (estado === 'Aprobado con pendientes' && txt(fd.acciones_correctivas_pendientes) === '') {
        avisos.push('Marcaste «Aprobado con pendientes» pero no escribiste cuáles son las acciones correctivas pendientes.');
      }
      const ini = fecha(fd.fecha_comisionamiento), cierre = fecha(fd.fecha_cierre);
      if (ini && cierre && cierre < ini) {
        errores.push(`La fecha de cierre (${corta(cierre)}) es anterior a la del comisionamiento (${corta(ini)}).`);
      }
      break;
    }
    case 'abastecimiento': {
      const items = campos.filter((f) => f.key.startsWith('chk_'));
      const sin = items.filter((f) => txt(fd[f.key]) === '').length;
      if (sin > 0) avisos.push(`${sin} de ${items.length} ítems de la lista de verificación quedaron sin responder.`);
      break;
    }
    case 'om': {
      const sinBaterias = txt(fd.estado_baterias) === 'No tiene baterías';
      if (sinBaterias && num(fd.soc_baterias_pct) !== null) {
        errores.push('Indicaste «No tiene baterías» pero escribiste la carga de las baterías (SOC).');
      }
      if (txt(fd.resultado) === 'En buen estado') {
        const danados = num(fd.paneles_con_dano) ?? 0;
        const motivos = [
          danados > 0 ? `${fmt(danados)} paneles con daño` : '',
          txt(fd.sistema_operando_llegada) === 'No' ? 'el sistema no estaba operando al llegar' : '',
          ['Regular', 'Malo'].includes(txt(fd.estado_paneles)) ? `paneles en estado ${txt(fd.estado_paneles).toLowerCase()}` : '',
          !sinBaterias && ['Regular', 'Malo'].includes(txt(fd.estado_baterias))
            ? `baterías en estado ${txt(fd.estado_baterias).toLowerCase()}`
            : '',
        ].filter((m) => m !== '');
        if (motivos.length > 0) {
          errores.push(
            `El resultado no puede ser «En buen estado» con ${motivos.join(', ')}. ` +
              'Usa «Con hallazgos por corregir» o «Requiere atención técnica».',
          );
        }
      }
      const prox = fecha(fd.fecha_proximo_mantenimiento);
      if (dia && prox && prox <= dia) {
        errores.push(`El próximo mantenimiento (${corta(prox)}) debe ser posterior a esta visita (${corta(dia)}).`);
      }
      break;
    }
  }

  return { faltan: faltantesParaCompletar(schema, visita), errores, avisos };
}
