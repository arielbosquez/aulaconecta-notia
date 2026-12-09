import { describe, expect, it } from 'vitest';

import { contar, nombreCompleto, resumenDeTipos, RUTAS_DOCENTE } from './docente';

describe('textos del panel docente', () => {
  it('escribe el nombre como en el libro de clases', () => {
    expect(nombreCompleto({ nombres: 'Ana María', apellidos: 'Pérez Soto' })).toBe(
      'Pérez Soto, Ana María',
    );
  });

  it('usa singular o plural según la cantidad', () => {
    expect(contar(1, 'alerta', 'alertas')).toBe('1 alerta');
    expect(contar(0, 'alerta', 'alertas')).toBe('0 alertas');
    expect(contar(3, 'alerta', 'alertas')).toBe('3 alertas');
  });

  it('resume las alertas de más a menos frecuente, con su nombre en español', () => {
    expect(resumenDeTipos({ SALIO_DE_PESTANA: 1, INTENTO_COPIAR: 3 })).toBe(
      'Intentó copiar (3), Salió de la pestaña (1)',
    );
    expect(resumenDeTipos({})).toBe('');
  });

  it('muestra tal cual un tipo que no conoce, como texto', () => {
    expect(resumenDeTipos({ OTRO_TIPO: 2 })).toBe('OTRO_TIPO (2)');
  });

  it('codifica los identificadores en los enlaces', () => {
    expect(RUTAS_DOCENTE.intento('a/b?c')).toBe('/docente/intento/?i=a%2Fb%3Fc');
    expect(RUTAS_DOCENTE.resultados('x')).toBe('/docente/resultados/?e=x');
  });
});
