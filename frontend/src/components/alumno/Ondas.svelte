<script lang="ts">
  // Las ondas de la marca, que se mueven mientras suena un audio. Es solo
  // decoración: quien usa lector de pantalla se entera por el texto del botón
  // ("Sonando…"), no por esto. Con prefers-reduced-motion quedan quietas.
  interface Props {
    activa?: boolean;
    tono?: 'clara' | 'oscura';
  }

  let { activa = false, tono = 'oscura' }: Props = $props();

  // Alturas fijas (clases, no atributos style: la CSP no los permite).
  const ALTURAS = [4, 7, 10, 13, 9, 12, 15, 11, 8, 12, 14, 10, 6, 9, 5];
</script>

<span class="ondas" class:activa class:clara={tono === 'clara'} aria-hidden="true">
  {#each ALTURAS as alto, indice (indice)}
    <span class="onda alto-{alto}"></span>
  {/each}
</span>

<style>
  .ondas {
    display: inline-flex;
    align-items: center;
    gap: 0.3125rem;
    height: 4rem;
  }

  .onda {
    width: 0.4375rem;
    border-radius: 4px;
    background: var(--tinta-suave);
    transform-origin: center;
    transition: background-color 200ms ease;
  }

  .clara .onda {
    background: #8f98ae;
  }

  .activa .onda {
    background: var(--al-aire);
    animation: latido 900ms ease-in-out infinite alternate;
  }

  .activa .onda:nth-child(3n) {
    animation-delay: -300ms;
  }

  .activa .onda:nth-child(3n + 1) {
    animation-delay: -600ms;
  }

  .activa .onda:nth-child(4n) {
    animation-duration: 700ms;
  }

  @keyframes latido {
    from {
      transform: scaleY(0.35);
    }

    to {
      transform: scaleY(1);
    }
  }

  .alto-4 { height: 24%; }
  .alto-5 { height: 30%; }
  .alto-6 { height: 36%; }
  .alto-7 { height: 42%; }
  .alto-8 { height: 48%; }
  .alto-9 { height: 54%; }
  .alto-10 { height: 60%; }
  .alto-11 { height: 66%; }
  .alto-12 { height: 74%; }
  .alto-13 { height: 82%; }
  .alto-14 { height: 90%; }
  .alto-15 { height: 100%; }
</style>
