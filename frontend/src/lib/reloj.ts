// Reloj local del temporizador (sección 14.3).
//
// El tiempo oficial lo lleva el servidor. El navegador solo cuenta hacia
// atrás desde el último `restante_ms` que recibió, para que el número baje
// segundo a segundo sin preguntar a cada rato. En cada acción y cada 10
// segundos se vuelve a sincronizar, y si el servidor dice otra cosa, manda el
// servidor. Cambiar la hora del computador no cambia nada: se usa un reloj
// monótono (performance.now) y no la fecha del sistema.

/** Cada cuánto se vuelve a preguntar al servidor, aunque el alumno no haga nada. */
export const SINCRONIZAR_CADA_MS = 10_000;

/** Desde aquí el temporizador se marca como urgente (con texto, no solo color)… */
export const URGENTE_MS = 10_000;
/** …o desde el último tercio, en las preguntas cortas: si no, una de 10 s sería urgente entera. */
const URGENTE_FRACCION = 1 / 3;

// Momentos que se anuncian al lector de pantalla, una sola vez cada uno.
const ANUNCIOS_MS = [60_000, 30_000, 10_000];

export class RelojLocal {
  readonly #ahora: () => number;
  #base = 0;
  #desde = 0;

  constructor(ahora: () => number = () => performance.now()) {
    this.#ahora = ahora;
  }

  /** Toma como cierto lo que acaba de decir el servidor. */
  sincronizar(restanteMs: number): void {
    this.#base = Math.max(0, restanteMs);
    this.#desde = this.#ahora();
  }

  /** Milisegundos que quedan según la cuenta local; nunca menos de cero. */
  restante(): number {
    return Math.max(0, this.#base - (this.#ahora() - this.#desde));
  }

  agotado(): boolean {
    return this.restante() <= 0;
  }
}

/** Qué parte del tiempo total queda, entre 0 y 1 (para el anillo). */
export function fraccionRestante(restanteMs: number, totalMs: number): number {
  if (totalMs <= 0) return 0;
  return Math.min(1, Math.max(0, restanteMs / totalMs));
}

/** Si quedan los últimos segundos de la pregunta. */
export function esUrgente(restanteMs: number, totalMs: number): boolean {
  return restanteMs > 0 && restanteMs <= Math.min(URGENTE_MS, totalMs * URGENTE_FRACCION);
}

/**
 * El anuncio que corresponde al pasar de `antesMs` a `ahoraMs`, si se cruzó
 * uno de los umbrales (1 minuto, 30 y 10 segundos). Así el lector de
 * pantalla avisa pocas veces y no cada segundo.
 */
export function anuncioAlCruzar(antesMs: number, ahoraMs: number): string | null {
  for (const umbral of ANUNCIOS_MS) {
    if (antesMs > umbral && ahoraMs <= umbral && ahoraMs > 0) {
      return umbral >= 60_000 ? 'Queda 1 minuto.' : `Quedan ${umbral / 1000} segundos.`;
    }
  }
  return null;
}
