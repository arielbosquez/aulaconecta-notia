<script lang="ts">
  // /docente/asignar/?e=<id>: la modalidad de cada alumno (CU-11).
  //
  // Solo se elige NotIA o normal. No hay campo de motivo, a propósito (Ley
  // 21.719): por qué un alumno rinde en modalidad normal lo sabe el colegio
  // fuera del sistema. Se envían solo los alumnos que cambiaron, y el
  // servidor decide si el cambio procede (por ejemplo, rechaza a quien ya
  // empezó la prueba).
  import { onMount } from 'svelte';

  import { parametroUuid } from '../../lib/alumno';
  import { mensajeDe } from '../../lib/api';
  import {
    ESTADOS_INTENTO,
    guardarAsignaciones,
    MODALIDADES,
    nombreCompleto,
    verAsignaciones,
    type Asignaciones,
    type Modalidad,
  } from '../../lib/docente';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Boton from '../base/Boton.svelte';
  import CabeceraEvaluacion from './CabeceraEvaluacion.svelte';
  import Encabezado from './Encabezado.svelte';

  const OPCIONES: Modalidad[] = ['NOTIA', 'NORMAL'];

  let yo: Yo | null = $state(null);
  let datos: Asignaciones | null = $state(null);
  let elegidas: Record<string, Modalidad | null> = $state({});
  let error = $state('');
  let exito = $state('');
  let guardando = $state(false);

  const cambios = $derived(
    datos
      ? datos.alumnos
          .filter((alumno) => {
            const elegida = elegidas[alumno.id];
            return elegida && elegida !== alumno.modalidad;
          })
          .map((alumno) => ({ alumno: alumno.id, modalidad: elegidas[alumno.id] as Modalidad }))
      : [],
  );

  function mostrar(respuesta: Asignaciones): void {
    datos = respuesta;
    elegidas = Object.fromEntries(respuesta.alumnos.map((alumno) => [alumno.id, alumno.modalidad]));
  }

  onMount(async () => {
    try {
      yo = await exigirSesion('docente');
      if (!yo) return;
      const evaluacion = parametroUuid('e');
      if (!evaluacion) {
        error = 'El enlace no es válido. Vuelve a tus cursos y entra de nuevo.';
        return;
      }
      mostrar(await verAsignaciones(evaluacion));
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });

  async function guardar(evento: SubmitEvent): Promise<void> {
    evento.preventDefault();
    if (!datos || cambios.length === 0) return;
    guardando = true;
    error = '';
    exito = '';
    try {
      const cantidad = cambios.length;
      mostrar(await guardarAsignaciones(datos.evaluacion.id, cambios));
      exito =
        cantidad === 1 ? 'Se guardó 1 cambio de modalidad.' : `Se guardaron ${cantidad} cambios de modalidad.`;
    } catch (fallo) {
      error = mensajeDe(fallo);
    } finally {
      guardando = false;
    }
  }
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} />
  <main class="contenido">
    {#if datos}
      <CabeceraEvaluacion evaluacion={datos.evaluacion} seccion="asignar" />
      <section class="explicacion">
        <h2>Modalidad de cada alumno</h2>
        <p class="texto-suave">
          En NotIA el alumno escucha las preguntas; en la modalidad normal las lee en pantalla. No
          se registra el motivo: eso lo conversa el colegio con la familia.
        </p>
      </section>

      <form class="formulario" method="post" onsubmit={guardar} novalidate>
        <table>
          <caption class="visualmente-oculto">Modalidad de cada alumno del curso</caption>
          <thead>
            <tr>
              <th scope="col">Alumno</th>
              <th scope="col">Modalidad</th>
              <th scope="col">Prueba</th>
            </tr>
          </thead>
          <tbody>
            {#each datos.alumnos as alumno (alumno.id)}
              {@const bloqueado = !datos.editable || alumno.intento !== null}
              <tr class:cambiado={elegidas[alumno.id] !== alumno.modalidad}>
                <th scope="row">
                  {nombreCompleto(alumno)}
                  {#if alumno.pidio_otra_modalidad}
                    <span class="aviso-alumno">Pidió otra modalidad</span>
                  {/if}
                </th>
                <td>
                  <fieldset class="opciones" disabled={bloqueado}>
                    <legend class="visualmente-oculto">Modalidad de {nombreCompleto(alumno)}</legend>
                    {#each OPCIONES as opcion (opcion)}
                      <label class="opcion">
                        <input
                          type="radio"
                          name="modalidad-{alumno.id}"
                          value={opcion}
                          bind:group={elegidas[alumno.id]}
                        />
                        <span>{MODALIDADES.get(opcion)}</span>
                      </label>
                    {/each}
                  </fieldset>
                  {#if alumno.modalidad === null}
                    <span class="texto-suave nota-celda">Sin asignar</span>
                  {/if}
                </td>
                <td>
                  {#if alumno.intento}
                    {ESTADOS_INTENTO.get(alumno.intento) ?? alumno.intento}
                    <span class="texto-suave nota-celda">Ya empezó: su modalidad no cambia.</span>
                  {:else}
                    <span class="texto-suave">No ha empezado</span>
                  {/if}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>

        <Aviso mensaje={error} />
        <Aviso mensaje={exito} tipo="exito" />
        <div class="acciones">
          <Boton tipo="submit" ocupado={guardando} deshabilitado={cambios.length === 0 || !datos.editable}>
            {cambios.length === 0
              ? 'Sin cambios por guardar'
              : cambios.length === 1
                ? 'Guardar 1 cambio'
                : `Guardar ${cambios.length} cambios`}
          </Boton>
        </div>
      </form>
    {:else if error}
      <Aviso mensaje={error} />
    {:else}
      <p class="cargando" role="status">Cargando los alumnos…</p>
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

  .explicacion {
    display: flex;
    flex-direction: column;
    gap: 0.375rem;
    margin-top: 0.5rem;
  }

  .formulario {
    display: flex;
    flex-direction: column;
    gap: 1rem;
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
    vertical-align: middle;
  }

  thead th {
    font-size: 0.875rem;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  tbody th {
    font-weight: 700;
  }

  tr.cambiado {
    background: var(--senal-suave);
  }

  .opciones {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem 1.25rem;
    margin: 0;
    padding: 0;
    border: 0;
  }

  .opciones:disabled {
    opacity: 0.6;
  }

  .opcion {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    min-height: 44px;
    cursor: pointer;
  }

  .opcion input {
    width: 1.25rem;
    height: 1.25rem;
    accent-color: var(--senal);
  }

  .nota-celda {
    display: block;
    font-size: 0.875rem;
  }

  .aviso-alumno {
    display: inline-block;
    margin-left: 0.5rem;
    padding: 0.125rem 0.625rem;
    border-radius: 999px;
    background: var(--error-fondo);
    font-size: 0.8125rem;
    color: var(--error-texto);
  }

  .acciones {
    display: flex;
    justify-content: flex-end;
  }

  .cargando {
    padding: 2rem;
    text-align: center;
    color: var(--tinta-suave);
  }
</style>
