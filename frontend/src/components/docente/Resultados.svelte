<script lang="ts">
  // /docente/resultados/?e=<id>: resultados por alumno y por pregunta (CU-13).
  //
  // Puntajes, porcentajes, notas y el promedio llegan calculados del servidor
  // (la nota, con la función de PostgreSQL). Al anular o corregir una
  // pregunta, el servidor recalcula y devuelve todo de nuevo: aquí no se
  // calcula ninguna nota. Cada acción que cambia notas pide confirmación.
  import { onMount, tick } from 'svelte';

  import { parametroUuid } from '../../lib/alumno';
  import { mensajeDe } from '../../lib/api';
  import {
    anularPregunta,
    contar,
    corregirPregunta,
    descargarCsv,
    ESTADOS_INTENTO,
    ESTADOS_RESULTADO,
    marcarSinNota,
    MODALIDADES,
    nombreCompleto,
    permitirRevision,
    publicarNotas,
    RUTAS_DOCENTE,
    verResultados,
    type Resultados,
  } from '../../lib/docente';
  import { nota, porcentaje } from '../../lib/formato';
  import { exigirSesion, type Yo } from '../../lib/sesion';
  import Aviso from '../base/Aviso.svelte';
  import Boton from '../base/Boton.svelte';
  import CabeceraEvaluacion from './CabeceraEvaluacion.svelte';
  import Encabezado from './Encabezado.svelte';

  interface Pendiente {
    mensaje: string;
    confirmar: string;
    accion: () => Promise<Resultados>;
    exito: (respuesta: Resultados) => string;
  }

  let yo: Yo | null = $state(null);
  let datos: Resultados | null = $state(null);
  let pendiente: Pendiente | null = $state(null);
  let caja: HTMLDivElement | undefined = $state();
  let ocupado = $state(false);
  let descargando = $state(false);
  let cambiandoRevision = $state(false);
  let error = $state('');
  let exito = $state('');

  onMount(async () => {
    try {
      yo = await exigirSesion('docente');
      if (!yo) return;
      const evaluacion = parametroUuid('e');
      if (!evaluacion) {
        error = 'El enlace no es válido. Vuelve a tus cursos y entra de nuevo.';
        return;
      }
      datos = await verResultados(evaluacion);
    } catch (fallo) {
      error = mensajeDe(fallo);
    }
  });

  async function pedirConfirmacion(nuevo: Pendiente): Promise<void> {
    error = '';
    exito = '';
    pendiente = nuevo;
    await tick();
    caja?.focus();
  }

  async function confirmar(): Promise<void> {
    if (!pendiente) return;
    const { accion, exito: mensajeDeExito } = pendiente;
    ocupado = true;
    try {
      const respuesta = await accion();
      datos = respuesta;
      exito = mensajeDeExito(respuesta);
    } catch (fallo) {
      error = mensajeDe(fallo);
    } finally {
      ocupado = false;
      pendiente = null;
    }
  }

  async function exportar(): Promise<void> {
    if (!datos) return;
    descargando = true;
    error = '';
    try {
      await descargarCsv(datos.evaluacion.id, 'resultados.csv');
    } catch (fallo) {
      error = mensajeDe(fallo);
    } finally {
      descargando = false;
    }
  }

  function publicar(): void {
    if (!datos) return;
    const id = datos.evaluacion.id;
    void pedirConfirmacion({
      mensaje: `¿Publicar ${contar(datos.resumen.por_publicar, 'nota', 'notas')}? Cada alumno verá la suya en "Mis notas".`,
      confirmar: 'Sí, publicar',
      accion: () => publicarNotas(id),
      exito: (r) =>
        r.publicados_ahora
          ? `Se ${r.publicados_ahora === 1 ? 'publicó 1 nota' : `publicaron ${r.publicados_ahora} notas`}.`
          : 'No había notas nuevas por publicar.',
    });
  }

  // La revisión no cambia notas: se aplica sin confirmación y se puede deshacer.
  async function cambiarRevision(evento: Event): Promise<void> {
    if (!datos) return;
    const casilla = evento.currentTarget as HTMLInputElement;
    const permitida = casilla.checked;
    error = '';
    exito = '';
    cambiandoRevision = true;
    try {
      datos = await permitirRevision(datos.evaluacion.id, permitida);
      exito = permitida
        ? 'Los alumnos podrán revisar su prueba cuando su nota esté publicada y la ventana haya cerrado.'
        : 'Los alumnos ya no pueden revisar su prueba.';
    } catch (fallo) {
      casilla.checked = !permitida;
      error = mensajeDe(fallo);
    } finally {
      cambiandoRevision = false;
    }
  }

  function cambiarSinNota(alumno: Resultados['alumnos'][number], sinNota: boolean): void {
    if (!datos) return;
    const id = datos.evaluacion.id;
    void pedirConfirmacion({
      mensaje: sinNota
        ? `¿Dejar a ${nombreCompleto(alumno)} sin nota en esta evaluación? No verá ninguna nota.`
        : `¿Quitar "sin nota" a ${nombreCompleto(alumno)}?`,
      confirmar: sinNota ? 'Sí, dejar sin nota' : 'Sí, quitar',
      accion: () => marcarSinNota(id, alumno.id, sinNota),
      exito: () => (sinNota ? 'Quedó sin nota.' : 'Se quitó "sin nota".'),
    });
  }

  function cambiarAnulada(pregunta: Resultados['preguntas'][number]): void {
    const anular = !pregunta.anulada;
    void pedirConfirmacion({
      mensaje: anular
        ? `¿Anular la pregunta ${pregunta.orden}? Dejará de contar para todos y se recalcularán las notas.`
        : `¿Volver a contar la pregunta ${pregunta.orden}? Se recalcularán las notas.`,
      confirmar: anular ? 'Sí, anular' : 'Sí, volver a contarla',
      accion: () => anularPregunta(pregunta.id, anular),
      exito: () =>
        anular
          ? `Pregunta ${pregunta.orden} anulada. Las notas se recalcularon.`
          : `La pregunta ${pregunta.orden} vuelve a contar. Las notas se recalcularon.`,
    });
  }

  function corregir(
    pregunta: Resultados['preguntas'][number],
    alternativa: Resultados['preguntas'][number]['alternativas'][number],
  ): void {
    void pedirConfirmacion({
      mensaje: `¿Marcar la ${alternativa.letra} como correcta en la pregunta ${pregunta.orden}? Se recalcularán las notas de todos.`,
      confirmar: 'Sí, corregir',
      accion: () => corregirPregunta(pregunta.id, alternativa.id),
      exito: () =>
        `La ${alternativa.letra} es ahora la correcta en la pregunta ${pregunta.orden}. Las notas se recalcularon.`,
    });
  }
</script>

{#if yo}
  <Encabezado nombre={yo.nombre} />
  <main class="contenido">
    {#if datos}
      <CabeceraEvaluacion evaluacion={datos.evaluacion} seccion="resultados" />

      <section class="resumen" aria-label="Resumen">
        <div><span class="cifra cifras">{datos.resumen.asignados}</span> asignados</div>
        <div><span class="cifra cifras">{datos.resumen.terminados}</span> terminaron</div>
        <div><span class="cifra cifras">{datos.resumen.en_curso}</span> en curso</div>
        <div>
          <span class="cifra cifras">{datos.resumen.promedio ? nota(datos.resumen.promedio) : '—'}</span>
          promedio
        </div>
        <div><span class="cifra cifras">{datos.resumen.publicados}</span> publicadas</div>
      </section>
      <p class="texto-suave escala">
        Exigencia {datos.evaluacion.exigencia} %, escala de {nota(datos.evaluacion.nota_minima)} a
        {nota(datos.evaluacion.nota_maxima)}. Las notas las calcula el servidor.
      </p>

      <div class="publicar">
        <Boton deshabilitado={datos.resumen.por_publicar === 0 || ocupado} onclick={publicar}>
          {datos.resumen.por_publicar === 0
            ? 'No hay notas por publicar'
            : `Publicar ${contar(datos.resumen.por_publicar, 'nota', 'notas')}`}
        </Boton>
        <Boton variante="secundario" ocupado={descargando} onclick={exportar}>
          Descargar planilla (CSV)
        </Boton>
      </div>

      <div class="revision">
        <label class="opcion">
          <input
            type="checkbox"
            checked={datos.evaluacion.revision_permitida}
            disabled={cambiandoRevision}
            aria-describedby="ayuda-revision"
            onchange={cambiarRevision}
          />
          <span>Permitir que los alumnos revisen su prueba</span>
        </label>
        <p id="ayuda-revision" class="texto-suave">
          Cada alumno verá el texto de las preguntas, lo que marcó y la respuesta correcta, solo
          cuando su nota esté publicada y la ventana de la prueba haya cerrado para todos.
        </p>
      </div>

      {#if pendiente}
        <div class="confirmacion" role="alertdialog" aria-labelledby="pregunta-confirmacion" tabindex="-1" bind:this={caja}>
          <p id="pregunta-confirmacion">{pendiente.mensaje}</p>
          <div class="botones">
            <Boton variante="texto" deshabilitado={ocupado} onclick={() => (pendiente = null)}>Cancelar</Boton>
            <Boton {ocupado} onclick={confirmar}>{pendiente.confirmar}</Boton>
          </div>
        </div>
      {/if}
      <Aviso mensaje={error} />
      <Aviso mensaje={exito} tipo="exito" />

      <section class="bloque" aria-labelledby="titulo-alumnos">
        <h2 id="titulo-alumnos">Por alumno</h2>
        <table>
          <caption class="visualmente-oculto">Resultados por alumno</caption>
          <thead>
            <tr>
              <th scope="col">Alumno</th>
              <th scope="col">Intento</th>
              <th scope="col">Puntaje</th>
              <th scope="col">Nota</th>
              <th scope="col">Estado</th>
              <th scope="col"><span class="visualmente-oculto">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {#each datos.alumnos as alumno (alumno.id)}
              <tr>
                <th scope="row">
                  {nombreCompleto(alumno)}
                  <span class="texto-suave detalle">{MODALIDADES.get(alumno.modalidad)}</span>
                </th>
                <td>
                  {#if alumno.intento}
                    <a href={RUTAS_DOCENTE.intento(alumno.intento.id)}>
                      {ESTADOS_INTENTO.get(alumno.intento.estado) ?? alumno.intento.estado}<span
                        class="visualmente-oculto"
                      >
                        : ver el intento de {nombreCompleto(alumno)}</span
                      >
                    </a>
                  {:else}
                    <span class="texto-suave">No rindió</span>
                  {/if}
                </td>
                <td class="cifras">
                  {#if alumno.puntaje_obtenido !== null}
                    {alumno.puntaje_obtenido.replace('.', ',')} / {alumno.puntaje_total?.replace('.', ',')}
                    <span class="texto-suave detalle">{porcentaje(alumno.porcentaje)}</span>
                  {:else}
                    —
                  {/if}
                </td>
                <td class="nota cifras">{alumno.nota ? nota(alumno.nota) : '—'}</td>
                <td>
                  <span class="estado estado-{alumno.estado.toLowerCase()}">
                    {ESTADOS_RESULTADO.get(alumno.estado) ?? alumno.estado}
                  </span>
                </td>
                <td>
                  {#if alumno.estado !== 'PUBLICADO' && alumno.intento?.estado !== 'EN_CURSO'}
                    {#if alumno.estado === 'SIN_NOTA'}
                      <Boton variante="texto" deshabilitado={ocupado} onclick={() => cambiarSinNota(alumno, false)}>
                        Quitar "sin nota"<span class="visualmente-oculto"> a {nombreCompleto(alumno)}</span>
                      </Boton>
                    {:else}
                      <Boton variante="texto" deshabilitado={ocupado} onclick={() => cambiarSinNota(alumno, true)}>
                        Dejar sin nota<span class="visualmente-oculto"> a {nombreCompleto(alumno)}</span>
                      </Boton>
                    {/if}
                  {/if}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </section>

      <section class="bloque" aria-labelledby="titulo-preguntas">
        <h2 id="titulo-preguntas">Por pregunta</h2>
        <p class="texto-suave">
          Si una pregunta estaba mal planteada, anúlala; si la clave estaba mal, marca la alternativa
          correcta. En ambos casos el servidor recalcula las notas de todos, también las ya
          publicadas.
        </p>
        <ol class="preguntas">
          {#each datos.preguntas as pregunta (pregunta.id)}
            <li class="pregunta" class:anulada={pregunta.anulada}>
              <div class="cabeza">
                <span class="numero cifras">{pregunta.orden}</span>
                <span class="texto-suave">
                  {contar(pregunta.puntaje, 'punto', 'puntos')},
                  {pregunta.logro === null ? 'sin intentos terminados' : `${porcentaje(pregunta.logro)} de logro`}
                </span>
                {#if pregunta.anulada}<span class="marca-anulada">Anulada</span>{/if}
                <span class="accion-pregunta">
                  <Boton variante="secundario" deshabilitado={ocupado} onclick={() => cambiarAnulada(pregunta)}>
                    {pregunta.anulada ? 'Volver a contarla' : 'Anular'}<span class="visualmente-oculto">
                      la pregunta {pregunta.orden}</span
                    >
                  </Boton>
                </span>
              </div>
              <p class="texto">{pregunta.texto}</p>
              <ul class="alternativas">
                {#each pregunta.alternativas as alternativa (alternativa.id)}
                  <li class:correcta={alternativa.es_correcta}>
                    <span class="letra cifras">{alternativa.letra}</span>
                    <span class="texto-alternativa">{alternativa.texto}</span>
                    <span class="conteo texto-suave">
                      {contar(alternativa.elegida_por, 'alumno', 'alumnos')}
                    </span>
                    {#if alternativa.es_correcta}
                      <span class="marca-correcta">Correcta</span>
                    {:else}
                      <Boton variante="texto" deshabilitado={ocupado} onclick={() => corregir(pregunta, alternativa)}>
                        Marcar como correcta<span class="visualmente-oculto">
                          la {alternativa.letra} de la pregunta {pregunta.orden}</span
                        >
                      </Boton>
                    {/if}
                  </li>
                {/each}
              </ul>
              <p class="texto-suave detalle">
                {contar(pregunta.respondidas, 'respondió', 'respondieron')},
                {pregunta.sin_responder} sin responder
              </p>
            </li>
          {/each}
        </ol>
      </section>
    {:else if error}
      <Aviso mensaje={error} />
    {:else}
      <p class="cargando" role="status">Cargando los resultados…</p>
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
    max-width: 68rem;
    margin: 0 auto;
    padding: 2rem 1.5rem 4rem;
  }

  .resumen {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
  }

  .resumen > div {
    display: flex;
    flex-direction: column;
    min-width: 8rem;
    padding: 1rem 1.25rem;
    border-radius: var(--radio);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
    color: var(--tinta-suave);
  }

  .cifra {
    font-size: 2rem;
    font-weight: 700;
    color: var(--tinta);
  }

  .escala {
    font-size: 0.9375rem;
  }

  .publicar {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
  }

  .revision {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    padding: 1rem 1.25rem;
    border: 1px solid var(--linea);
    border-radius: var(--radio);
    background: var(--superficie);
  }

  .opcion {
    display: inline-flex;
    align-items: center;
    gap: 0.75rem;
    min-height: 44px;
    font-weight: 700;
    cursor: pointer;
  }

  .opcion input {
    width: 1.375rem;
    height: 1.375rem;
    accent-color: var(--senal);
  }

  .revision p {
    margin: 0;
  }

  .confirmacion {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem 1.5rem;
    padding: 1rem 1.5rem;
    border: 2px solid var(--senal);
    border-radius: var(--radio);
    background: var(--senal-suave);
    font-weight: 700;
  }

  .botones {
    display: flex;
    gap: 0.5rem;
  }

  .bloque {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    margin-top: 0.5rem;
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
    padding: 0.75rem 1rem;
    border-bottom: 1px solid var(--linea-suave);
    text-align: left;
    vertical-align: middle;
  }

  thead th {
    font-size: 0.8125rem;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  .detalle {
    display: block;
    font-size: 0.875rem;
    font-weight: 400;
  }

  .nota {
    font-size: 1.375rem;
    font-weight: 700;
  }

  .estado {
    display: inline-block;
    padding: 0.125rem 0.625rem;
    border-radius: 999px;
    background: var(--papel);
    font-size: 0.875rem;
    font-weight: 700;
  }

  .estado-calculado {
    background: var(--senal-suave);
    color: var(--senal-oscura);
  }

  .estado-publicado {
    background: var(--grabado-fondo);
    color: var(--grabado);
  }

  .estado-sin_nota {
    background: var(--error-fondo);
    color: var(--error-texto);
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
    padding: 1.25rem 1.5rem;
    border-radius: var(--radio-grande);
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
  }

  .pregunta.anulada .texto,
  .pregunta.anulada .alternativas {
    opacity: 0.6;
  }

  .cabeza {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem 0.75rem;
  }

  .accion-pregunta {
    margin-left: auto;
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

  .texto {
    font-size: 1.0625rem;
  }

  .alternativas {
    display: flex;
    flex-direction: column;
    gap: 0.375rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .alternativas li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.25rem 0.75rem;
    padding: 0.375rem 0.75rem;
    border-radius: var(--radio-chico);
  }

  .alternativas li.correcta {
    background: var(--grabado-fondo);
  }

  .letra {
    font-weight: 700;
  }

  .texto-alternativa {
    flex: 1;
    min-width: 10rem;
  }

  .marca-correcta,
  .marca-anulada {
    padding: 0.125rem 0.625rem;
    border-radius: 999px;
    font-size: 0.8125rem;
    font-weight: 700;
  }

  .marca-correcta {
    background: var(--grabado);
    color: #fff;
  }

  .marca-anulada {
    background: var(--error-fondo);
    color: var(--error-texto);
  }

  .cargando {
    padding: 2rem;
    text-align: center;
    color: var(--tinta-suave);
  }
</style>
