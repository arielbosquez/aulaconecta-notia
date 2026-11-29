<script lang="ts">
  // Temporizador de la pregunta en curso (sección 14.3): número y anillo que
  // se vacía. Cuenta hacia atrás en el navegador desde el `restante_ms` que
  // mandó el servidor y se vuelve a sincronizar cada vez que llega una
  // respuesta nueva. Cuando la cuenta local llega a cero no decide nada:
  // avisa con `alAgotarse` para que se le pregunte al servidor.
  //
  // No depende solo del color: el número siempre está, el anillo se vacía y
  // en los últimos segundos aparece el texto "Últimos segundos". El lector de
  // pantalla oye el tiempo al llegar la pregunta y al cruzar 1 minuto, 30 y
  // 10 segundos, no cada segundo.
  import { onDestroy, onMount } from 'svelte';

  import { duracionEnPalabras, minutosYSegundos } from '../../lib/formato';
  import { anuncioAlCruzar, esUrgente, fraccionRestante, RelojLocal } from '../../lib/reloj';

  interface Props {
    // Un objeto nuevo por cada respuesta del servidor (aunque traiga el mismo número).
    servidor: { ref: string; restante_ms: number; tiempo_total_ms: number };
    alAgotarse: () => void;
  }

  let { servidor, alAgotarse }: Props = $props();

  const RADIO = 26;
  const CIRCUNFERENCIA = 2 * Math.PI * RADIO;
  const PASO_MS = 250;

  const reloj = new RelojLocal();
  let restante = $state(0);
  let anuncio = $state('');
  let avisado = false;
  let refAnterior = '';
  let intervalo: ReturnType<typeof setInterval> | undefined;

  const fraccion = $derived(fraccionRestante(restante, servidor.tiempo_total_ms));
  const desplazamiento = $derived(CIRCUNFERENCIA * (1 - fraccion));
  const urgente = $derived(esUrgente(restante, servidor.tiempo_total_ms));

  $effect(() => {
    // Cada respuesta del servidor vuelve a fijar la cuenta.
    reloj.sincronizar(servidor.restante_ms);
    restante = reloj.restante();
    avisado = false;
    if (servidor.ref !== refAnterior) {
      refAnterior = servidor.ref;
      anuncio = `Tiempo para esta pregunta: ${duracionEnPalabras(restante)}.`;
    }
  });

  function avanzar(): void {
    const antes = restante;
    restante = reloj.restante();
    const cruce = anuncioAlCruzar(antes, restante);
    if (cruce) anuncio = cruce;
    if (restante <= 0 && !avisado) {
      avisado = true;
      alAgotarse();
    }
  }

  onMount(() => {
    intervalo = setInterval(avanzar, PASO_MS);
  });

  onDestroy(() => clearInterval(intervalo));
</script>

<div class="temporizador" class:urgente class:agotado={restante <= 0}>
  <svg width="64" height="64" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
    <circle class="pista" cx="32" cy="32" r={RADIO} />
    <circle
      class="anillo"
      cx="32"
      cy="32"
      r={RADIO}
      stroke-dasharray={CIRCUNFERENCIA}
      stroke-dashoffset={desplazamiento}
      transform="rotate(-90 32 32)"
    />
  </svg>
  <div class="lectura">
    <span class="etiqueta">{urgente ? 'Últimos segundos' : 'Tiempo'}</span>
    <span class="numero cifras" role="timer" aria-label="Tiempo restante">
      {minutosYSegundos(restante)}
    </span>
  </div>
  <p class="visualmente-oculto" aria-live="polite">{anuncio}</p>
</div>

<style>
  .temporizador {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0.375rem 1.125rem 0.375rem 0.375rem;
    border: 2px solid var(--linea);
    border-radius: 999px;
    background: var(--superficie);
  }

  .pista {
    fill: none;
    stroke: var(--linea-suave);
    stroke-width: 7;
  }

  .anillo {
    fill: none;
    stroke: var(--tinta);
    stroke-width: 7;
    stroke-linecap: round;
    transition: stroke-dashoffset 250ms linear;
  }

  .lectura {
    display: flex;
    flex-direction: column;
    line-height: 1.1;
  }

  .etiqueta {
    font-size: 0.8125rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--tinta-suave);
  }

  .numero {
    min-width: 4.5ch;
    font-size: 2rem;
    font-weight: 700;
  }

  /* Al aire: el naranja se reserva para el reloj cuando apremia, siempre con texto. */
  .urgente {
    border-color: var(--al-aire);
  }

  .urgente .anillo {
    stroke: var(--al-aire);
  }

  .urgente .etiqueta,
  .urgente .numero {
    color: var(--al-aire-texto);
  }

  .agotado .numero {
    color: var(--tinta-suave);
  }
</style>
