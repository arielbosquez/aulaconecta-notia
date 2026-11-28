// Reproducción de los audios de la API (sección 14.3).
//
// El audio se descarga como Blob con fetch y se reproduce desde un objectURL
// (la CSP permite media-src 'self' blob:). Al cambiar de audio, el objectURL
// anterior se revoca: el audio de una pregunta que ya pasó no queda
// disponible en la página. Se crea solo en el navegador (en onMount), nunca
// durante el build.

export class Reproductor {
  readonly #audio: HTMLAudioElement;
  #url: string | null = null;

  /** `alCambiar` recibe `true` cuando empieza a sonar y `false` cuando se detiene. */
  constructor(alCambiar: (sonando: boolean) => void) {
    this.#audio = new Audio();
    this.#audio.preload = 'auto';
    this.#audio.addEventListener('playing', () => alCambiar(true));
    for (const evento of ['pause', 'ended', 'error', 'emptied']) {
      this.#audio.addEventListener(evento, () => alCambiar(false));
    }
  }

  get cargado(): boolean {
    return this.#url !== null;
  }

  /** Reemplaza el audio por otro, liberando el anterior. */
  cargar(audio: Blob): void {
    this.liberar();
    this.#url = URL.createObjectURL(audio);
    this.#audio.src = this.#url;
  }

  /** Reproduce desde el comienzo. Puede rechazarse si el navegador exige un clic antes. */
  async reproducir(): Promise<void> {
    if (!this.#url) return;
    this.#audio.currentTime = 0;
    await this.#audio.play();
  }

  detener(): void {
    this.#audio.pause();
  }

  /** Detiene el audio y revoca su objectURL. */
  liberar(): void {
    this.#audio.pause();
    if (this.#url) {
      this.#audio.removeAttribute('src');
      this.#audio.load();
      URL.revokeObjectURL(this.#url);
      this.#url = null;
    }
  }
}
