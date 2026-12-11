<script lang="ts">
  // Marca de NotIA: una onda de sonido dentro de un cuadrado redondeado.
  //
  // Con "animada", la línea de pulso se dibuja de izquierda a derecha una
  // sola vez al cargar (stroke-dasharray y stroke-dashoffset, 0,8 s). Es solo
  // CSS, sin JavaScript ni atributos style (la CSP no los permite), y no se
  // anima si el sistema pide reducir el movimiento. La pantalla donde el
  // alumno rinde la prueba no la anima.
  interface Props {
    // "clara" sobre fondos oscuros, "oscura" sobre papel.
    tono?: 'clara' | 'oscura';
    tamano?: number;
    conNombre?: boolean;
    animada?: boolean;
  }

  let { tono = 'oscura', tamano = 40, conNombre = true, animada = false }: Props = $props();
</script>

<span class="marca" class:clara={tono === 'clara'} class:animada>
  <svg width={tamano} height={tamano} viewBox="0 0 44 44" aria-hidden="true" focusable="false">
    <rect class="fondo" width="44" height="44" rx="12" />
    <path class="onda" d="M9 22h4l3-8 4 16 4-12 3 8 3-4h5" pathLength="1" />
  </svg>
  {#if conNombre}
    <span class="nombre">NotIA</span>
  {/if}
</span>

<style>
  .marca {
    display: inline-flex;
    align-items: center;
    gap: 0.75rem;
    color: var(--tinta);
  }

  .fondo {
    fill: var(--tinta);
  }

  .onda {
    fill: none;
    stroke: var(--papel);
    stroke-width: 2.6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .clara {
    color: var(--papel);
  }

  .clara .fondo {
    fill: var(--papel);
  }

  .clara .onda {
    stroke: var(--tinta);
  }

  /* pathLength="1": el largo del trazo vale 1, así el guion cubre la línea entera. */
  .animada .onda {
    stroke-dasharray: 1;
    stroke-dashoffset: 0;
    animation: trazo 800ms cubic-bezier(0.45, 0, 0.2, 1) 150ms 1 both;
  }

  @keyframes trazo {
    from {
      stroke-dashoffset: 1;
    }

    to {
      stroke-dashoffset: 0;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .animada .onda {
      animation: none;
    }
  }

  .nombre {
    font-family: var(--letra-titulo);
    font-weight: 800;
    font-size: 2rem;
    letter-spacing: -0.02em;
  }
</style>
