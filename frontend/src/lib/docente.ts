// Lo que el docente pide a la API (sección 11, rutas docente/…).
//
// Estas funciones solo traen y envían datos. Qué evaluaciones ve el docente,
// qué se puede cambiar y cuál es la nota de cada alumno lo decide el servidor:
// el navegador no calcula notas, puntajes ni promedios.

import { pedir } from './api';

export type Modalidad = 'NOTIA' | 'NORMAL';
export type EstadoEvaluacion = 'BORRADOR' | 'PUBLICADA' | 'CERRADA';
export type Ventana = 'BORRADOR' | 'PROXIMA' | 'ABIERTA' | 'TERMINADA';
export type EstadoIntento = 'EN_CURSO' | 'FINALIZADO' | 'EXPIRADO';

export const RUTAS_DOCENTE = {
  cursos: '/docente/',
  asignar: (evaluacion: string) => `/docente/asignar/?e=${encodeURIComponent(evaluacion)}`,
  alertas: (evaluacion: string) => `/docente/alertas/?e=${encodeURIComponent(evaluacion)}`,
  intento: (intento: string) => `/docente/intento/?i=${encodeURIComponent(intento)}`,
  resultados: (evaluacion: string) => `/docente/resultados/?e=${encodeURIComponent(evaluacion)}`,
};

export const VENTANAS = new Map<Ventana, string>([
  ['BORRADOR', 'Borrador'],
  ['PROXIMA', 'Próximamente'],
  ['ABIERTA', 'Abierta'],
  ['TERMINADA', 'Plazo terminado'],
]);

export const MODALIDADES = new Map<Modalidad, string>([
  ['NOTIA', 'NotIA (escucha)'],
  ['NORMAL', 'Normal (lee)'],
]);

export const ESTADOS_INTENTO = new Map<EstadoIntento, string>([
  ['EN_CURSO', 'En curso'],
  ['FINALIZADO', 'Terminado'],
  ['EXPIRADO', 'Terminó el plazo'],
]);

/** "Apellidos, Nombres", como en el libro de clases. */
export function nombreCompleto(persona: { nombres: string; apellidos: string }): string {
  return `${persona.apellidos}, ${persona.nombres}`;
}

/** "1 alumno", "3 alumnos". */
export function contar(cantidad: number, singular: string, plural: string): string {
  return `${cantidad} ${cantidad === 1 ? singular : plural}`;
}

// --- Portada (cursos y evaluaciones) ---------------------------------------------

export interface EvaluacionResumen {
  id: string;
  titulo: string;
  asignatura: string;
  estado: EstadoEvaluacion;
  ventana: Ventana;
  inicio: string;
  fin: string;
  asignados: number;
  en_curso: number;
  terminados: number;
  alertas_sin_revisar: number;
  avisos_pendientes: number;
}

export interface CursoDelDocente {
  id: string;
  nombre: string;
  anio: number;
  asignaturas: string[];
  evaluaciones: EvaluacionResumen[];
}

export async function listarCursos(): Promise<CursoDelDocente[]> {
  const { cursos } = await pedir<{ cursos: CursoDelDocente[] }>('/api/docente/cursos');
  return cursos;
}

/** Cabecera común de una evaluación en las pantallas del docente. */
export interface EvaluacionDocente {
  id: string;
  titulo: string;
  asignatura: string;
  curso: { id: string; nombre: string };
  estado: EstadoEvaluacion;
  ventana: Ventana;
  inicio: string;
  fin: string;
}

// --- Asignación de modalidad (CU-11) --------------------------------------------

export interface AlumnoAsignado {
  id: string;
  nombres: string;
  apellidos: string;
  modalidad: Modalidad | null;
  intento: EstadoIntento | null;
  pidio_otra_modalidad: boolean;
}

export interface Asignaciones {
  evaluacion: EvaluacionDocente;
  editable: boolean;
  alumnos: AlumnoAsignado[];
}

const rutaEvaluacion = (evaluacion: string) =>
  `/api/docente/evaluaciones/${encodeURIComponent(evaluacion)}`;

export function verAsignaciones(evaluacion: string): Promise<Asignaciones> {
  return pedir<Asignaciones>(`${rutaEvaluacion(evaluacion)}/asignaciones`);
}

/** Solo se envían el alumno y la modalidad: el sistema no guarda el motivo (Ley 21.719). */
export function guardarAsignaciones(
  evaluacion: string,
  cambios: { alumno: string; modalidad: Modalidad }[],
): Promise<Asignaciones> {
  return pedir<Asignaciones>(`${rutaEvaluacion(evaluacion)}/asignaciones`, {
    metodo: 'PUT',
    cuerpo: { asignaciones: cambios },
  });
}
