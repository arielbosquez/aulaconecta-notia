// Pruebas de la lógica de src/lib con Vitest (sección 15). Los componentes y
// el flujo completo se prueban en un navegador real con Playwright (backend/
// tests/e2e); las pruebas de los scripts de build usan node --test.
import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    include: ['src/**/*.test.ts'],
    environment: 'node',
  },
});
