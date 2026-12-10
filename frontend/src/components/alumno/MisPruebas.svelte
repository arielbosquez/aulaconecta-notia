<script lang="ts">
  // /alumno/: las pruebas asignadas al alumno y en qué va cada una. El estado
  // (disponible, en curso, terminada…) lo calcula el servidor con su hora;
  // aquí solo se elige qué botón mostrar para ese estado.
  import { onMount } from 'svelte';

  import {
    listarPruebas,
    RUTAS_ALUMNO,
    type EstadoPrueba,
    type PruebaAsignada,
  } from '../../lib/alumno';
  import { mensajeDe } from '../../lib/api';
  import { fechaYHora } from '../../lib/formato';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Encabezado from './Encabezado.svelte';

  const ESTADOS = new Map<EstadoPrueba, string>([
    ['DISPONIBLE', 'Disponible'],
    ['EN_CURSO', 'En curso'],
    ['PROXIMA', 'Próximamente'],
    ['TERMINADA', 'Terminada'],
    ['VENCIDA', 'Plazo terminado'],
  ]);

  let yo: Yo | null = $state(null);
  let pruebas: PruebaAsignada[] | null = $state(null);
  let error = $state('');

  onMount(async () => {
    try {
      yo = await exigirSesion('alumno');
      if (yo) pruebas = await listarPruebas();
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} seccion="pruebas" />
  <main class="contenido">
    <h1>Hola, {yo.nombre}</h1>
    <p class="entrada texto-suave">Estas son las pruebas que te asignaron.</p>

    {#if error}
      <Aviso mensaje={error} />
    {:else if pruebas === null}
      <p class="cargando" role="status">Cargando tus pruebas…</p>
    {:else if pruebas.length === 0}
      <p class="vacio">No tienes pruebas asignadas por ahora.</p>
    {:else}
      <ul class="lista" aria-label="Pruebas asignadas">
        {#each pruebas as prueba (prueba.id)}
          <li class="prueba estado-{prueba.estado.toLowerCase()}">
            <div class="datos">
              <p class="asignatura">{prueba.asignatura}</p>
              <h2>{prueba.titulo}</h2>
              <p class="detalle texto-suave">
                {prueba.preguntas}
                {prueba.preguntas === 1 ? 'pregunta' : 'preguntas'}.
                {prueba.modalidad === 'NOTIA'
                  ? 'Escuchas las preguntas.'
                  : 'Lees las preguntas en pantalla.'}
              </p>
              {#if prueba.estado === 'PROXIMA'}
                <p class="detalle">Comienza el {fechaYHora(prueba.inicio)}.</p>
              {:else if prueba.estado === 'DISPONIBLE' || prueba.estado === 'EN_CURSO'}
                <p class="detalle">Puedes rendirla hasta el {fechaYHora(prueba.fin)}.</p>
              {/if}
            </div>
            <div class="accion">
              <span class="estado">
                <span class="punto" aria-hidden="true"></span>
                {ESTADOS.get(prueba.estado) ?? prueba.estado}
              </span>
              {#if prueba.estado === 'DISPONIBLE'}
                <a class="ir" href={RUTAS_ALUMNO.preparar(prueba.id)}>
                  Preparar<span class="visualmente-oculto"> {prueba.titulo}</span>
                </a>
              {:else if prueba.estado === 'EN_CURSO' && prueba.intento}
                <a class="ir" href={RUTAS_ALUMNO.prueba(prueba.intento)}>
                  Continuar<span class="visualmente-oculto"> {prueba.titulo}</span>
                </a>
              {:else if prueba.estado === 'TERMINADA' && prueba.intento}
                <a href={RUTAS_ALUMNO.fin(prueba.intento)}>
                  Ver resumen<span class="visualmente-oculto"> de {prueba.titulo}</span>
                </a>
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
    gap: 1rem;
    max-width: 56rem;
    margin: 0 auto;
    padding: 2.5rem 1.5rem 4rem;
  }

  .entrada {
    font-size: 1.125rem;
  }

  .cargando,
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
    margin: 0.5rem 0 0;
    padding: 0;
    list-style: none;
  }

  .prueba {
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

  h2 {
    font-size: 1.375rem;
  }

  .detalle {
    font-size: 0.9375rem;
  }

  .accion {
    display: flex;
    align-items: center;
    gap: 1rem;
  }

  .estado {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    font-weight: 700;
  }

  /* El estado se lee en el texto; el punto solo lo acompaña. */
  .punto {
    width: 0.75rem;
    height: 0.75rem;
    border-radius: 50%;
    background: var(--linea);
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

  .estado-disponible {
    border-left-color: var(--senal);
  }

  .estado-disponible .punto {
    background: var(--senal);
  }

  .estado-en_curso {
    border-left-color: var(--al-aire);
  }

  .estado-en_curso .punto {
    background: var(--al-aire);
  }

  .estado-terminada .punto {
    background: var(--grabado);
  }
</style>
