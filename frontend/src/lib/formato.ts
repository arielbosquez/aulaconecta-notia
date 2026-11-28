// Formatos para mostrar fechas, tiempos y notas como se escriben en Chile.

const ZONA = 'America/Santiago';

const FECHA_Y_HORA = new Intl.DateTimeFormat('es-CL', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: ZONA,
});

const HORA = new Intl.DateTimeFormat('es-CL', {
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: ZONA,
});

/** "18:05". */
export function hora(fecha: Date): string {
  return HORA.format(fecha);
}

/** "lunes, 30 de noviembre, 18:00" (reloj de 24 horas, como en el colegio). */
export function fechaYHora(iso: string): string {
  const fecha = new Date(iso);
  return Number.isNaN(fecha.getTime()) ? '' : FECHA_Y_HORA.format(fecha);
}

/** Milisegundos como "m:ss", redondeando hacia arriba: muestra 0:01 hasta que de verdad se acaba. */
export function minutosYSegundos(milisegundos: number): string {
  const total = Math.max(0, Math.ceil(milisegundos / 1000));
  const minutos = Math.floor(total / 60);
  const segundos = total % 60;
  return `${minutos}:${String(segundos).padStart(2, '0')}`;
}

/** Una duración en palabras, para el lector de pantalla: "1 minuto y 5 segundos". */
export function duracionEnPalabras(milisegundos: number): string {
  const total = Math.max(0, Math.ceil(milisegundos / 1000));
  const minutos = Math.floor(total / 60);
  const segundos = total % 60;
  const partes: string[] = [];
  if (minutos) partes.push(`${minutos} ${minutos === 1 ? 'minuto' : 'minutos'}`);
  if (segundos || !minutos) partes.push(`${segundos} ${segundos === 1 ? 'segundo' : 'segundos'}`);
  return partes.join(' y ');
}
