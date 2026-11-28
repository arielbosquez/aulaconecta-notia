<script lang="ts">
  // Marca de agua de la prueba (sección 14.3): el nombre del alumno y la hora
  // en mosaico diagonal sobre toda la pantalla, con baja opacidad y sin
  // bloquear los clics (pointer-events: none). Si alguien fotografía o
  // captura la pantalla, la imagen dice de quién es y cuándo se tomó.
  //
  // Es un SVG con un patrón: el texto se escapa como cualquier texto de
  // Svelte y no hace falta ningún atributo style (la CSP no los permite).
  import { onDestroy, onMount } from 'svelte';

  import { hora as formatoHora } from '../../lib/formato';

  interface Props {
    nombre: string;
  }

  let { nombre }: Props = $props();

  const ACTUALIZAR_CADA_MS = 30_000;
  // Ancho aproximado de cada carácter a 18 px, para que el texto no se corte.
  const ANCHO_POR_CARACTER = 10;

  let ahora = $state(new Date());
  let intervalo: ReturnType<typeof setInterval> | undefined;

  const texto = $derived(`${nombre} · ${formatoHora(ahora)}`);
  const ancho = $derived(Math.max(320, texto.length * ANCHO_POR_CARACTER + 80));

  onMount(() => {
    intervalo = setInterval(() => (ahora = new Date()), ACTUALIZAR_CADA_MS);
  });

  onDestroy(() => clearInterval(intervalo));
</script>

<svg class="marca-de-agua" data-marca-de-agua aria-hidden="true" focusable="false">
  <defs>
    <pattern
      id="patron-marca-de-agua"
      width={ancho}
      height="180"
      patternUnits="userSpaceOnUse"
      patternTransform="rotate(-30)"
    >
      <!-- La segunda fila va corrida media baldosa; su copia a la izquierda
           completa lo que se corta en el borde derecho. -->
      <text x="20" y="50">{texto}</text>
      <text x={20 + ancho / 2} y="140">{texto}</text>
      <text x={20 - ancho / 2} y="140">{texto}</text>
    </pattern>
  </defs>
  <rect width="100%" height="100%" fill="url(#patron-marca-de-agua)" />
</svg>

<style>
  .marca-de-agua {
    position: fixed;
    inset: 0;
    z-index: 50;
    width: 100%;
    height: 100%;
    pointer-events: none;
    opacity: 0.09;
  }

  /* Tinta con un borde claro: se nota igual sobre el papel y sobre la cabina oscura. */
  text {
    fill: var(--tinta);
    stroke: var(--papel);
    stroke-width: 1.2px;
    paint-order: stroke;
    font: 700 18px var(--letra-texto);
  }
</style>
