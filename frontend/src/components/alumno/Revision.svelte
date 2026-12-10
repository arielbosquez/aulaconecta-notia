<script lang="ts">
  // /alumno/revision/?e=<id>: la revisión de una prueba ya terminada (AB#76).
  //
  // Todo lo decide el servidor: si la revisión está disponible (nota
  // publicada, ventana cerrada para todos y revisión permitida por el
  // docente), cuál alternativa es la correcta, cómo le fue en cada pregunta
  // y el puntaje. Aquí solo se muestra. Bien o mal se dice con palabras,
  // no solo con color, y ningún texto se inserta como HTML.
  import { onMount } from 'svelte';

  import {
    parametroUuid,
    RESULTADOS_PREGUNTA,
    RUTAS_ALUMNO,
    verRevision,
    type PreguntaRevisada,
    type Revision,
  } from '../../lib/alumno';
  import { ErrorApi, mensajeDe } from '../../lib/api';
  import { nota, porcentaje } from '../../lib/formato';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Encabezado from './Encabezado.svelte';

  let yo: Yo | null = $state(null);
  let revision: Revision | null = $state(null);
  let error = $state('');

  onMount(async () => {
    try {
      yo = await exigirSesion('alumno');
      if (!yo) return;
      const evaluacion = parametroUuid('e');
      if (!evaluacion) {
        error = 'El enlace no es válido. Vuelve a Mis notas y entra de nuevo.';
        return;
      }
      revision = await verRevision(evaluacion);
    } catch (fallo) {
      error =
        fallo instanceof ErrorApi && fallo.estado === 404
          ? 'Esta revisión no está disponible. Aparece en Mis notas cuando tu docente la habilita.'
          : mensajeDe(fallo);
    }
  });

  function puntos(cantidad: number): string {
    return `${cantidad} ${cantidad === 1 ? 'punto' : 'puntos'}`;
  }

  function decimal(valor: string | null): string {
    return valor === null ? '' : valor.replace('.', ',');
  }

  function resumen(datos: Revision): string {
    const logro = porcentaje(datos.porcentaje);
    const puntaje = `Obtuviste ${decimal(datos.puntaje_obtenido)} de ${decimal(datos.puntaje_total)} puntos`;
    return `Revisión de tu prueba. ${puntaje}${logro ? ` (${logro} de logro)` : ''}.`;
  }

  function puntajeDe(pregunta: PreguntaRevisada): string {
    if (pregunta.anulada) return 'No cuenta para la nota';
    return `${pregunta.puntaje_obtenido} de ${puntos(pregunta.puntaje_maximo)}`;
  }
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} seccion="resultados" />
  <main class="contenido">
    <a class="volver" href={RUTAS_ALUMNO.resultados}>Volver a mis notas</a>
    {#if error}
      <h1>Revisión de la prueba</h1>
      <Aviso mensaje={error} />
    {:else if revision === null}
      <p class="vacio" role="status">Cargando tu revisión…</p>
    {:else}
      <header class="cabecera">
        <div>
          <p class="asignatura">{revision.evaluacion.asignatura}</p>
          <h1>{revision.evaluacion.titulo}</h1>
          <p class="texto-suave">{resumen(revision)}</p>
        </div>
        <div class="calificacion">
          <span class="etiqueta">Nota</span>
          <span class="nota cifras">{nota(revision.nota)}</span>
        </div>
      </header>

      <ol class="preguntas" aria-label="Tus respuestas">
        {#each revision.preguntas as pregunta (pregunta.numero)}
          <li class="pregunta resultado-{pregunta.resultado.toLowerCase()}">
            <div class="cabeza">
              <h2>Pregunta {pregunta.numero}</h2>
              <span class="insignia">
                <span class="simbolo" aria-hidden="true"></span>
                {RESULTADOS_PREGUNTA.get(pregunta.resultado) ?? pregunta.resultado}
              </span>
              <span class="puntaje texto-suave">{puntajeDe(pregunta)}</span>
            </div>
            {#if pregunta.anulada}
              <p class="nota-docente">Tu docente anuló esta pregunta: no suma ni resta.</p>
            {/if}
            {#if pregunta.corregida}
              <p class="nota-docente">
                Tu docente corrigió la respuesta correcta de esta pregunta después de la prueba. Lo
                que ves ya considera la corrección.
              </p>
            {/if}
            <p class="enunciado">{pregunta.texto}</p>
            <ul class="alternativas" aria-label="Alternativas de la pregunta {pregunta.numero}">
              {#each pregunta.alternativas as alternativa (alternativa.letra)}
                <li class:marcada={alternativa.marcada} class:correcta={alternativa.correcta}>
                  <span class="letra cifras" aria-hidden="true">{alternativa.letra}</span>
                  <span class="texto">
                    <span class="visualmente-oculto">{alternativa.letra}. </span>{alternativa.texto}
                  </span>
                  <span class="etiquetas">
                    {#if alternativa.marcada}<span class="tu-respuesta">Tu respuesta</span>{/if}
                    {#if alternativa.correcta}<span class="es-la-correcta">Correcta</span>{/if}
                  </span>
                </li>
              {/each}
            </ul>
            {#if pregunta.resultado === 'SIN_RESPUESTA' || (pregunta.anulada && !pregunta.alternativas.some((a) => a.marcada))}
              <p class="texto-suave">Sin respuesta: no marcaste ninguna alternativa.</p>
            {/if}
          </li>
        {/each}
      </ol>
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

  .volver {
    align-self: flex-start;
    font-weight: 700;
  }

  .vacio {
    padding: 2rem;
    border: 2px dashed var(--linea);
    border-radius: var(--radio-grande);
    text-align: center;
    color: var(--tinta-suave);
  }

  .cabecera {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 1rem 2rem;
  }

  .cabecera p {
    margin: 0.25rem 0 0;
  }

  .asignatura,
  .etiqueta {
    font-size: 0.875rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--tinta-suave);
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

  .preguntas {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .pregunta {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    padding: 1.5rem 1.75rem;
    border-left: 6px solid var(--linea);
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  .pregunta p {
    margin: 0;
  }

  .cabeza {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem 1rem;
  }

  h2 {
    font-size: 1.25rem;
  }

  .insignia {
    display: inline-flex;
    align-items: center;
    gap: 0.375rem;
    padding: 0.125rem 0.75rem;
    border-radius: 999px;
    background: var(--papel);
    font-weight: 700;
  }

  /* El resultado se lee en la palabra; el símbolo y el color solo la acompañan. */
  .simbolo::before {
    content: '–';
  }

  .resultado-correcta {
    border-left-color: var(--grabado);
  }

  .resultado-correcta .insignia {
    background: var(--grabado-fondo);
    color: var(--grabado);
  }

  .resultado-correcta .simbolo::before {
    content: '✓';
  }

  .resultado-incorrecta {
    border-left-color: var(--al-aire);
  }

  .resultado-incorrecta .insignia {
    background: var(--error-fondo);
    color: var(--error-texto);
  }

  .resultado-incorrecta .simbolo::before {
    content: '✕';
  }

  .puntaje {
    margin-left: auto;
  }

  .nota-docente {
    padding: 0.5rem 0.875rem;
    border-radius: var(--radio-chico);
    background: var(--senal-suave);
    color: var(--senal-oscura);
  }

  .enunciado {
    font-size: 1.125rem;
    font-weight: 700;
  }

  .alternativas {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .alternativas li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.75rem;
    padding: 0.625rem 0.875rem;
    border: 1px solid var(--linea-suave);
    border-radius: var(--radio-chico);
  }

  .alternativas li.correcta {
    border: 2px solid var(--grabado);
  }

  .alternativas li.marcada:not(.correcta) {
    border: 2px dashed var(--error-texto);
  }

  .letra {
    display: inline-grid;
    place-items: center;
    width: 2rem;
    height: 2rem;
    border-radius: 50%;
    background: var(--papel);
    font-weight: 700;
  }

  .texto {
    flex: 1;
  }

  .etiquetas {
    display: inline-flex;
    gap: 0.375rem;
  }

  .tu-respuesta,
  .es-la-correcta {
    padding: 0.125rem 0.625rem;
    border-radius: 999px;
    font-size: 0.875rem;
    font-weight: 700;
  }

  .tu-respuesta {
    background: var(--senal-suave);
    color: var(--senal-oscura);
  }

  .es-la-correcta {
    background: var(--grabado-fondo);
    color: var(--grabado);
  }
</style>
