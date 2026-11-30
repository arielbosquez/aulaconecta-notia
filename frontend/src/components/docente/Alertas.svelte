<script lang="ts">
  // /docente/alertas/?e=<id>: los intentos de la evaluación con sus alertas
  // (primero los que tienen alertas sin revisar) y los avisos pendientes de
  // los alumnos. Una alerta no acusa a nadie: es algo que pasó en el
  // navegador y que el docente revisa junto con lo que vio en la sala.
  import { onMount } from 'svelte';

  import { parametroUuid } from '../../lib/alumno';
  import { mensajeDe } from '../../lib/api';
  import {
    AVISOS,
    contar,
    ESTADOS_INTENTO,
    MODALIDADES,
    nombreCompleto,
    resumenDeTipos,
    RUTAS_DOCENTE,
    verAlertas,
    type Alertas,
  } from '../../lib/docente';
  import { fechaYHora } from '../../lib/formato';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import CabeceraEvaluacion from './CabeceraEvaluacion.svelte';
  import Encabezado from './Encabezado.svelte';

  let yo: Yo | null = $state(null);
  let datos: Alertas | null = $state(null);
  let error = $state('');

  onMount(async () => {
    try {
      yo = await exigirSesion('docente');
      if (!yo) return;
      const evaluacion = parametroUuid('e');
      if (!evaluacion) {
        error = 'El enlace no es válido. Vuelve a tus cursos y entra de nuevo.';
        return;
      }
      datos = await verAlertas(evaluacion);
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} />
  <main class="contenido">
    {#if datos}
      <CabeceraEvaluacion evaluacion={datos.evaluacion} seccion="alertas" />

      {#if datos.avisos.length}
        <section class="bloque" aria-labelledby="titulo-avisos">
          <h2 id="titulo-avisos">Avisos de los alumnos</h2>
          <ul class="avisos">
            {#each datos.avisos as aviso (aviso.id)}
              <li>
                <strong>{nombreCompleto(aviso.alumno)}</strong>:
                {AVISOS.get(aviso.tipo) ?? aviso.tipo}
                <span class="texto-suave">· {fechaYHora(aviso.creado_en)}</span>
              </li>
            {/each}
          </ul>
          <p class="texto-suave">
            Si un alumno necesita otra modalidad, cámbiala en
            <a href={RUTAS_DOCENTE.asignar(datos.evaluacion.id)}>Modalidades</a>: el aviso queda
            atendido.
          </p>
        </section>
      {/if}

      <section class="bloque" aria-labelledby="titulo-intentos">
        <h2 id="titulo-intentos">Intentos</h2>
        <p class="texto-suave">
          Las alertas son salidas de la pestaña o de pantalla completa, pérdidas de foco,
          intentos de copiar, cortar o pegar, clic derecho e Imprimir Pantalla. No prueban una
          falta: revísalas con lo que viste en la sala.
        </p>
        {#if datos.intentos.length === 0}
          <p class="vacio">Ningún alumno ha empezado esta prueba.</p>
        {:else}
          <table>
            <caption class="visualmente-oculto">Intentos y alertas de la evaluación</caption>
            <thead>
              <tr>
                <th scope="col">Alumno</th>
                <th scope="col">Intento</th>
                <th scope="col">Alertas</th>
                <th scope="col"><span class="visualmente-oculto">Acciones</span></th>
              </tr>
            </thead>
            <tbody>
              {#each datos.intentos as intento (intento.id)}
                <tr class:pendiente={intento.alertas_sin_revisar > 0}>
                  <th scope="row">
                    {nombreCompleto(intento.alumno)}
                    <span class="texto-suave detalle">{MODALIDADES.get(intento.modalidad)}</span>
                  </th>
                  <td>
                    {ESTADOS_INTENTO.get(intento.estado) ?? intento.estado}
                    {#if intento.reabierto_en}
                      <span class="texto-suave detalle">Reabierto</span>
                    {/if}
                  </td>
                  <td>
                    {#if intento.alertas === 0}
                      <span class="texto-suave">Sin alertas</span>
                    {:else}
                      {#if intento.alertas_sin_revisar}
                        <span class="insignia">
                          {contar(intento.alertas_sin_revisar, 'sin revisar', 'sin revisar')}
                        </span>
                      {:else}
                        <span class="revisadas">Revisadas</span>
                      {/if}
                      <span class="detalle">{resumenDeTipos(intento.por_tipo)}</span>
                    {/if}
                  </td>
                  <td>
                    <a href={RUTAS_DOCENTE.intento(intento.id)}>
                      Ver detalle<span class="visualmente-oculto">
                        del intento de {nombreCompleto(intento.alumno)}</span
                      >
                    </a>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        {/if}
      </section>
    {:else if error}
      <Aviso mensaje={error} />
    {:else}
      <p class="vacio" role="status">Cargando las alertas…</p>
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
    padding: 2rem 1.5rem 4rem;
  }

  .bloque {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    margin-top: 0.75rem;
  }

  .avisos {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    margin: 0;
    padding: 1rem 1.5rem;
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
    list-style: none;
  }

  .vacio {
    padding: 1.5rem;
    border: 2px dashed var(--linea);
    border-radius: var(--radio-grande);
    text-align: center;
    color: var(--tinta-suave);
  }

  table {
    width: 100%;
    border-collapse: collapse;
    border-radius: var(--radio-grande);
    overflow: hidden;
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  th,
  td {
    padding: 0.875rem 1.25rem;
    border-bottom: 1px solid var(--linea-suave);
    text-align: left;
    vertical-align: top;
  }

  thead th {
    font-size: 0.875rem;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  tr.pendiente {
    background: var(--error-fondo);
  }

  .detalle {
    display: block;
    font-size: 0.875rem;
    font-weight: 400;
  }

  .insignia {
    display: inline-block;
    padding: 0.125rem 0.625rem;
    border-radius: 999px;
    background: var(--al-aire-texto);
    font-size: 0.8125rem;
    font-weight: 700;
    color: #fff;
  }

  .revisadas {
    font-weight: 700;
    color: var(--grabado);
  }
</style>
