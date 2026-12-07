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
