<script lang="ts">
  // Barra superior de las pantallas del alumno (fuera de la prueba): la
  // marca, las dos secciones y el cierre de sesión. La sección actual se
  // anuncia con aria-current.
  import { RUTAS_ALUMNO } from '../../lib/alumno';
  import { cerrarSesion } from '../../lib/sesion';
  import Boton from '../base/Boton.svelte';
  import Marca from '../base/Marca.svelte';

  interface Props {
    nombre: string;
    seccion: 'pruebas' | 'resultados' | 'ninguna';
  }

  let { nombre, seccion }: Props = $props();
  let saliendo = $state(false);

  async function salir(): Promise<void> {
    saliendo = true;
    await cerrarSesion();
  }
</script>

<header class="encabezado">
  <a class="inicio" href={RUTAS_ALUMNO.pruebas} aria-label="NotIA, ir a mis pruebas">
    <Marca tamano={34} animada />
  </a>
  <nav aria-label="Secciones">
    <a href={RUTAS_ALUMNO.pruebas} aria-current={seccion === 'pruebas' ? 'page' : undefined}>
      Mis pruebas
    </a>
    <a
      href={RUTAS_ALUMNO.resultados}
      aria-current={seccion === 'resultados' ? 'page' : undefined}
    >
      Mis notas
    </a>
  </nav>
  <div class="persona">
    <span class="nombre">{nombre}</span>
    <Boton variante="texto" ocupado={saliendo} onclick={salir}>Cerrar sesión</Boton>
  </div>
</header>

<style>
  .encabezado {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 1rem 2rem;
    padding: 1rem 2rem;
    border-bottom: 1px solid var(--linea);
    background: var(--superficie);
  }

  .inicio {
    display: inline-flex;
    text-decoration: none;
  }

  .inicio :global(.nombre) {
    font-size: 1.625rem;
  }

  nav {
    display: flex;
    gap: 0.25rem;
  }

  nav a {
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 999px;
    color: var(--tinta);
    text-decoration: none;
  }

  nav a:hover {
    background: var(--senal-suave);
  }

  nav a[aria-current='page'] {
    background: var(--tinta);
    color: var(--papel);
  }

  .persona {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin-left: auto;
  }

  .nombre {
    font-weight: 700;
  }

  @media (max-width: 40rem) {
    .encabezado {
      padding: 0.75rem 1rem;
    }

    .persona {
      margin-left: 0;
    }
  }
</style>
