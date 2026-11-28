// Registro de eventos de integridad durante la prueba (sección 14.3 y 7.5).
//
// Escucha lo que pasa en el navegador (salir de la pestaña, perder el foco,
// salir de pantalla completa, intentar copiar, cortar o pegar, el clic
// derecho y la tecla Imprimir Pantalla), lo agrupa y lo envía al servidor.
// Solo viaja el tipo (de la lista cerrada) y, al volver, cuánto duró la
// ausencia: la hora y la pregunta las pone el servidor. Los eventos sirven
// para que el docente revise; no deciden nada ni acusan a nadie.
//
// Envío: en lotes cada pocos segundos y, al ocultarse o cerrarse la página,
// de inmediato con fetch y keepalive (no con navigator.sendBeacon, que no
// puede mandar la cabecera X-CSRFToken que la API exige; sección 7.5).
//
// Copiar, cortar, pegar y el menú contextual se bloquean dentro de la prueba,
// pero es solo disuasión: una página web no puede impedir una captura de
// pantalla ni que alguien grabe con otro dispositivo (sección 2).

export type TipoEvento =
  | 'SALIO_DE_PESTANA'
  | 'VOLVIO_A_PESTANA'
  | 'PERDIO_FOCO'
  | 'RECUPERO_FOCO'
  | 'SALIO_DE_PANTALLA_COMPLETA'
  | 'INTENTO_COPIAR'
  | 'INTENTO_CORTAR'
  | 'INTENTO_PEGAR'
  | 'CLIC_DERECHO'
  | 'TECLA_IMPRIMIR_PANTALLA'
  | 'RECONEXION';

export interface Evento {
  tipo: TipoEvento;
  duracion_ms?: number | undefined;
}

/** Lo que hace el servidor con un lote. */
export type ResultadoEnvio = 'registrado' | 'reintentar' | 'descartar' | 'terminado';

// La API acepta hasta 20 eventos por envío y 60 por minuto por intento
// (sección 11). El navegador se queda bajo ese límite para no perder un lote
// completo con un 429.
export const EVENTOS_POR_ENVIO = 20;
export const EVENTOS_POR_MINUTO = 50;
export const ENVIAR_CADA_MS = 5_000;
const UN_MINUTO_MS = 60_000;
// La tecla Imprimir Pantalla puede llegar como keydown y keyup: cuenta una vez.
const REPETICION_TECLA_MS = 1_000;
// Una ausencia nunca se informa como más larga que esto (el máximo de la API es un día).
const DURACION_MAXIMA_MS = 24 * 60 * 60 * 1000;

/**
 * Los eventos que esperan su envío. Respeta el límite por minuto (los que
 * pasen de él se descartan y se cuentan) y entrega lotes del tamaño que
 * acepta la API.
 */
export class ColaDeEventos {
  readonly #ahora: () => number;
  #pendientes: Evento[] = [];
  #aceptados: number[] = [];
  descartados = 0;

  constructor(ahora: () => number = () => Date.now()) {
    this.#ahora = ahora;
  }

  get cantidad(): number {
    return this.#pendientes.length;
  }

  /** Agrega un evento; devuelve `false` si se descartó por el límite por minuto. */
  agregar(evento: Evento): boolean {
    const ahora = this.#ahora();
    this.#aceptados = this.#aceptados.filter((momento) => ahora - momento < UN_MINUTO_MS);
    if (this.#aceptados.length >= EVENTOS_POR_MINUTO) {
      this.descartados += 1;
      return false;
    }
    this.#aceptados.push(ahora);
    this.#pendientes.push(evento);
    return true;
  }

  /** Saca el siguiente lote (hasta 20 eventos, en orden). */
  tomarLote(): Evento[] {
    return this.#pendientes.splice(0, EVENTOS_POR_ENVIO);
  }

  /** Devuelve un lote que no se pudo enviar al comienzo de la cola. */
  devolver(lote: Evento[]): void {
    this.#pendientes = [...lote, ...this.#pendientes];
  }

  vaciar(): void {
    this.#pendientes = [];
  }
}

/** Mide cuánto duró una ausencia (pestaña oculta, ventana sin foco). */
export class Ausencia {
  readonly #ahora: () => number;
  #desde: number | null = null;

  constructor(ahora: () => number) {
    this.#ahora = ahora;
  }

  get abierta(): boolean {
    return this.#desde !== null;
  }

  empezar(): void {
    this.#desde ??= this.#ahora();
  }

  /** Cierra la ausencia y devuelve su duración en ms, o `undefined` si no había una. */
  terminar(): number | undefined {
    if (this.#desde === null) return undefined;
    const duracion = Math.round(this.#ahora() - this.#desde);
    this.#desde = null;
    return Math.min(DURACION_MAXIMA_MS, Math.max(0, duracion));
  }
}

/** Lo que el registro necesita del navegador. En las pruebas se reemplaza. */
export interface Entorno {
  documento: EventTarget & {
    visibilityState: DocumentVisibilityState;
    fullscreenElement: Element | null;
  };
  ventana: EventTarget;
  ahora: () => number;
  programar: (accion: () => void, cadaMs: number) => () => void;
}

function entornoDelNavegador(): Entorno {
  return {
    documento: document,
    ventana: window,
    ahora: () => performance.now(),
    programar: (accion, cadaMs) => {
      const id = setInterval(accion, cadaMs);
      return () => clearInterval(id);
    },
  };
}

export class RegistroIntegridad {
  readonly #enviar: (lote: Evento[], alOcultarse: boolean) => Promise<ResultadoEnvio>;
  readonly #entorno: Entorno;
  readonly #cola: ColaDeEventos;
  readonly #pestana: Ausencia;
  readonly #foco: Ausencia;
  #enPantallaCompleta = false;
  #ultimaTecla = -Infinity;
  #enviando = false;
  #activo = false;
  #terminado = false;
  #detenerTemporizador: (() => void) | null = null;
  readonly #quitar: (() => void)[] = [];

  /**
   * `enviar` manda un lote a la API (con keepalive si `alOcultarse`) y dice
   * qué pasó con él.
   */
  constructor(
    enviar: (lote: Evento[], alOcultarse: boolean) => Promise<ResultadoEnvio>,
    entorno: Entorno = entornoDelNavegador(),
  ) {
    this.#enviar = enviar;
    this.#entorno = entorno;
    this.#cola = new ColaDeEventos(entorno.ahora);
    this.#pestana = new Ausencia(entorno.ahora);
    this.#foco = new Ausencia(entorno.ahora);
  }

  /** Eventos que esperan su envío (para las pruebas y para depurar). */
  get pendientes(): number {
    return this.#cola.cantidad;
  }

  iniciar(): void {
    if (this.#activo || this.#terminado) return;
    this.#activo = true;
    const { documento, ventana } = this.#entorno;
    this.#enPantallaCompleta = documento.fullscreenElement !== null;

    this.#escuchar(documento, 'visibilitychange', () => {
      if (documento.visibilityState === 'hidden') {
        this.#pestana.empezar();
        this.registrar({ tipo: 'SALIO_DE_PESTANA' });
        // La página puede no volver: lo pendiente sale ahora, con keepalive.
        void this.enviarPendientes(true);
      } else if (this.#pestana.abierta) {
        this.registrar({ tipo: 'VOLVIO_A_PESTANA', duracion_ms: this.#pestana.terminar() });
      }
    });
    this.#escuchar(ventana, 'blur', () => {
      this.#foco.empezar();
      this.registrar({ tipo: 'PERDIO_FOCO' });
    });
    this.#escuchar(ventana, 'focus', () => {
      if (this.#foco.abierta) {
        this.registrar({ tipo: 'RECUPERO_FOCO', duracion_ms: this.#foco.terminar() });
      }
    });
    this.#escuchar(documento, 'fullscreenchange', () => {
      const dentro = documento.fullscreenElement !== null;
      if (this.#enPantallaCompleta && !dentro) {
        this.registrar({ tipo: 'SALIO_DE_PANTALLA_COMPLETA' });
      }
      this.#enPantallaCompleta = dentro;
    });
    this.#bloquear(documento, 'copy', 'INTENTO_COPIAR');
    this.#bloquear(documento, 'cut', 'INTENTO_CORTAR');
    this.#bloquear(documento, 'paste', 'INTENTO_PEGAR');
    this.#bloquear(documento, 'contextmenu', 'CLIC_DERECHO');
    const imprimirPantalla = (evento: Event) => {
      if ((evento as KeyboardEvent).key !== 'PrintScreen') return;
      const ahora = this.#entorno.ahora();
      if (ahora - this.#ultimaTecla < REPETICION_TECLA_MS) return;
      this.#ultimaTecla = ahora;
      this.registrar({ tipo: 'TECLA_IMPRIMIR_PANTALLA' });
    };
    this.#escuchar(ventana, 'keydown', imprimirPantalla);
    this.#escuchar(ventana, 'keyup', imprimirPantalla);
    this.#escuchar(ventana, 'pagehide', () => void this.enviarPendientes(true));

    this.#detenerTemporizador = this.#entorno.programar(
      () => void this.enviarPendientes(false),
      ENVIAR_CADA_MS,
    );
  }

  /** Deja de escuchar y envía lo pendiente. */
  async detener(): Promise<void> {
    this.#dejarDeEscuchar();
    await this.enviarPendientes(false);
  }

  /** Agrega un evento a la cola. Lo usa también la pantalla (por ejemplo, RECONEXION). */
  registrar(evento: Evento): void {
    if (this.#terminado) return;
    // Solo el tipo y, si hay, la duración: nada más viaja al servidor.
    const { tipo, duracion_ms } = evento;
    this.#cola.agregar(duracion_ms === undefined ? { tipo } : { tipo, duracion_ms });
  }

  /** Envía los lotes pendientes. Con `alOcultarse`, la petición sobrevive al cierre de la página. */
  async enviarPendientes(alOcultarse: boolean): Promise<void> {
    if (this.#enviando && !alOcultarse) return;
    this.#enviando = true;
    try {
      while (this.#cola.cantidad > 0 && !this.#terminado) {
        const lote = this.#cola.tomarLote();
        let resultado: ResultadoEnvio;
        try {
          resultado = await this.#enviar(lote, alOcultarse);
        } catch {
          resultado = 'reintentar';
        }
        if (resultado === 'reintentar') {
          // Sin conexión: el lote vuelve a la cola y sale en el próximo envío.
          this.#cola.devolver(lote);
          return;
        }
        if (resultado === 'terminado') {
          // La prueba ya terminó: no hay a qué asociar más eventos.
          this.#terminado = true;
          this.#cola.vaciar();
          this.#dejarDeEscuchar();
        }
        // 'descartar' (por ejemplo, un 429): ese lote no se reintenta.
      }
    } finally {
      this.#enviando = false;
    }
  }

  #escuchar(objetivo: EventTarget, tipo: string, manejador: (evento: Event) => void): void {
    objetivo.addEventListener(tipo, manejador);
    this.#quitar.push(() => objetivo.removeEventListener(tipo, manejador));
  }

  #bloquear(objetivo: EventTarget, tipo: string, evento: TipoEvento): void {
    this.#escuchar(objetivo, tipo, (ocurrido) => {
      ocurrido.preventDefault();
      this.registrar({ tipo: evento });
    });
  }

  #dejarDeEscuchar(): void {
    this.#activo = false;
    this.#detenerTemporizador?.();
    this.#detenerTemporizador = null;
    for (const quitar of this.#quitar.splice(0)) quitar();
  }
}
