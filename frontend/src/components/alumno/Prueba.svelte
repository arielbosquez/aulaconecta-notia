<script lang="ts">
  // /alumno/prueba/?i=<id>: la pantalla de prueba (sección 14.3, CU-05 y CU-06).
  //
  // Muestra una pregunta a la vez, tal como la entrega el servidor. En NotIA
  // la pregunta llega solo como audio: el navegador nunca recibe su texto ni
  // cuál alternativa es la correcta, así que tampoco puede mostrarlos. En la
  // modalidad normal el servidor manda el texto y no hay audio.
  //
  // El servidor decide todo: qué pregunta toca, si una respuesta llegó a
  // tiempo y cuándo termina la prueba. Ante cualquier duda (una respuesta
  // rechazada, una reconexión) se vuelve a pedir `actual` y se muestra lo
  // que diga.
  import { onDestroy, onMount, tick } from 'svelte';

  import {
    cambiarVoz,
    contarRepeticion,
    enviarEventos,
    listarVoces,
    parametroUuid,
    pasar,
    pedirActual,
    responder,
    RUTAS_ALUMNO,
    type EstadoDelIntento,
    type PreguntaEnCurso,
    type Voz,
  } from '../../lib/alumno';
  import { ErrorApi, mensajeDe, pedirArchivo } from '../../lib/api';
  import { Reproductor } from '../../lib/audio';
  import { RegistroIntegridad } from '../../lib/integridad';
  import { SINCRONIZAR_CADA_MS } from '../../lib/reloj';
  import { exigirSesion, irA, RUTA_INGRESAR, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Boton from '../base/Boton.svelte';
  import Marca from '../base/Marca.svelte';
  import Alternativas from './Alternativas.svelte';
  import MarcaDeAgua from './MarcaDeAgua.svelte';
  import Ondas from './Ondas.svelte';
  import Temporizador from './Temporizador.svelte';

  type Fase = 'cargando' | 'entrada' | 'rindiendo' | 'sin_intento';

  // Respuestas del servidor que significan "la pregunta que tenías ya no
  // está": se informa y se pide la que corresponde ahora.
  const CODIGOS_DE_CAMBIO = new Set(['pregunta_no_disponible', 'tiempo_agotado']);
  const REINTENTO_SIN_CONEXION_MS = 3000;
  const TECLA_NUMERO = /^[1-6]$/;
  const TECLA_LETRA = /^[a-f]$/;

  let yo: Yo | null = $state(null);
  let fase: Fase = $state('cargando');
  let estado: EstadoDelIntento | null = $state(null);
  let elegida: string | null = $state(null);
  let ocupado = $state(false);
  let error = $state('');
  let aviso = $state('');
  let sinConexion = $state(false);
  let voces: Voz[] = $state([]);
  let voz = $state('');
  let sonando = $state(false);
  let escuchada = $state(false);
  let cargandoAudio = $state(false);
  let imagenUrl: string | null = $state(null);
  let encabezado: HTMLHeadingElement | undefined = $state();
  let fueraDePantallaCompleta = $state(false);

  let intento: string | null = null;
  let reproductor: Reproductor | null = null;
  let refActual: string | null = null;
  let reintento: ReturnType<typeof setTimeout> | undefined;
  let sincronizacion: ReturnType<typeof setInterval> | undefined;
  let registro: RegistroIntegridad | null = null;
  let estuvoEnPantallaCompleta = false;

  const pregunta = $derived(estado?.pregunta ?? null);
  const esNotia = $derived(estado?.modalidad === 'NOTIA');
  const ultimaLetra = $derived(pregunta?.alternativas.at(-1)?.letra ?? 'A');

  onMount(async () => {
    reproductor = new Reproductor((suena) => {
      sonando = suena;
      if (suena) escuchada = true;
    });
    try {
      yo = await exigirSesion('alumno');
      if (!yo) return;
      intento = parametroUuid('i');
      fase = intento ? 'entrada' : 'sin_intento';
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });

  onDestroy(() => {
    void registro?.detener();
    clearTimeout(reintento);
    clearInterval(sincronizacion);
    reproductor?.liberar();
    liberarImagen();
  });

  // --- Entrar ------------------------------------------------------------------------

  async function entrar(): Promise<void> {
    // El clic del alumno es lo que permite pedir la pantalla completa y
    // reproducir el audio sin otro clic. La primera pregunta se presenta (y
    // su tiempo empieza a correr) recién ahora, al pedir `actual`.
    if (document.fullscreenEnabled && !document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => undefined);
    }
    ocupado = true;
    error = '';
    await actualizar();
    ocupado = false;
    // Aunque el alumno no haga nada, cada 10 segundos se le pregunta al
    // servidor: si a la pregunta se le acabó el tiempo, el servidor presenta
    // la siguiente y la pantalla la muestra.
    clearInterval(sincronizacion);
    sincronizacion = setInterval(() => {
      if (!ocupado && !sinConexion) void actualizar();
    }, SINCRONIZAR_CADA_MS);
  }

  // Salir de pantalla completa queda registrado (lib/integridad.ts); aquí solo
  // se ofrece volver a ella, que el navegador permite únicamente con un clic.
  function revisarPantallaCompleta(): void {
    if (document.fullscreenElement) estuvoEnPantallaCompleta = true;
    fueraDePantallaCompleta = estuvoEnPantallaCompleta && !document.fullscreenElement;
  }

  function volverAPantallaCompleta(): void {
    document.documentElement.requestFullscreen().catch(() => undefined);
  }

  /** La cuenta local llegó a cero: el servidor dice qué sigue. */
  function alAgotarse(): void {
    if (!ocupado && !sinConexion) void actualizar();
  }

  // --- Lo que dice el servidor -------------------------------------------------------

  async function actualizar(): Promise<void> {
    if (!intento) return;
    try {
      aplicar(await pedirActual(intento));
      if (sinConexion) registro?.registrar({ tipo: 'RECONEXION' });
      sinConexion = false;
    } catch (fallo) {
      await manejarFallo(fallo, false);
    }
  }

  function aplicar(nuevo: EstadoDelIntento): void {
    if (nuevo.estado !== 'EN_CURSO' || !nuevo.pregunta) {
      terminar();
      return;
    }
    estado = nuevo;
    voz = nuevo.voz ?? '';
    fase = 'rindiendo';
    iniciarRegistro();
    if (nuevo.pregunta.ref !== refActual) {
      refActual = nuevo.pregunta.ref;
      void presentar(nuevo.pregunta);
    }
  }

  /** Desde que se presenta la primera pregunta se registran los eventos de integridad. */
  function iniciarRegistro(): void {
    const id = intento;
    if (registro || !id) return;
    registro = new RegistroIntegridad((lote, alOcultarse) => enviarEventos(id, lote, alOcultarse));
    registro.iniciar();
  }

  function terminar(): void {
    void registro?.detener();
    clearInterval(sincronizacion);
    reproductor?.liberar();
    liberarImagen();
    if (intento) irA(RUTAS_ALUMNO.fin(intento));
  }

  async function manejarFallo(fallo: unknown, reintentarActual = true): Promise<void> {
    if (fallo instanceof ErrorApi) {
      if (fallo.codigo === 'sin_conexion') {
        perderConexion();
        return;
      }
      if (fallo.estado === 401) {
        irA(RUTA_INGRESAR);
        return;
      }
      if (fallo.estado === 404 && !estado) {
        fase = 'sin_intento';
        return;
      }
      if (reintentarActual && CODIGOS_DE_CAMBIO.has(fallo.codigo)) {
        aviso = fallo.message;
        await actualizar();
        return;
      }
    }
    error = mensajeDe(fallo);
  }

  function perderConexion(): void {
    sinConexion = true;
    clearTimeout(reintento);
    reintento = setTimeout(() => void actualizar(), REINTENTO_SIN_CONEXION_MS);
  }

  // --- Una pregunta nueva --------------------------------------------------------

  async function presentar(nueva: PreguntaEnCurso): Promise<void> {
    elegida = null;
    escuchada = false;
    error = '';
    reproductor?.liberar();
    liberarImagen();
    await tick();
    // El lector de pantalla anuncia "Pregunta n de m".
    encabezado?.focus();
    if (nueva.imagen_url) void cargarImagen(nueva);
    if (nueva.audio_url) await cargarAudio(nueva);
    if (esNotia && voces.length === 0) void cargarVoces();
  }

  async function cargarAudio(de: PreguntaEnCurso): Promise<void> {
    if (!reproductor || !de.audio_url) return;
    cargandoAudio = true;
    try {
      const audio = await pedirArchivo(de.audio_url);
      if (de.ref !== refActual) return;
      reproductor.cargar(audio);
      // Si el navegador no deja reproducir solo, el alumno pulsa "Escuchar".
      await reproductor.reproducir().catch(() => undefined);
    } catch (fallo) {
      await manejarFallo(fallo);
    } finally {
      cargandoAudio = false;
    }
  }

  async function escuchar(): Promise<void> {
    if (!reproductor || !pregunta) return;
    if (!reproductor.cargado) {
      await cargarAudio(pregunta);
      return;
    }
    const esRepeticion = escuchada;
    try {
      await reproductor.reproducir();
    } catch {
      error = 'No se pudo reproducir el audio. Revisa tus audífonos e inténtalo de nuevo.';
      return;
    }
    // Solo para contarla: repetir el audio no cambia el tiempo ni la nota.
    if (esRepeticion) void contarRepeticion(pregunta.ref).catch(() => undefined);
  }

  async function cargarImagen(de: PreguntaEnCurso): Promise<void> {
    if (!de.imagen_url) return;
    try {
      const imagen = await pedirArchivo(de.imagen_url);
      if (de.ref === refActual) imagenUrl = URL.createObjectURL(imagen);
    } catch {
      // Sin imagen se puede seguir: el audio o el texto tienen la pregunta.
    }
  }

  function liberarImagen(): void {
    if (imagenUrl) URL.revokeObjectURL(imagenUrl);
    imagenUrl = null;
  }

  async function cargarVoces(): Promise<void> {
    try {
      voces = (await listarVoces()).voces;
    } catch {
      // Sin la lista se sigue con la voz elegida al empezar.
    }
  }

  async function elegirVoz(): Promise<void> {
    if (!intento || !pregunta) return;
    const anterior = estado?.voz ?? '';
    try {
      await cambiarVoz(intento, voz);
      if (estado) estado.voz = voz;
      reproductor?.liberar();
      await cargarAudio(pregunta);
    } catch (fallo) {
      voz = anterior;
      await manejarFallo(fallo);
    }
  }

  // --- Responder y pasar -------------------------------------------------------------

  async function operar(accion: () => Promise<EstadoDelIntento>): Promise<void> {
    if (ocupado) return;
    ocupado = true;
    error = '';
    aviso = '';
    // Lo pendiente sale junto con la acción, por si es la última pregunta.
    void registro?.enviarPendientes(false);
    try {
      aplicar(await accion());
    } catch (fallo) {
      await manejarFallo(fallo);
    } finally {
      ocupado = false;
    }
  }

  function enviarRespuesta(): void {
    const id = intento;
    const ref = pregunta?.ref;
    const alternativa = elegida;
    if (!id || !ref || !alternativa) return;
    void operar(() => responder(id, ref, alternativa));
  }

  function pasarPregunta(): void {
    const id = intento;
    const ref = pregunta?.ref;
    if (!id || !ref) return;
    void operar(() => pasar(id, ref));
  }

  /** 1 a 6 o A a F eligen una alternativa; Enter confirma la elegida. */
  function teclado(evento: KeyboardEvent): void {
    if (fase !== 'rindiendo' || !pregunta || ocupado) return;
    if (evento.altKey || evento.ctrlKey || evento.metaKey) return;
    const destino = evento.target instanceof Element ? evento.target : null;
    if (destino?.closest('select')) return;

    const tecla = evento.key.toLowerCase();
    let indice = -1;
    if (TECLA_NUMERO.test(tecla)) indice = Number(tecla) - 1;
    else if (TECLA_LETRA.test(tecla)) indice = tecla.charCodeAt(0) - 'a'.charCodeAt(0);
    if (indice >= 0) {
      const alternativa = pregunta.alternativas.at(indice);
      if (alternativa) {
        evento.preventDefault();
        elegida = alternativa.id;
        // El foco pasa a la alternativa elegida: así Enter la confirma, aunque
        // antes el foco estuviera en un botón como "Escuchar de nuevo".
        document
          .querySelector<HTMLInputElement>(
            `input[name="alternativa"][value="${CSS.escape(alternativa.id)}"]`,
          )
          ?.focus();
      }
      return;
    }
    // Sobre un botón, Enter ya lo pulsa: no se responde dos veces.
    if (evento.key === 'Enter' && elegida && !destino?.closest('button')) {
      evento.preventDefault();
      enviarRespuesta();
    }
  }
</script>

<svelte:window onkeydown={teclado} />
<svelte:document onfullscreenchange={revisarPantallaCompleta} />

{#if yo && (fase === 'entrada' || fase === 'rindiendo')}
  <MarcaDeAgua nombre={yo.nombre} />
{/if}

{#if fase === 'entrada'}
  <main class="entrada">
    <Marca tamano={44} />
    <h1>Todo listo</h1>
    <p>
      Al entrar se presenta la pregunta y empieza a correr su tiempo. Si ya habías empezado,
      sigues donde corresponde.
    </p>
    <p class="texto-suave">La prueba se abre en pantalla completa.</p>
    <Aviso mensaje={error} />
    <Boton {ocupado} onclick={entrar}>Entrar a la prueba</Boton>
  </main>
{:else if fase === 'rindiendo' && estado && pregunta}
  <div class="prueba">
    <header class="barra">
      <Marca tamano={32} conNombre={false} />
      <div class="progreso">
        <h1 tabindex="-1" bind:this={encabezado}>
          Pregunta {pregunta.numero} de {pregunta.total}
        </h1>
        {#if estado.ronda === 2}
          <p class="ronda">Pregunta que pasaste: tiene el tiempo que le quedaba.</p>
        {/if}
      </div>
      {#if esNotia && voces.length > 1}
        <label class="voz">
          <span>Voz</span>
          <select bind:value={voz} onchange={elegirVoz} disabled={ocupado}>
            {#each voces as opcion (opcion.id)}
              <option value={opcion.id}>{opcion.nombre}</option>
            {/each}
          </select>
        </label>
      {/if}
      <Temporizador servidor={pregunta} {alAgotarse} />
    </header>

    {#if fueraDePantallaCompleta}
      <div class="pantalla-completa" role="status">
        <p>Saliste de la pantalla completa. Quedó registrado para tu docente.</p>
        <Boton variante="secundario" onclick={volverAPantallaCompleta}>
          Volver a pantalla completa
        </Boton>
      </div>
    {/if}

    {#if sinConexion}
      <p class="conexion" role="status">
        Se perdió la conexión con el servidor. Reintentando… El tiempo de la pregunta sigue
        corriendo.
      </p>
    {/if}

    <main class="pregunta">
      {#if esNotia}
        <section class="cabina" aria-label="Audio de la pregunta">
          <span class="al-aire" class:encendido={sonando} aria-hidden="true">Al aire</span>
          <Ondas activa={sonando} tono="clara" />
          <button
            type="button"
            class="escuchar"
            aria-busy={cargandoAudio}
            disabled={cargandoAudio}
            onclick={escuchar}
          >
            <svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <path d="M4 9v6h4l5 4V5L8 9H4z" />
              <path class="curva" d="M16 8.5a5 5 0 010 7M18.5 6a8.5 8.5 0 010 12" />
            </svg>
            {escuchada ? 'Escuchar de nuevo' : 'Escuchar'}
          </button>
          <p class="ayuda">
            La pregunta solo se escucha. Puedes repetirla mientras dure su tiempo.
          </p>
        </section>
      {:else}
        <section class="enunciado" aria-label="Pregunta">
          <p>{pregunta.texto}</p>
        </section>
      {/if}

      {#if imagenUrl}
        <img class="imagen" src={imagenUrl} alt="Imagen de la pregunta" />
      {/if}

      <p class="ayuda-teclado texto-suave">
        Elige con las teclas A a {ultimaLetra} (o 1 a {pregunta.alternativas.length}) y confirma con
        Enter.
      </p>
      <Alternativas alternativas={pregunta.alternativas} bind:elegida deshabilitada={ocupado} />

      <Aviso mensaje={error || aviso} tipo={error ? 'error' : 'info'} />

      <div class="acciones">
        <Boton variante="secundario" {ocupado} onclick={pasarPregunta}>Pasar</Boton>
        <Boton deshabilitado={!elegida} {ocupado} onclick={enviarRespuesta}>Responder</Boton>
      </div>
    </main>
  </div>
{:else if fase === 'sin_intento'}
  <main class="entrada">
    <Marca tamano={44} />
    <h1>No encontramos esta prueba</h1>
    <p>Ábrela desde tu lista de pruebas.</p>
    <a href={RUTAS_ALUMNO.pruebas}>Ir a mis pruebas</a>
  </main>
{:else if error}
  <main class="entrada"><Aviso mensaje={error} /></main>
{/if}

<style>
  .entrada {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 1rem;
    max-width: 34rem;
    margin: 0 auto;
    padding: 18vh 1.5rem 3rem;
    font-size: 1.125rem;
  }

  /* Sin selección de texto dentro de la prueba: solo disuasión (sección 14.3). */
  .prueba {
    display: flex;
    flex-direction: column;
    min-height: 100vh;
    user-select: none;
  }

  .pantalla-completa {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem 1.5rem;
    padding: 0.75rem 2rem;
    background: var(--senal-suave);
    font-weight: 700;
  }

  .barra {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 1rem 1.5rem;
    padding: 1rem 2rem;
    border-bottom: 1px solid var(--linea);
    background: var(--superficie);
  }

  .progreso {
    display: flex;
    flex-direction: column;
    gap: 0.125rem;
    margin-right: auto;
  }

  .progreso h1 {
    font-size: 1.5rem;
  }

  .progreso h1:focus {
    outline: none;
  }

  .ronda {
    font-size: 0.9375rem;
    font-weight: 700;
    color: var(--al-aire-texto);
  }

  .voz {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-weight: 700;
  }

  .voz select {
    min-height: 44px;
    padding: 0 0.75rem;
    border: 2px solid var(--borde-campo);
    border-radius: var(--radio-chico);
    background: var(--superficie);
    color: var(--tinta);
    font: 400 1rem var(--letra-texto);
  }

  .conexion {
    padding: 0.75rem 2rem;
    background: var(--error-fondo);
    color: var(--error-texto);
    font-weight: 700;
  }

  .pregunta {
    display: flex;
    flex-direction: column;
    gap: 1.25rem;
    width: min(100%, 60rem);
    margin: 0 auto;
    padding: 2rem 1.5rem 3rem;
  }

  /* La cabina: oscura, como el panel del ingreso, con el letrero "Al aire". */
  .cabina {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1rem;
    padding: 1.75rem 2rem 1.5rem;
    border-radius: var(--radio-grande);
    background: var(--tinta);
    color: var(--papel);
  }

  .al-aire {
    padding: 0.25rem 0.75rem;
    border: 2px solid #4a5266;
    border-radius: 999px;
    color: #9aa3b8;
    font: 700 0.8125rem var(--letra-cifras);
    letter-spacing: 0.12em;
    text-transform: uppercase;
  }

  .al-aire.encendido {
    border-color: var(--al-aire);
    background: var(--al-aire);
    color: var(--tinta);
  }

  .escuchar {
    display: inline-flex;
    align-items: center;
    gap: 0.75rem;
    min-height: 4rem;
    padding: 0 2rem;
    border: 0;
    border-radius: 999px;
    background: var(--papel);
    color: var(--tinta);
    font: 700 1.375rem var(--letra-texto);
    cursor: pointer;
  }

  .escuchar:hover:not(:disabled) {
    background: #fff;
  }

  .escuchar:disabled {
    cursor: progress;
    opacity: 0.75;
  }

  .escuchar:focus-visible {
    outline-color: var(--papel);
  }

  .escuchar svg {
    fill: currentColor;
  }

  .escuchar .curva {
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
  }

  .ayuda {
    font-size: 0.9375rem;
    color: #c9cfdc;
  }

  .enunciado {
    padding: 1.75rem 2rem;
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  .enunciado p {
    font-size: 1.5rem;
    line-height: 1.45;
    overflow-wrap: anywhere;
  }

  .imagen {
    max-width: 100%;
    max-height: 22rem;
    align-self: center;
    border-radius: var(--radio);
  }

  .ayuda-teclado {
    font-size: 0.9375rem;
  }

  .acciones {
    display: flex;
    justify-content: space-between;
    gap: 1rem;
  }

  @media (max-width: 40rem) {
    .barra {
      padding: 0.75rem 1rem;
    }
  }
</style>
