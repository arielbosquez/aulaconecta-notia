<script lang="ts">
  // /docente/: los cursos del docente y, por curso, sus evaluaciones con su
  // estado y lo que necesita atención. Los números los entrega el servidor.
  import { onMount } from 'svelte';

  import { mensajeDe } from '../../lib/api';
  import {
    contar,
    listarCursos,
    RUTAS_DOCENTE,
    VENTANAS,
    type CursoDelDocente,
  } from '../../lib/docente';
  import { fechaYHora } from '../../lib/formato';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Encabezado from './Encabezado.svelte';

  let yo: Yo | null = $state(null);
  let cursos: CursoDelDocente[] | null = $state(null);
  let error = $state('');

  onMount(async () => {
    try {
      yo = await exigirSesion('docente');
      if (yo) cursos = await listarCursos();
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} enCursos />
  <main class="contenido">
    <h1>Hola, {yo.nombre}</h1>
    <p class="entrada texto-suave">Tus cursos y sus evaluaciones.</p>

    {#if error}
      <Aviso mensaje={error} />
    {:else if cursos === null}
      <p class="vacio" role="status">Cargando tus cursos…</p>
    {:else if cursos.length === 0}
      <p class="vacio">No tienes cursos asignados. Pídele al colegio que te asigne los tuyos.</p>
    {:else}
      {#each cursos as curso (curso.id)}
        <section class="curso" aria-labelledby="curso-{curso.id}">
          <div class="titulo-curso">
            <h2 id="curso-{curso.id}">{curso.nombre}</h2>
            <p class="texto-suave">{curso.anio} · {curso.asignaturas.join(', ')}</p>
          </div>
          {#if curso.evaluaciones.length === 0}
            <p class="vacio">Este curso todavía no tiene evaluaciones.</p>
          {:else}
            <ul class="lista" aria-label="Evaluaciones de {curso.nombre}">
              {#each curso.evaluaciones as evaluacion (evaluacion.id)}
                <li class="evaluacion ventana-{evaluacion.ventana.toLowerCase()}">
                  <div class="datos">
                    <p class="asignatura">{evaluacion.asignatura}</p>
                    <h3>{evaluacion.titulo}</h3>
                    <p class="texto-suave">
                      {VENTANAS.get(evaluacion.ventana) ?? evaluacion.ventana}
                      {#if evaluacion.ventana !== 'BORRADOR'}
                        · cierra el {fechaYHora(evaluacion.fin)}
                      {/if}
                    </p>
                    <p class="cifras-resumen">
                      {contar(evaluacion.asignados, 'alumno asignado', 'alumnos asignados')} ·
                      {contar(evaluacion.terminados, 'terminó', 'terminaron')} ·
                      {evaluacion.en_curso} en curso
                    </p>
                    {#if evaluacion.alertas_sin_revisar || evaluacion.avisos_pendientes}
                      <p class="atencion">
                        {#if evaluacion.alertas_sin_revisar}
                          <span class="insignia">
                            {contar(evaluacion.alertas_sin_revisar, 'alerta sin revisar', 'alertas sin revisar')}
                          </span>
                        {/if}
                        {#if evaluacion.avisos_pendientes}
                          <span class="insignia">
                            {contar(evaluacion.avisos_pendientes, 'aviso pendiente', 'avisos pendientes')}
                          </span>
                        {/if}
                      </p>
                    {/if}
                  </div>
                  <nav class="accesos" aria-label="Acciones de {evaluacion.titulo}">
                    <a href={RUTAS_DOCENTE.asignar(evaluacion.id)}>Modalidades</a>
                    <a href={RUTAS_DOCENTE.alertas(evaluacion.id)}>Alertas</a>
                    <a href={RUTAS_DOCENTE.resultados(evaluacion.id)}>Resultados</a>
                  </nav>
                </li>
              {/each}
            </ul>
          {/if}
        </section>
      {/each}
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
    max-width: 64rem;
    margin: 0 auto;
    padding: 2.5rem 1.5rem 4rem;
  }

  .entrada {
    font-size: 1.125rem;
  }

  .vacio {
    padding: 1.5rem;
    border: 2px dashed var(--linea);
    border-radius: var(--radio-grande);
    text-align: center;
    color: var(--tinta-suave);
  }

  .curso {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    margin-top: 1rem;
  }

  .titulo-curso {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.25rem 1rem;
  }

  .lista {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .evaluacion {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 1.25rem 2rem;
    padding: 1.5rem 1.75rem;
    border-left: 6px solid var(--linea);
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  .ventana-abierta {
    border-left-color: var(--al-aire);
  }

  .ventana-proxima {
    border-left-color: var(--senal);
  }

  .ventana-terminada {
    border-left-color: var(--grabado);
  }

  .datos {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    min-width: 0;
  }

  .asignatura {
    font-size: 0.875rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  h3 {
    font-size: 1.375rem;
  }

  .cifras-resumen {
    font-size: 0.9375rem;
  }

  .atencion {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-top: 0.25rem;
  }

  .insignia {
    padding: 0.125rem 0.75rem;
    border-radius: 999px;
    background: var(--error-fondo);
    font-size: 0.875rem;
    font-weight: 700;
    color: var(--error-texto);
  }

  .accesos {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }

  .accesos a {
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    padding: 0 1rem;
    border: 2px solid var(--senal);
    border-radius: var(--radio);
    text-decoration: none;
  }

  .accesos a:hover {
    background: var(--senal-suave);
  }
</style>
