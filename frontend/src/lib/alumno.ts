// Lo que el alumno pide a la API (sección 11, rutas alumno/…).
//
// Estas funciones solo traen y envían datos: qué pregunta toca, cuánto tiempo
// queda, si una respuesta se acepta y cuál es la nota lo decide el servidor.
// En la modalidad NotIA la API nunca entrega el texto de la pregunta ni cuál
// alternativa es la correcta, así que el navegador no tiene cómo mostrarlos.

import { ErrorApi, pedir, pedirArchivo } from './api';
import type { Evento, ResultadoEnvio } from './integridad';

export type Modalidad = 'NOTIA' | 'NORMAL';

/** En qué va una prueba asignada, según el servidor. */
export type EstadoPrueba = 'DISPONIBLE' | 'PROXIMA' | 'EN_CURSO' | 'TERMINADA' | 'VENCIDA';

export interface PruebaAsignada {
  id: string;
  titulo: string;
  asignatura: string;
  instrucciones: string;
  inicio: string;
  fin: string;
  modalidad: Modalidad;
  preguntas: number;
  estado: EstadoPrueba;
  intento: string | null;
}

// Identificadores de la API: un UUID. Revisarlo aquí es solo comodidad (un
// enlace mal copiado muestra un aviso claro); quien decide es el servidor.
const PATRON_UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** El identificador que viene en la dirección (`?e=` o `?i=`), si parece válido. */
export function parametroUuid(nombre: string): string | null {
  const valor = new URLSearchParams(window.location.search).get(nombre);
  return valor && PATRON_UUID.test(valor) ? valor.toLowerCase() : null;
}

export async function listarPruebas(): Promise<PruebaAsignada[]> {
  const { resultados } = await pedir<{ resultados: PruebaAsignada[] }>('/api/alumno/evaluaciones');
  return resultados;
}

// --- Voces y preparación (CU-07 y CU-08) ---------------------------------------

export interface Voz {
  id: string;
  nombre: string;
  muestra_url: string;
}

export interface Voces {
  voces: Voz[];
  voz_preferida: string | null;
}

export function listarVoces(): Promise<Voces> {
  return pedir<Voces>('/api/alumno/voces');
}

// Las muestras dicen siempre la misma frase fija: se descargan una vez por página.
const muestras = new Map<string, Promise<Blob>>();

/** El audio de muestra de una voz. Si la descarga falla, el próximo intento la repite. */
export function muestraDeVoz(voz: Voz): Promise<Blob> {
  let muestra = muestras.get(voz.id);
  if (!muestra) {
    muestra = pedirArchivo(voz.muestra_url);
    muestras.set(voz.id, muestra);
    muestra.catch(() => muestras.delete(voz.id));
  }
  return muestra;
}

/** Crea el intento. En NotIA la voz es obligatoria; en la modalidad normal no se envía. */
export async function iniciarPrueba(evaluacion: string, voz: string | null): Promise<string> {
  const { intento } = await pedir<{ intento: string }>(
    `/api/alumno/evaluaciones/${encodeURIComponent(evaluacion)}/iniciar`,
    { metodo: 'POST', cuerpo: voz ? { voz } : {} },
  );
  return intento;
}

/** Los dos avisos posibles: un tipo fijo, nunca un texto escrito por el alumno. */
export type TipoAviso = 'NINGUNA_VOZ_SIRVE' | 'NECESITO_OTRA_MODALIDAD';

export async function enviarAviso(evaluacion: string, tipo: TipoAviso): Promise<void> {
  await pedir('/api/alumno/solicitudes', { metodo: 'POST', cuerpo: { evaluacion, tipo } });
}

// --- La prueba en curso (sección 7.2) ----------------------------------------------

export interface AlternativaParaAlumno {
  id: string;
  letra: string;
  texto: string;
}

/** La pregunta en curso tal como la entrega el servidor. En NotIA `texto` es siempre `null`. */
export interface PreguntaEnCurso {
  ref: string;
  numero: number;
  total: number;
  tiempo_total_ms: number;
  restante_ms: number;
  alternativas: AlternativaParaAlumno[];
  audio_url: string | null;
  imagen_url: string | null;
  texto: string | null;
}

export type EstadoIntento = 'EN_CURSO' | 'FINALIZADO' | 'EXPIRADO';

export interface EstadoDelIntento {
  estado: EstadoIntento;
  modalidad: Modalidad;
  ronda: number;
  voz: string | null;
  pregunta: PreguntaEnCurso | null;
  resumen?: { respondidas: number; total: number };
}

const rutaIntento = (intento: string, accion: string) =>
  `/api/alumno/intentos/${encodeURIComponent(intento)}/${accion}`;

/** La pregunta que corresponde ahora según la hora del servidor (o el resumen, si terminó). */
export function pedirActual(intento: string): Promise<EstadoDelIntento> {
  return pedir<EstadoDelIntento>(rutaIntento(intento, 'actual'));
}

export function responder(
  intento: string,
  ref: string,
  alternativa: string,
): Promise<EstadoDelIntento> {
  return pedir<EstadoDelIntento>(rutaIntento(intento, 'responder'), {
    metodo: 'POST',
    cuerpo: { ref, alternativa_id: alternativa },
  });
}

export function pasar(intento: string, ref: string): Promise<EstadoDelIntento> {
  return pedir<EstadoDelIntento>(rutaIntento(intento, 'pasar'), {
    metodo: 'POST',
    cuerpo: { ref },
  });
}

/** Otra voz para el resto de la prueba; el tiempo de la pregunta no se reinicia. */
export async function cambiarVoz(intento: string, voz: string): Promise<void> {
  await pedir(rutaIntento(intento, 'voz'), { metodo: 'PATCH', cuerpo: { voz } });
}

/** Avisa que el alumno volvió a escuchar la pregunta (el servidor solo lo cuenta). */
export async function contarRepeticion(ref: string): Promise<void> {
  await pedir(`/api/alumno/respuestas/${encodeURIComponent(ref)}/repeticion`, { metodo: 'POST' });
}

/**
 * Envía un lote de eventos de integridad (sección 7.5) y traduce la respuesta
 * para el registro: reintentar sin conexión, dejar de enviar si la prueba
 * terminó y descartar el lote ante cualquier otro rechazo (por ejemplo, 429).
 */
export async function enviarEventos(
  intento: string,
  eventos: Evento[],
  alOcultarse: boolean,
): Promise<ResultadoEnvio> {
  try {
    await pedir(rutaIntento(intento, 'eventos'), {
      metodo: 'POST',
      cuerpo: { eventos },
      mantener: alOcultarse,
    });
    return 'registrado';
  } catch (fallo) {
    if (fallo instanceof ErrorApi) {
      if (fallo.codigo === 'sin_conexion') return 'reintentar';
      if (fallo.codigo === 'intento_terminado' || fallo.estado === 404) return 'terminado';
    }
    return 'descartar';
  }
}

// --- Notas publicadas -----------------------------------------------------------------

/** Una nota que el docente ya publicó. La nota y el porcentaje llegan como texto exacto ("6.5"). */
export interface ResultadoPublicado {
  evaluacion: { id: string; titulo: string; asignatura: string };
  nota: string | null;
  porcentaje: string | null;
  publicado_en: string;
  /** Lo decide el servidor: nota publicada, ventana cerrada y revisión permitida. */
  revision_disponible: boolean;
}

export async function listarResultados(): Promise<ResultadoPublicado[]> {
  const { resultados } = await pedir<{ resultados: ResultadoPublicado[] }>(
    '/api/alumno/resultados',
  );
  return resultados;
}

// --- Revisión de la prueba (AB#76) ------------------------------------------------------

/** Cómo le fue en cada pregunta, decidido por el servidor. */
export type ResultadoPregunta = 'CORRECTA' | 'INCORRECTA' | 'SIN_RESPUESTA' | 'ANULADA';

export interface AlternativaRevisada {
  letra: string;
  texto: string;
  marcada: boolean;
  correcta: boolean;
}

export interface PreguntaRevisada {
  numero: number;
  texto: string;
  anulada: boolean;
  corregida: boolean;
  resultado: ResultadoPregunta;
  puntaje_obtenido: number;
  puntaje_maximo: number;
  alternativas: AlternativaRevisada[];
}

export interface Revision {
  evaluacion: { id: string; titulo: string; asignatura: string };
  nota: string | null;
  porcentaje: string | null;
  puntaje_obtenido: string | null;
  puntaje_total: string | null;
  preguntas: PreguntaRevisada[];
}

/**
 * La revisión de la prueba. El servidor la entrega solo si se cumplen todas
 * las condiciones; si no, responde 404 y aquí no se muestra nada.
 */
export function verRevision(evaluacion: string): Promise<Revision> {
  return pedir<Revision>(`/api/alumno/evaluaciones/${encodeURIComponent(evaluacion)}/revision`);
}

export const RESULTADOS_PREGUNTA = new Map<ResultadoPregunta, string>([
  ['CORRECTA', 'Correcta'],
  ['INCORRECTA', 'Incorrecta'],
  ['SIN_RESPUESTA', 'Sin respuesta'],
  ['ANULADA', 'Anulada'],
]);

export const RUTAS_ALUMNO = {
  pruebas: '/alumno/',
  preparar: (evaluacion: string) => `/alumno/preparar/?e=${encodeURIComponent(evaluacion)}`,
  prueba: (intento: string) => `/alumno/prueba/?i=${encodeURIComponent(intento)}`,
  fin: (intento: string) => `/alumno/fin/?i=${encodeURIComponent(intento)}`,
  resultados: '/alumno/resultados/',
  revision: (evaluacion: string) => `/alumno/revision/?e=${encodeURIComponent(evaluacion)}`,
};
