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

/** "lunes, 30 de noviembre, 18:00" (reloj de 24 horas, como en el colegio). */
export function fechaYHora(iso: string): string {
  const fecha = new Date(iso);
  return Number.isNaN(fecha.getTime()) ? '' : FECHA_Y_HORA.format(fecha);
}
