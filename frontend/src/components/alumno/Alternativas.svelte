<script lang="ts">
  // Las alternativas de la pregunta en curso: botones de opción nativos (con
  // flechas, Tab y Espacio funcionan como siempre), grandes y con su letra.
  // Las teclas 1 a 6 o A a F las elige desde cualquier parte de la pantalla
  // (lo maneja Prueba.svelte); elegir no envía nada: se confirma con
  // "Responder" o con Enter.
  import type { AlternativaParaAlumno } from '../../lib/alumno';

  interface Props {
    alternativas: AlternativaParaAlumno[];
    elegida: string | null;
    deshabilitada?: boolean;
  }

  let { alternativas, elegida = $bindable(), deshabilitada = false }: Props = $props();
</script>

<fieldset class="alternativas" disabled={deshabilitada}>
  <legend class="visualmente-oculto">Alternativas</legend>
  {#each alternativas as alternativa, indice (alternativa.id)}
    <label class="alternativa" class:elegida={elegida === alternativa.id}>
      <input
        type="radio"
        name="alternativa"
        value={alternativa.id}
        bind:group={elegida}
        aria-keyshortcuts="{indice + 1} {alternativa.letra}"
      />
      <span class="letra" aria-hidden="true">{alternativa.letra}</span>
      <span class="texto">
        <span class="visualmente-oculto">{alternativa.letra}. </span>{alternativa.texto}
      </span>
      <span class="marca-elegida" aria-hidden="true">
        <svg width="22" height="22" viewBox="0 0 20 20" focusable="false">
          <path d="M4.5 10.5l3.5 3.5 7.5-8" />
        </svg>
      </span>
    </label>
  {/each}
</fieldset>

<style>
  .alternativas {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.875rem;
    margin: 0;
    padding: 0;
    border: 0;
  }

  .alternativa {
    position: relative;
    display: flex;
    align-items: center;
    gap: 1rem;
    min-height: 4.75rem;
    padding: 0.875rem 1.25rem;
    border: 2px solid var(--linea);
    border-radius: var(--radio-grande);
    background: var(--superficie);
    font-size: 1.1875rem;
    line-height: 1.35;
    cursor: pointer;
    transition:
      border-color 120ms ease,
      background-color 120ms ease;
  }

  .alternativa:hover {
    border-color: var(--borde-campo);
  }

  /* El botón nativo queda invisible pero sigue recibiendo el foco y el teclado. */
  input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }

  .alternativa:has(input:focus-visible) {
    outline: 3px solid var(--senal);
    outline-offset: 3px;
  }

  .letra {
    display: inline-grid;
    flex: none;
    place-items: center;
    width: 2.75rem;
    height: 2.75rem;
    border: 2px solid var(--tinta);
    border-radius: var(--radio-chico);
    font: 700 1.25rem var(--letra-cifras);
  }

  .texto {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }

  .marca-elegida {
    display: none;
    flex: none;
  }

  .marca-elegida svg {
    fill: none;
    stroke: currentColor;
    stroke-width: 2.6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  /* Elegida: borde, fondo, letra invertida y un ticket. No depende solo del color. */
  .elegida {
    border-color: var(--senal);
    background: var(--senal-suave);
  }

  .elegida .letra {
    border-color: var(--senal);
    background: var(--senal);
    color: #fff;
  }

  .elegida .marca-elegida {
    display: inline-flex;
    color: var(--senal);
  }

  fieldset:disabled .alternativa {
    cursor: not-allowed;
    opacity: 0.7;
  }

  @media (max-width: 44rem) {
    .alternativas {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
