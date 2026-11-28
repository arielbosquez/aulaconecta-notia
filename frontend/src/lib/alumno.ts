// Lo que el alumno pide a la API (sección 11, rutas alumno/…).
//
// Estas funciones solo traen y envían datos: qué pregunta toca, cuánto tiempo
// queda, si una respuesta se acepta y cuál es la nota lo decide el servidor.
// En la modalidad NotIA la API nunca entrega el texto de la pregunta ni cuál
// alternativa es la correcta, así que el navegador no tiene cómo mostrarlos.

import { pedir } from './api';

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

export const RUTAS_ALUMNO = {
  pruebas: '/alumno/',
  preparar: (evaluacion: string) => `/alumno/preparar/?e=${encodeURIComponent(evaluacion)}`,
  prueba: (intento: string) => `/alumno/prueba/?i=${encodeURIComponent(intento)}`,
  fin: (intento: string) => `/alumno/fin/?i=${encodeURIComponent(intento)}`,
  resultados: '/alumno/resultados/',
};
