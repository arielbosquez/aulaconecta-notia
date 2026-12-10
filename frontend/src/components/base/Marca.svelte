<script lang="ts">
  // Marca de NotIA: cinco barras de un medidor de audio dentro de un cuadrado
  // redondeado. La barra central, la más alta, es la naranja "al aire".
  //
  // Con "animada", las barras suben una tras otra al cargar y después, cada
  // tanto, respiran como un medidor en pausa. Es solo CSS con transform y
  // opacity: sin JavaScript ni atributos style (la CSP no los permite), y sin
  // movimiento si el sistema pide reducirlo. La pantalla donde el alumno
  // rinde la prueba no la anima: ahí nada debe distraer.
  interface Props {
    // "clara" sobre fondos oscuros, "oscura" sobre papel.
    tono?: 'clara' | 'oscura';
    tamano?: number;
    conNombre?: boolean;
    animada?: boolean;
  }

  let { tono = 'oscura', tamano = 40, conNombre = true, animada = false }: Props = $props();

  // Barras centradas en la línea media del cuadrado (y = 22), de izquierda a
  // derecha. La tercera es el acento.
  const BARRAS = [
    { x: 7, alto: 10 },
    { x: 13.5, alto: 18 },
    { x: 20, alto: 26 },
    { x: 26.5, alto: 16 },
    { x: 33, alto: 21 },
  ];
  const ACENTO = 2;
</script>

<span class="marca" class:clara={tono === 'clara'} class:animada>
  <svg width={tamano} height={tamano} viewBox="0 0 44 44" aria-hidden="true" focusable="false">
    <rect class="fondo" width="44" height="44" rx="12" />
    {#each BARRAS as barra, indice (indice)}
      <rect
        class="barra"
        class:acento={indice === ACENTO}
        x={barra.x}
        y={22 - barra.alto / 2}
        width="4"
        height={barra.alto}
        rx="2"
      />
    {/each}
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

  .barra {
    fill: var(--papel);
    transform-box: fill-box;
    transform-origin: center;
  }

  .barra.acento {
    fill: var(--al-aire);
  }

  .clara {
    color: var(--papel);
  }

  .clara .fondo {
    fill: var(--papel);
  }

  .clara .barra {
    fill: var(--tinta);
  }

  .clara .barra.acento {
    fill: var(--al-aire);
  }

  .nombre {
    font-family: var(--letra-titulo);
    font-weight: 800;
    font-size: 2rem;
    letter-spacing: -0.02em;
  }

  /* Al cargar: las barras suben en secuencia, de izquierda a derecha. Después,
     cada 7 segundos, una ola suave las recorre y el acento se enciende. */
  .animada .barra {
    animation:
      subida 640ms cubic-bezier(0.2, 0.9, 0.3, 1.25) both,
      respiro 7s ease-in-out 1.6s infinite;
  }

  .animada .barra.acento {
    animation:
      subida 640ms cubic-bezier(0.2, 0.9, 0.3, 1.25) both,
      al-aire 7s ease-in-out 1.6s infinite;
  }

  .animada .barra:nth-of-type(2) { animation-delay: 0ms, 1600ms; }
  .animada .barra:nth-of-type(3) { animation-delay: 90ms, 1690ms; }
  .animada .barra:nth-of-type(4) { animation-delay: 180ms, 1780ms; }
  .animada .barra:nth-of-type(5) { animation-delay: 270ms, 1870ms; }
  .animada .barra:nth-of-type(6) { animation-delay: 360ms, 1960ms; }

  @keyframes subida {
    from {
      opacity: 0;
      transform: scaleY(0.15);
    }

    to {
      opacity: 1;
      transform: scaleY(1);
    }
  }

  @keyframes respiro {
    0%,
    82%,
    100% {
      transform: scaleY(1);
    }

    88% {
      transform: scaleY(0.55);
    }

    94% {
      transform: scaleY(1.08);
    }
  }

  @keyframes al-aire {
    0%,
    82%,
    100% {
      opacity: 1;
      transform: scaleY(1);
    }

    88% {
      opacity: 0.7;
      transform: scaleY(0.7);
    }

    94% {
      opacity: 1;
      transform: scaleY(1.15);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .animada .barra,
    .animada .barra.acento {
      animation: none;
    }
  }
</style>
