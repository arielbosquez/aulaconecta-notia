<script lang="ts">
  // /alumno/fin/?i=<id>: la prueba terminó. Muestra solo cuántas preguntas
  // respondió el alumno: ni el puntaje ni la nota, que se ven cuando el
  // docente las publica (regla 14). Si el intento sigue en curso (por
  // ejemplo, se abrió esta página a mano), lleva de vuelta a la prueba.
  import { onMount } from 'svelte';

  import { parametroUuid, pedirActual, RUTAS_ALUMNO, type EstadoDelIntento } from '../../lib/alumno';
  import { ErrorApi, mensajeDe } from '../../lib/api';
  import { exigirSesion, irA, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Encabezado from './Encabezado.svelte';

  let yo: Yo | null = $state(null);
  let estado: EstadoDelIntento | null = $state(null);
  let noEncontrado = $state(false);
  let error = $state('');

  onMount(async () => {
    // La pantalla completa era solo para la prueba.
    if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined);
    try {
      yo = await exigirSesion('alumno');
      if (!yo) return;
      const intento = parametroUuid('i');
      if (!intento) {
        noEncontrado = true;
        return;
      }
      const actual = await pedirActual(intento);
      if (actual.estado === 'EN_CURSO') {
        irA(RUTAS_ALUMNO.prueba(intento));
        return;
      }
      estado = actual;
    } catch (fallo) {
      if (fallo instanceof ErrorApi && fallo.estado === 404) noEncontrado = true;
      else error = mensajeDe(fallo);
    }
  });
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} seccion="ninguna" />
  <main class="contenido">
    {#if estado?.resumen}
      <section class="tarjeta" aria-labelledby="titulo-fin">
        <span class="sello" aria-hidden="true">
          <svg width="40" height="40" viewBox="0 0 20 20" focusable="false">
            <path d="M4.5 10.5l3.5 3.5 7.5-8" />
          </svg>
        </span>
        <h1 id="titulo-fin">
          {estado.estado === 'EXPIRADO' ? 'Terminó el plazo de la prueba' : 'Terminaste la prueba'}
        </h1>
        <p class="resumen">
          Respondiste <strong class="cifras">{estado.resumen.respondidas}</strong> de
          <strong class="cifras">{estado.resumen.total}</strong>
          {estado.resumen.total === 1 ? 'pregunta' : 'preguntas'}.
        </p>
        <p>
          Tus respuestas quedaron guardadas. Tu docente revisará la prueba y publicará la nota; la
          verás en Mis notas.
        </p>
        <div class="enlaces">
          <a class="ir" href={RUTAS_ALUMNO.pruebas}>Volver a mis pruebas</a>
          <a href={RUTAS_ALUMNO.resultados}>Ver mis notas</a>
        </div>
      </section>
    {:else if noEncontrado}
      <h1>No encontramos esta prueba</h1>
      <a href={RUTAS_ALUMNO.pruebas}>Volver a mis pruebas</a>
    {:else if error}
      <Aviso mensaje={error} />
    {:else}
      <p role="status">Cargando…</p>
    {/if}
  </main>
{:else if error}
  <main class="contenido"><Aviso mensaje={error} /></main>
{/if}

<style>
  .contenido {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1rem;
    max-width: 44rem;
    margin: 0 auto;
    padding: 4rem 1.5rem;
  }

  .tarjeta {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 1rem;
    width: 100%;
    padding: 2.5rem;
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
    font-size: 1.125rem;
  }

  /* "Grabado": el verde de las confirmaciones. */
  .sello {
    display: inline-grid;
    place-items: center;
    width: 4rem;
    height: 4rem;
    border-radius: 50%;
    background: var(--grabado-fondo);
    color: var(--grabado);
  }

  .sello svg {
    fill: none;
    stroke: currentColor;
    stroke-width: 2.4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .resumen {
    font-size: 1.375rem;
  }

  .enlaces {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 1.5rem;
    margin-top: 0.5rem;
  }

  .ir {
    display: inline-flex;
    align-items: center;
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
</style>
