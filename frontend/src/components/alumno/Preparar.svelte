<script lang="ts">
  // /alumno/preparar/?e=<id>: antes de empezar. Instrucciones del docente,
  // reglas de la prueba, elección de la voz con sus muestras (CU-07) y los
  // dos avisos al docente (CU-08). El tiempo no corre todavía: la primera
  // pregunta se presenta recién al entrar a la prueba.
  //
  // Las muestras dicen siempre la misma frase fija, que no es de ninguna
  // prueba: escucharlas no adelanta ninguna pregunta.
  import { onDestroy, onMount } from 'svelte';

  import {
    enviarAviso,
    iniciarPrueba,
    listarPruebas,
    listarVoces,
    muestraDeVoz,
    parametroUuid,
    RUTAS_ALUMNO,
    type PruebaAsignada,
    type TipoAviso,
    type Voz,
  } from '../../lib/alumno';
  import { ErrorApi, mensajeDe } from '../../lib/api';
  import { Reproductor } from '../../lib/audio';
  import { fechaYHora } from '../../lib/formato';
  import { exigirSesion, irA, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Boton from '../base/Boton.svelte';
  import Encabezado from './Encabezado.svelte';
  import Ondas from './Ondas.svelte';

  const AVISOS: { tipo: TipoAviso; texto: string; soloNotia: boolean }[] = [
    { tipo: 'NINGUNA_VOZ_SIRVE', texto: 'Ninguna voz me acomoda', soloNotia: true },
    { tipo: 'NECESITO_OTRA_MODALIDAD', texto: 'Necesito otra modalidad', soloNotia: false },
  ];

  let yo: Yo | null = $state(null);
  let prueba: PruebaAsignada | null = $state(null);
  let noEncontrada = $state(false);
  let voces: Voz[] = $state([]);
  let vozElegida: string | null = $state(null);
  let sonando: string | null = $state(null);
  let cargandoMuestra: string | null = $state(null);
  let error = $state('');
  let errorMuestra = $state('');
  let empezando = $state(false);
  let avisosEnviados: TipoAviso[] = $state([]);
  let avisoEnCurso: TipoAviso | null = $state(null);
  let mensajeAviso = $state('');
  let avisoFallido = $state(false);

  let reproductor: Reproductor | null = null;
  let vozCargada: string | null = null;

  const esNotia = $derived(prueba?.modalidad === 'NOTIA');
  const avisos = $derived(AVISOS.filter((aviso) => esNotia || !aviso.soloNotia));

  onMount(async () => {
    // Qué voz suena lo dicen los eventos del audio, no el clic: así el
    // estado no queda pegado si la reproducción falla o termina.
    reproductor = new Reproductor((suena) => {
      sonando = suena ? vozCargada : null;
    });
    try {
      yo = await exigirSesion('alumno');
      if (!yo) return;
      const id = parametroUuid('e');
      const pruebas = await listarPruebas();
      prueba = pruebas.find((candidata) => candidata.id === id) ?? null;
      if (!prueba) {
        noEncontrada = true;
        return;
      }
      if (prueba.modalidad === 'NOTIA' && prueba.estado === 'DISPONIBLE') {
        const respuesta = await listarVoces();
        voces = respuesta.voces;
        vozElegida = respuesta.voz_preferida;
      }
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });

  onDestroy(() => reproductor?.liberar());

  async function escucharMuestra(voz: Voz): Promise<void> {
    if (!reproductor) return;
    errorMuestra = '';
    if (sonando === voz.id) {
      reproductor.detener();
      return;
    }
    try {
      if (vozCargada !== voz.id) {
        cargandoMuestra = voz.id;
        reproductor.cargar(await muestraDeVoz(voz));
        vozCargada = voz.id;
      }
      await reproductor.reproducir();
    } catch (fallo) {
      errorMuestra = fallo instanceof ErrorApi ? fallo.message : 'No se pudo reproducir la muestra.';
    } finally {
      cargandoMuestra = null;
    }
  }

  async function empezar(): Promise<void> {
    if (!prueba) return;
    error = '';
    if (esNotia && !vozElegida) {
      error = 'Elige la voz que leerá tus preguntas.';
      return;
    }
    empezando = true;
    reproductor?.detener();
    try {
      const intento = await iniciarPrueba(prueba.id, esNotia ? vozElegida : null);
      irA(RUTAS_ALUMNO.prueba(intento));
    } catch (fallo) {
      if (fallo instanceof ErrorApi && fallo.codigo === 'intento_existente') {
        // Ya la había empezado (otra pestaña, un doble clic): se retoma esa.
        const actual = (await listarPruebas()).find((candidata) => candidata.id === prueba?.id);
        if (actual?.intento) {
          irA(RUTAS_ALUMNO.prueba(actual.intento));
          return;
        }
      }
      error = fallo instanceof ErrorApi ? (fallo.errorDe('voz') ?? fallo.message) : mensajeDe(fallo);
      empezando = false;
    }
  }

  async function avisar(tipo: TipoAviso): Promise<void> {
    if (!prueba) return;
    avisoEnCurso = tipo;
    mensajeAviso = '';
    avisoFallido = false;
    try {
      await enviarAviso(prueba.id, tipo);
      if (!avisosEnviados.includes(tipo)) avisosEnviados = [...avisosEnviados, tipo];
      mensajeAviso =
        'Le avisamos a tu docente. Puedes esperar aquí o hablar con tu docente en la sala.';
    } catch (fallo) {
      mensajeAviso = mensajeDe(fallo);
      avisoFallido = true;
    } finally {
      avisoEnCurso = null;
    }
  }
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} seccion="ninguna" />
  <main class="contenido">
    <a class="volver" href={RUTAS_ALUMNO.pruebas}>Volver a mis pruebas</a>

    {#if noEncontrada}
      <h1>No encontramos esa prueba</h1>
      <p>Revisa que la hayas abierto desde tu lista de pruebas.</p>
    {:else if prueba}
      <header class="titulo">
        <p class="asignatura">{prueba.asignatura}</p>
        <h1>{prueba.titulo}</h1>
        <p class="texto-suave">
          {prueba.preguntas}
          {prueba.preguntas === 1 ? 'pregunta' : 'preguntas'} · Puedes rendirla hasta el
          {fechaYHora(prueba.fin)}.
        </p>
      </header>

      {#if prueba.estado === 'EN_CURSO' && prueba.intento}
        <section class="tarjeta">
          <h2>Ya empezaste esta prueba</h2>
          <p>El tiempo de cada pregunta sigue corriendo en el servidor. Vuelve a ella ahora.</p>
          <a class="ir" href={RUTAS_ALUMNO.prueba(prueba.intento)}>Continuar la prueba</a>
        </section>
      {:else if prueba.estado !== 'DISPONIBLE'}
        <section class="tarjeta">
          <h2>
            {prueba.estado === 'PROXIMA'
              ? 'Esta prueba todavía no comienza'
              : prueba.estado === 'TERMINADA'
                ? 'Ya rendiste esta prueba'
                : 'El plazo de esta prueba terminó'}
          </h2>
          {#if prueba.estado === 'PROXIMA'}
            <p>Podrás rendirla desde el {fechaYHora(prueba.inicio)}.</p>
          {/if}
        </section>
      {:else}
        <div class="columnas">
          <section class="tarjeta reglas" aria-labelledby="titulo-reglas">
            {#if prueba.instrucciones}
              <h2>Instrucciones de tu docente</h2>
              <p class="instrucciones">{prueba.instrucciones}</p>
            {/if}
            <h2 id="titulo-reglas">Cómo funciona</h2>
            <ol>
              {#if esNotia}
                <li>Escucharás cada pregunta: no aparece escrita. Usa tus audífonos.</li>
                <li>
                  Puedes escucharla de nuevo todas las veces que quieras mientras dure su tiempo.
                </li>
              {:else}
                <li>Leerás cada pregunta en la pantalla.</li>
              {/if}
              <li>
                Cada pregunta tiene su propio tiempo. Corre en el servidor, aunque cierres la
                página.
              </li>
              <li>Si pasas una pregunta, vuelve al final con el tiempo que le quedaba.</li>
              <li>Cuando respondes, tu respuesta queda guardada y no se puede cambiar.</li>
              <li>
                La prueba usa la pantalla completa. Si sales de ella o de la pestaña, queda
                registrado para tu docente.
              </li>
            </ol>
          </section>

          <section class="tarjeta estudio" aria-labelledby="titulo-voz">
            {#if esNotia}
              <h2 id="titulo-voz">Elige la voz</h2>
              <p class="ayuda">
                Escucha cada muestra y elige la que entiendas mejor. Podrás cambiarla durante la
                prueba.
              </p>
              <div class="voces" role="radiogroup" aria-labelledby="titulo-voz">
                {#each voces as voz (voz.id)}
                  <div class="voz" class:elegida={vozElegida === voz.id}>
                    <label>
                      <input type="radio" name="voz" value={voz.id} bind:group={vozElegida} />
                      <span class="nombre-voz">{voz.nombre}</span>
                    </label>
                    <Ondas activa={sonando === voz.id} tono="clara" />
                    <button
                      type="button"
                      class="muestra"
                      aria-busy={cargandoMuestra === voz.id}
                      onclick={() => escucharMuestra(voz)}
                    >
                      {sonando === voz.id ? 'Detener' : 'Escuchar muestra'}
                      <span class="visualmente-oculto"> de {voz.nombre}</span>
                    </button>
                  </div>
                {/each}
              </div>
            {:else}
              <h2 id="titulo-voz">Lista para leer</h2>
              <p class="ayuda">En esta prueba las preguntas aparecen escritas, sin audio.</p>
            {/if}
            <Aviso mensaje={error || errorMuestra} />
            <Boton ancho ocupado={empezando} onclick={empezar}>
              {empezando ? 'Preparando…' : 'Empezar la prueba'}
            </Boton>
          </section>
        </div>

        <section class="avisos" aria-labelledby="titulo-avisos">
          <h2 id="titulo-avisos">¿Algo no te acomoda?</h2>
          <p class="texto-suave">
            Avísale a tu docente con un botón. No tienes que explicar nada aquí.
          </p>
          <div class="botones">
            {#each avisos as aviso (aviso.tipo)}
              <Boton
                variante="secundario"
                ocupado={avisoEnCurso === aviso.tipo}
                deshabilitado={avisosEnviados.includes(aviso.tipo)}
                onclick={() => avisar(aviso.tipo)}
              >
                {avisosEnviados.includes(aviso.tipo) ? `${aviso.texto}: aviso enviado` : aviso.texto}
              </Boton>
            {/each}
          </div>
          <Aviso mensaje={mensajeAviso} tipo={avisoFallido ? 'error' : 'exito'} />
        </section>
      {/if}
    {:else if error}
      <Aviso mensaje={error} />
    {:else}
      <p role="status">Cargando la prueba…</p>
    {/if}
  </main>
{:else if error}
  <main class="contenido"><Aviso mensaje={error} /></main>
{/if}

<style>
  .contenido {
    display: flex;
    flex-direction: column;
    gap: 1.5rem;
    max-width: 68rem;
    margin: 0 auto;
    padding: 2rem 1.5rem 4rem;
  }

  .volver {
    align-self: flex-start;
  }

  .titulo {
    display: flex;
    flex-direction: column;
    gap: 0.375rem;
  }

  .asignatura {
    font-size: 0.875rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  .columnas {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 1.5rem;
    align-items: start;
  }

  .tarjeta {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    padding: 2rem;
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  .instrucciones {
    white-space: pre-line;
  }

  ol {
    display: flex;
    flex-direction: column;
    gap: 0.625rem;
    margin: 0;
    padding-left: 1.5rem;
  }

  /* La cabina de la radio: oscura, como el panel del ingreso. */
  .estudio {
    background: var(--tinta);
    color: var(--papel);
  }

  .estudio .ayuda {
    color: #c9cfdc;
  }

  .voces {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  /* Nombre, ondas y botón. Las ondas toman el espacio que sobra y se recortan. */
  .voz {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    align-items: center;
    gap: 1rem;
    padding: 0.75rem 1rem;
    border: 2px solid #3a4256;
    border-radius: var(--radio);
  }

  .voz.elegida {
    border-color: var(--papel);
    background: #262c3b;
  }

  .voz label {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    min-height: 44px;
    cursor: pointer;
  }

  .voz input {
    width: 1.375rem;
    height: 1.375rem;
    accent-color: var(--al-aire);
  }

  .voz :global(.ondas) {
    justify-self: center;
    max-width: 100%;
    height: 2.25rem;
    overflow: hidden;
  }

  .nombre-voz {
    font: 600 1.25rem var(--letra-titulo);
  }

  .muestra {
    min-height: 44px;
    padding: 0 1rem;
    border: 2px solid var(--papel);
    border-radius: 999px;
    background: transparent;
    color: var(--papel);
    font: 700 0.9375rem var(--letra-texto);
    cursor: pointer;
  }

  .muestra:hover {
    background: #262c3b;
  }

  .muestra:focus-visible,
  .voz input:focus-visible {
    outline-color: var(--papel);
  }

  .estudio :global(:focus-visible) {
    outline-color: var(--papel);
  }

  .ir {
    display: inline-flex;
    align-items: center;
    align-self: flex-start;
    min-height: var(--alto-control);
    padding: 0 1.5rem;
    border-radius: var(--radio);
    background: var(--senal);
    color: #fff;
    text-decoration: none;
  }

  .ir:hover {
    background: var(--senal-oscura);
    color: #fff;
  }

  .avisos {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    padding: 1.5rem 2rem;
    border: 2px dashed var(--linea);
    border-radius: var(--radio-grande);
  }

  .avisos h2 {
    font-size: 1.25rem;
  }

  .botones {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
  }

  @media (max-width: 52rem) {
    .columnas {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
