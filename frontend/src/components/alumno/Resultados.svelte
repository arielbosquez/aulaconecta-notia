<script lang="ts">
  // /alumno/resultados/: las notas que el docente ya publicó. Un resultado
  // calculado pero no publicado no llega desde la API, así que tampoco se
  // puede mostrar. No se muestra qué preguntas estuvieron buenas o malas.
  import { onMount } from 'svelte';

  import { listarResultados, type ResultadoPublicado } from '../../lib/alumno';
  import { mensajeDe } from '../../lib/api';
  import { fechaYHora, nota, porcentaje } from '../../lib/formato';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Encabezado from './Encabezado.svelte';

  let yo: Yo | null = $state(null);
  let resultados: ResultadoPublicado[] | null = $state(null);
  let error = $state('');

  onMount(async () => {
    try {
      yo = await exigirSesion('alumno');
      if (yo) resultados = await listarResultados();
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} seccion="resultados" />
  <main class="contenido">
    <h1>Mis notas</h1>
    {#if error}
      <Aviso mensaje={error} />
    {:else if resultados === null}
      <p class="vacio" role="status">Cargando tus notas…</p>
    {:else if resultados.length === 0}
      <p class="vacio">
        Todavía no hay notas publicadas. Aparecerán aquí cuando tu docente las publique.
      </p>
    {:else}
      <ul class="lista" aria-label="Notas publicadas">
        {#each resultados as resultado (resultado.evaluacion.id)}
          <li class="resultado">
            <div class="datos">
              <p class="asignatura">{resultado.evaluacion.asignatura}</p>
              <h2>{resultado.evaluacion.titulo}</h2>
              <p class="texto-suave">Publicada el {fechaYHora(resultado.publicado_en)}.</p>
            </div>
            <div class="calificacion">
              <span class="etiqueta">Nota</span>
              <span class="nota cifras">{nota(resultado.nota)}</span>
              {#if porcentaje(resultado.porcentaje)}
                <span class="texto-suave">{porcentaje(resultado.porcentaje)} de logro</span>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  </main>
{:else if error}
  <main class="contenido"><Aviso mensaje={error} /></main>
{/if}

<style>
  .contenido {
    display: flex;
    flex-direction: column;
    gap: 1.25rem;
    max-width: 56rem;
    margin: 0 auto;
    padding: 2.5rem 1.5rem 4rem;
  }

  .vacio {
    padding: 2rem;
    border: 2px dashed var(--linea);
    border-radius: var(--radio-grande);
    text-align: center;
    color: var(--tinta-suave);
  }

  .lista {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .resultado {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 1rem 2rem;
    padding: 1.5rem 1.75rem;
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  .datos {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
  }

  .asignatura,
  .etiqueta {
    font-size: 0.875rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  h2 {
    font-size: 1.375rem;
  }

  .calificacion {
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    line-height: 1.2;
  }

  .nota {
    font-size: 2.75rem;
    font-weight: 700;
  }
</style>
