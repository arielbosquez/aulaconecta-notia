<script lang="ts">
  // Cabecera de las pantallas de una evaluación: el curso, el título, el
  // momento de la ventana (lo decide el servidor) y las tres secciones.
  import { fechaYHora } from '../../lib/formato';
  import { RUTAS_DOCENTE, VENTANAS, type EvaluacionDocente } from '../../lib/docente';

  interface Props {
    evaluacion: EvaluacionDocente;
    seccion: 'asignar' | 'alertas' | 'resultados' | 'intento';
  }

  let { evaluacion, seccion }: Props = $props();

  const secciones = $derived([
    { id: 'asignar', nombre: 'Modalidades', ruta: RUTAS_DOCENTE.asignar(evaluacion.id) },
    { id: 'alertas', nombre: 'Alertas e intentos', ruta: RUTAS_DOCENTE.alertas(evaluacion.id) },
    { id: 'resultados', nombre: 'Resultados y notas', ruta: RUTAS_DOCENTE.resultados(evaluacion.id) },
  ]);
</script>

<div class="cabecera">
  <a class="volver" href={RUTAS_DOCENTE.cursos}>← Mis cursos</a>
  <p class="curso">{evaluacion.curso.nombre} · {evaluacion.asignatura}</p>
  <h1>{evaluacion.titulo}</h1>
  <p class="ventana ventana-{evaluacion.ventana.toLowerCase()}">
    <span class="punto" aria-hidden="true"></span>
    <span>{VENTANAS.get(evaluacion.ventana) ?? evaluacion.ventana}</span>
    {#if evaluacion.ventana !== 'BORRADOR'}
      <span class="texto-suave">
        · del {fechaYHora(evaluacion.inicio)} al {fechaYHora(evaluacion.fin)}
      </span>
    {/if}
  </p>
  <nav class="secciones" aria-label="Secciones de la evaluación">
    {#each secciones as item (item.id)}
      <a
        href={item.ruta}
        aria-current={seccion === item.id || (seccion === 'intento' && item.id === 'alertas')
          ? 'page'
          : undefined}
      >
        {item.nombre}
      </a>
    {/each}
  </nav>
</div>

<style>
  .cabecera {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .volver {
    align-self: flex-start;
    font-size: 0.9375rem;
  }

  .curso {
    font-size: 0.875rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  .ventana {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.25rem 0.5rem;
    font-weight: 700;
  }

  .punto {
    width: 0.75rem;
    height: 0.75rem;
    border-radius: 50%;
    background: var(--linea);
  }

  .ventana-abierta .punto {
    background: var(--al-aire);
  }

  .ventana-proxima .punto {
    background: var(--senal);
  }

  .ventana-terminada .punto {
    background: var(--grabado);
  }

  .secciones {
    display: flex;
    flex-wrap: wrap;
    gap: 0.25rem;
    margin-top: 0.75rem;
    padding: 0.25rem;
    border-radius: 999px;
    background: var(--superficie);
    box-shadow: var(--sombra-tarjeta);
    align-self: flex-start;
  }

  .secciones a {
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    padding: 0 1.25rem;
    border-radius: 999px;
    color: var(--tinta);
    text-decoration: none;
  }

  .secciones a:hover {
    background: var(--senal-suave);
  }

  .secciones a[aria-current='page'] {
    background: var(--tinta);
    color: var(--papel);
  }
</style>
