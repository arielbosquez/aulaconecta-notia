// Lo que el docente pide a la API (sección 11, rutas docente/…).
//
// Estas funciones solo traen y envían datos. Qué evaluaciones ve el docente,
// qué se puede cambiar y cuál es la nota de cada alumno lo decide el servidor:
// el navegador no calcula notas, puntajes ni promedios.

import { pedir, pedirArchivo } from './api';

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

// --- Alertas e intentos (CU-12 y CU-14) -----------------------------------------

export const EVENTOS = new Map<string, string>([
  ['SALIO_DE_PESTANA', 'Salió de la pestaña'],
  ['VOLVIO_A_PESTANA', 'Volvió a la pestaña'],
  ['PERDIO_FOCO', 'La ventana perdió el foco'],
  ['RECUPERO_FOCO', 'La ventana recuperó el foco'],
  ['SALIO_DE_PANTALLA_COMPLETA', 'Salió de pantalla completa'],
  ['INTENTO_COPIAR', 'Intentó copiar'],
  ['INTENTO_CORTAR', 'Intentó cortar'],
  ['INTENTO_PEGAR', 'Intentó pegar'],
  ['CLIC_DERECHO', 'Clic derecho'],
  ['TECLA_IMPRIMIR_PANTALLA', 'Tecla Imprimir Pantalla'],
  ['RECONEXION', 'Se reconectó'],
]);

export const AVISOS = new Map<string, string>([
  ['NINGUNA_VOZ_SIRVE', 'Ninguna voz le acomoda'],
  ['NECESITO_OTRA_MODALIDAD', 'Necesita otra modalidad'],
]);

export const ESTADOS_PREGUNTA = new Map<string, string>([
  ['NO_VISTA', 'No vista'],
  ['EN_CURSO', 'En curso'],
  ['PASADA', 'Pasada'],
  ['RESPONDIDA', 'Respondida'],
  ['SIN_TIEMPO', 'Sin tiempo'],
]);

export interface Persona {
  id: string;
  nombres: string;
  apellidos: string;
}

export interface IntentoConAlertas {
  id: string;
  alumno: Persona;
  estado: EstadoIntento;
  modalidad: Modalidad;
  iniciado_en: string;
  finalizado_en: string | null;
  reabierto_en: string | null;
  alertas: number;
  alertas_sin_revisar: number;
  ultima_alerta: string | null;
  por_tipo: Record<string, number>;
}

export interface Alertas {
  evaluacion: EvaluacionDocente;
  intentos: IntentoConAlertas[];
  avisos: { id: string; alumno: Persona; tipo: string; creado_en: string }[];
}

export function verAlertas(evaluacion: string): Promise<Alertas> {
  return pedir<Alertas>(`${rutaEvaluacion(evaluacion)}/alertas`);
}

/** "Intentó copiar (2), Salió de la pestaña (1)", de más a menos frecuente. */
export function resumenDeTipos(porTipo: Record<string, number>): string {
  return Object.entries(porTipo)
    .sort(([, a], [, b]) => b - a)
    .map(([tipo, cantidad]) => `${EVENTOS.get(tipo) ?? tipo} (${cantidad})`)
    .join(', ');
}

export interface PreguntaDelIntento {
  ref: string;
  numero: number;
  orden: number;
  texto: string;
  anulada: boolean;
  estado: string;
  tiempo_segundos: number;
  segundos_usados: string;
  repeticiones_audio: number;
  correcta: boolean | null;
  reabrible: boolean;
}

export interface EventoDelIntento {
  tipo: string;
  registrado_en: string;
  duracion_ms: number | null;
  pregunta: number | null;
  alerta: boolean;
  revisado: boolean;
}

export interface DetalleIntento {
  id: string;
  evaluacion: EvaluacionDocente;
  alumno: Persona;
  estado: EstadoIntento;
  modalidad: Modalidad;
  voz: string | null;
  iniciado_en: string;
  finalizado_en: string | null;
  reabierto_en: string | null;
  reabierto_por: string | null;
  se_puede_reabrir: boolean;
  preguntas: PreguntaDelIntento[];
  eventos: EventoDelIntento[];
}

const rutaIntento = (intento: string) => `/api/docente/intentos/${encodeURIComponent(intento)}`;

export function verIntento(intento: string): Promise<DetalleIntento> {
  return pedir<DetalleIntento>(rutaIntento(intento));
}

export async function marcarRevisadas(intento: string): Promise<number> {
  const { revisados } = await pedir<{ revisados: number }>(`${rutaIntento(intento)}/revisar`, {
    metodo: 'POST',
    cuerpo: {},
  });
  return revisados;
}

/** Reabre las preguntas elegidas. El tiempo de cada una lo repone el servidor, completo. */
export function reabrir(intento: string, respuestas: string[]): Promise<DetalleIntento> {
  return pedir<DetalleIntento>(`${rutaIntento(intento)}/reabrir`, {
    metodo: 'POST',
    cuerpo: { respuestas },
  });
}

// --- Resultados y notas (CU-13) -------------------------------------------------

export type EstadoResultado = 'PENDIENTE' | 'CALCULADO' | 'SIN_NOTA' | 'PUBLICADO';

export const ESTADOS_RESULTADO = new Map<EstadoResultado, string>([
  ['PENDIENTE', 'Pendiente'],
  ['CALCULADO', 'Por publicar'],
  ['SIN_NOTA', 'Sin nota'],
  ['PUBLICADO', 'Publicada'],
]);

export interface ResultadoDeAlumno extends Persona {
  modalidad: Modalidad;
  intento: { id: string; estado: EstadoIntento } | null;
  estado: EstadoResultado;
  puntaje_obtenido: string | null;
  puntaje_total: string | null;
  porcentaje: string | null;
  nota: string | null;
  publicado_en: string | null;
}

export interface AlternativaConConteo {
  id: string;
  letra: string;
  texto: string;
  es_correcta: boolean;
  elegida_por: number;
}

export interface PreguntaConResultados {
  id: string;
  orden: number;
  texto: string;
  puntaje: number;
  tiempo_segundos: number;
  anulada: boolean;
  respondidas: number;
  sin_responder: number;
  correctas: number;
  logro: string | null;
  alternativas: AlternativaConConteo[];
}

export interface Resultados {
  evaluacion: EvaluacionDocente & {
    exigencia: number;
    nota_minima: string;
    nota_maxima: string;
    revision_permitida: boolean;
  };
  resumen: {
    asignados: number;
    terminados: number;
    en_curso: number;
    por_publicar: number;
    publicados: number;
    sin_nota: number;
    pendientes: number;
    promedio: string | null;
  };
  alumnos: ResultadoDeAlumno[];
  preguntas: PreguntaConResultados[];
  publicados_ahora?: number;
}

export function verResultados(evaluacion: string): Promise<Resultados> {
  return pedir<Resultados>(`${rutaEvaluacion(evaluacion)}/resultados`);
}

const rutaPregunta = (pregunta: string) => `/api/docente/preguntas/${encodeURIComponent(pregunta)}`;

/** Anula (o rehabilita) una pregunta. El servidor recalcula todas las notas. */
export function anularPregunta(pregunta: string, anulada: boolean): Promise<Resultados> {
  return pedir<Resultados>(`${rutaPregunta(pregunta)}/anular`, {
    metodo: 'POST',
    cuerpo: { anulada },
  });
}

/** Cambia la alternativa correcta. El servidor recalcula todas las notas. */
export function corregirPregunta(pregunta: string, alternativa: string): Promise<Resultados> {
  return pedir<Resultados>(`${rutaPregunta(pregunta)}/corregir`, {
    metodo: 'POST',
    cuerpo: { alternativa_correcta: alternativa },
  });
}

export function marcarSinNota(
  evaluacion: string,
  alumno: string,
  sinNota: boolean,
): Promise<Resultados> {
  return pedir<Resultados>(
    `${rutaEvaluacion(evaluacion)}/alumnos/${encodeURIComponent(alumno)}/sin-nota`,
    { metodo: 'POST', cuerpo: { sin_nota: sinNota } },
  );
}

/**
 * Permite (o deja de permitir) que los alumnos revisen su prueba. El servidor
 * la muestra solo con la nota publicada y la ventana cerrada para todos.
 */
export function permitirRevision(evaluacion: string, permitida: boolean): Promise<Resultados> {
  return pedir<Resultados>(`${rutaEvaluacion(evaluacion)}/revision`, {
    metodo: 'POST',
    cuerpo: { permitida },
  });
}

export function publicarNotas(evaluacion: string): Promise<Resultados> {
  return pedir<Resultados>(`${rutaEvaluacion(evaluacion)}/publicar-notas`, {
    metodo: 'POST',
    cuerpo: {},
  });
}

/**
 * Descarga la planilla de notas. El servidor la arma y la protege contra
 * inyección de fórmulas; aquí solo se guarda el archivo con el nombre que
 * el navegador le pone a la descarga.
 */
export async function descargarCsv(evaluacion: string, nombre: string): Promise<void> {
  const archivo = await pedirArchivo(`${rutaEvaluacion(evaluacion)}/resultados.csv`);
  const url = URL.createObjectURL(archivo);
  try {
    const enlace = document.createElement('a');
    enlace.href = url;
    enlace.download = nombre;
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
  } finally {
    // Se libera después de que el navegador tomó el archivo.
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
