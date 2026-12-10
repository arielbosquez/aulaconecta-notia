<script lang="ts">
  // Barra superior del panel docente: la marca, el regreso a los cursos y el
  // cierre de sesión.
  import { RUTAS_DOCENTE } from '../../lib/docente';
  import { cerrarSesion } from '../../lib/sesion';
  import Boton from '../base/Boton.svelte';
  import Marca from '../base/Marca.svelte';

  interface Props {
    nombre: string;
    enCursos?: boolean;
  }

  let { nombre, enCursos = false }: Props = $props();
  let saliendo = $state(false);

  async function salir(): Promise<void> {
    saliendo = true;
    await cerrarSesion();
  }
</script>

<header class="encabezado">
  <a class="inicio" href={RUTAS_DOCENTE.cursos} aria-label="NotIA, ir a mis cursos">
    <Marca tamano={34} animada />
  </a>
  <nav aria-label="Secciones">
    <a href={RUTAS_DOCENTE.cursos} aria-current={enCursos ? 'page' : undefined}>Mis cursos</a>
  </nav>
  <div class="persona">
    <span class="rol">Docente</span>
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

  .rol {
    padding: 0.125rem 0.625rem;
    border-radius: 999px;
    background: var(--senal-suave);
    font-size: 0.8125rem;
    font-weight: 700;
    color: var(--senal-oscura);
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
