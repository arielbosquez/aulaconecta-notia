<script lang="ts">
  // /docente/intento/?i=<id>: un intento con cada pregunta y sus eventos.
  //
  // El docente ve el texto de las preguntas y si cada respuesta fue correcta
  // (la API del docente los entrega; la del alumno nunca). Puede marcar las
  // alertas como revisadas y reabrir preguntas no respondidas: el servidor
  // decide si se puede (intento terminado y ventana abierta) y les repone el
  // tiempo completo.
  import { onMount } from 'svelte';

  import { parametroUuid } from '../../lib/alumno';
  import { mensajeDe } from '../../lib/api';
  import {
    contar,
    ESTADOS_INTENTO,
    ESTADOS_PREGUNTA,
    EVENTOS,
    marcarRevisadas,
    MODALIDADES,
    nombreCompleto,
    reabrir,
    verIntento,
    type DetalleIntento,
  } from '../../lib/docente';
  import { fechaYHora, hora, minutosYSegundos } from '../../lib/formato';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Boton from '../base/Boton.svelte';
  import CabeceraEvaluacion from './CabeceraEvaluacion.svelte';
  import Encabezado from './Encabezado.svelte';

  let yo: Yo | null = $state(null);
  let intento: DetalleIntento | null = $state(null);
  let elegidas: string[] = $state([]);
  let confirmando = $state(false);
  let ocupado = $state(false);
  let error = $state('');
  let exito = $state('');

  const sinRevisar = $derived(
    intento ? intento.eventos.filter((evento) => evento.alerta && !evento.revisado).length : 0,
  );

  onMount(async () => {
    try {
      yo = await exigirSesion('docente');
      if (!yo) return;
      const id = parametroUuid('i');
      if (!id) {
        error = 'El enlace no es válido. Vuelve a las alertas y entra de nuevo.';
        return;
      }
      intento = await verIntento(id);
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });

  async function revisar(): Promise<void> {
    if (!intento) return;
    ocupado = true;
    error = '';
    exito = '';
    try {
      const revisadas = await marcarRevisadas(intento.id);
      intento = await verIntento(intento.id);
      exito = `${contar(revisadas, 'alerta marcada', 'alertas marcadas')} como revisada${revisadas === 1 ? '' : 's'}.`;
    } catch (fallo) {
      error = mensajeDe(fallo);
    } finally {
      ocupado = false;
    }
  }

  async function confirmarReapertura(): Promise<void> {
    if (!intento || elegidas.length === 0) return;
    ocupado = true;
    error = '';
    exito = '';
    try {
      const cantidad = elegidas.length;
      intento = await reabrir(intento.id, elegidas);
      elegidas = [];
      exito = `Se ${cantidad === 1 ? 'reabrió 1 pregunta' : `reabrieron ${cantidad} preguntas`}. El alumno puede continuar la prueba desde su lista de pruebas.`;
    } catch (fallo) {
      error = mensajeDe(fallo);
    } finally {
      ocupado = false;
      confirmando = false;
    }
  }

  function duracion(milisegundos: number | null): string {
    return milisegundos === null ? '' : ` · ${minutosYSegundos(milisegundos)}`;
  }
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} />
  <main class="contenido">
    {#if intento}
      <CabeceraEvaluacion evaluacion={intento.evaluacion} seccion="intento" />

      <section class="ficha" aria-labelledby="titulo-alumno">
        <h2 id="titulo-alumno">{nombreCompleto(intento.alumno)}</h2>
        <dl>
          <div><dt>Intento</dt><dd>{ESTADOS_INTENTO.get(intento.estado) ?? intento.estado}</dd></div>
          <div><dt>Modalidad</dt><dd>{MODALIDADES.get(intento.modalidad)}</dd></div>
          <div><dt>Empezó</dt><dd>{fechaYHora(intento.iniciado_en)}</dd></div>
          {#if intento.finalizado_en}
            <div><dt>Terminó</dt><dd>{fechaYHora(intento.finalizado_en)}</dd></div>
          {/if}
          {#if intento.reabierto_en}
            <div>
              <dt>Reabierto</dt>
              <dd>{fechaYHora(intento.reabierto_en)} por {intento.reabierto_por}</dd>
            </div>
          {/if}
        </dl>
      </section>

      <Aviso mensaje={error} />
      <Aviso mensaje={exito} tipo="exito" />

      <section class="bloque" aria-labelledby="titulo-preguntas">
        <h2 id="titulo-preguntas">Preguntas</h2>
        {#if intento.se_puede_reabrir}
          <p class="texto-suave">
            Marca las preguntas sin responder que quieras reabrir. Vuelven con su tiempo completo y
            el alumno las rinde en el orden en que las vio.
          </p>
        {:else if intento.estado !== 'EN_CURSO'}
          <p class="texto-suave">
            Este intento ya no se puede reabrir: el plazo de la prueba terminó o la evaluación está
            cerrada.
          </p>
        {/if}
        <ol class="preguntas">
          {#each intento.preguntas as pregunta (pregunta.ref)}
            <li class="pregunta estado-{pregunta.estado.toLowerCase()}">
              <div class="cabeza">
                <span class="numero cifras">{pregunta.numero}</span>
                <span class="estado">{ESTADOS_PREGUNTA.get(pregunta.estado) ?? pregunta.estado}</span>
                {#if pregunta.correcta === true}
                  <span class="correcta">Correcta</span>
                {:else if pregunta.correcta === false}
                  <span class="incorrecta">Incorrecta</span>
                {/if}
                {#if pregunta.anulada}
                  <span class="anulada">Anulada</span>
                {/if}
              </div>
              <p class="texto">{pregunta.texto}</p>
              <p class="texto-suave dato">
                Usó {minutosYSegundos(Number(pregunta.segundos_usados) * 1000)} de
                {minutosYSegundos(pregunta.tiempo_segundos * 1000)}
                {#if intento.modalidad === 'NOTIA'}
                  · escuchó de nuevo {pregunta.repeticiones_audio}
                  {pregunta.repeticiones_audio === 1 ? 'vez' : 'veces'}
                {/if}
              </p>
              {#if pregunta.reabrible}
                <label class="elegir">
                  <input type="checkbox" value={pregunta.ref} bind:group={elegidas} />
                  Reabrir la pregunta {pregunta.numero}
                </label>
              {/if}
            </li>
          {/each}
        </ol>
        {#if intento.se_puede_reabrir}
          <div class="acciones">
            {#if confirmando}
              <p class="confirmar" role="status">
                ¿Reabrir {contar(elegidas.length, 'pregunta', 'preguntas')}? El intento vuelve a quedar
                en curso.
              </p>
              <Boton variante="texto" deshabilitado={ocupado} onclick={() => (confirmando = false)}>
                Cancelar
              </Boton>
              <Boton {ocupado} onclick={confirmarReapertura}>Sí, reabrir</Boton>
            {:else}
              <Boton
                variante="secundario"
                deshabilitado={elegidas.length === 0}
                onclick={() => (confirmando = true)}
              >
                {elegidas.length === 0
                  ? 'Elige preguntas para reabrir'
                  : `Reabrir ${contar(elegidas.length, 'pregunta', 'preguntas')}`}
              </Boton>
            {/if}
          </div>
        {/if}
      </section>

      <section class="bloque" aria-labelledby="titulo-eventos">
        <div class="titulo-con-accion">
          <h2 id="titulo-eventos">Eventos</h2>
          {#if sinRevisar}
            <Boton variante="secundario" {ocupado} onclick={revisar}>
              Marcar {contar(sinRevisar, 'alerta', 'alertas')} como revisada{sinRevisar === 1 ? '' : 's'}
            </Boton>
          {/if}
        </div>
        {#if intento.eventos.length === 0}
          <p class="vacio">No se registraron eventos en este intento.</p>
        {:else}
          <ol class="eventos">
            {#each intento.eventos as evento, indice (indice)}
              <li class:alerta={evento.alerta} class:revisado={evento.revisado}>
                <span class="hora cifras">{hora(new Date(evento.registrado_en))}</span>
                <span>
                  {EVENTOS.get(evento.tipo) ?? evento.tipo}{duracion(evento.duracion_ms)}
                  {#if evento.pregunta}
                    <span class="texto-suave">· pregunta {evento.pregunta}</span>
                  {/if}
                </span>
                {#if evento.alerta}
                  <span class="marca-alerta">{evento.revisado ? 'Revisada' : 'Alerta'}</span>
                {/if}
              </li>
            {/each}
          </ol>
        {/if}
      </section>
    {:else if error}
      <Aviso mensaje={error} />
    {:else}
      <p class="vacio" role="status">Cargando el intento…</p>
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

  .ficha {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    padding: 1.5rem 1.75rem;
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  dl {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem 2rem;
    margin: 0;
  }

  dt {
    font-size: 0.8125rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  dd {
    margin: 0;
  }

  .bloque {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .titulo-con-accion {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
  }

  .preguntas,
  .eventos {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .pregunta {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    padding: 1.25rem 1.5rem;
    border-left: 6px solid var(--linea);
    border-radius: var(--radio);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  .estado-respondida {
    border-left-color: var(--grabado);
  }

  .estado-sin_tiempo,
  .estado-pasada,
  .estado-no_vista {
    border-left-color: var(--al-aire);
  }

  .cabeza {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem 0.75rem;
  }

  .numero {
    display: inline-grid;
    place-items: center;
    width: 2rem;
    height: 2rem;
    border-radius: 50%;
    background: var(--tinta);
    font-weight: 700;
    color: var(--papel);
  }

  .estado {
    font-weight: 700;
  }

  .correcta,
  .incorrecta,
  .anulada,
  .marca-alerta {
    padding: 0.125rem 0.625rem;
    border-radius: 999px;
    font-size: 0.8125rem;
    font-weight: 700;
  }

  .correcta {
    background: var(--grabado-fondo);
    color: var(--grabado);
  }

  .incorrecta,
  .marca-alerta {
    background: var(--error-fondo);
    color: var(--error-texto);
  }

  .anulada {
    background: var(--papel);
    color: var(--tinta-suave);
  }

  .texto {
    font-size: 1.0625rem;
  }

  .dato {
    font-size: 0.875rem;
  }

  .elegir {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    min-height: 44px;
    font-weight: 700;
    cursor: pointer;
  }

  .elegir input {
    width: 1.25rem;
    height: 1.25rem;
    accent-color: var(--senal);
  }

  .acciones {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 0.75rem;
  }

  .confirmar {
    font-weight: 700;
  }

  .eventos li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem 1rem;
    padding: 0.75rem 1.25rem;
    border-radius: var(--radio-chico);
    background: var(--superficie);
  }

  .eventos li.alerta:not(.revisado) {
    outline: 2px solid var(--al-aire);
  }

  .eventos li.revisado .marca-alerta {
    background: var(--grabado-fondo);
    color: var(--grabado);
  }

  .hora {
    font-weight: 700;
  }

  .vacio {
    padding: 1.5rem;
    border: 2px dashed var(--linea);
    border-radius: var(--radio-grande);
    text-align: center;
    color: var(--tinta-suave);
  }
</style>
