import { describe, expect, it } from 'vitest';

import { duracionEnPalabras, fechaYHora, minutosYSegundos } from './formato';

describe('minutosYSegundos', () => {
  it('muestra minutos y segundos con dos cifras', () => {
    expect(minutosYSegundos(61_000)).toBe('1:01');
    expect(minutosYSegundos(300_000)).toBe('5:00');
  });

  it('redondea hacia arriba y nunca muestra menos de cero', () => {
    expect(minutosYSegundos(400)).toBe('0:01');
    expect(minutosYSegundos(0)).toBe('0:00');
    expect(minutosYSegundos(-5_000)).toBe('0:00');
  });
});

describe('duracionEnPalabras', () => {
  it('nombra minutos y segundos en singular o plural', () => {
    expect(duracionEnPalabras(65_000)).toBe('1 minuto y 5 segundos');
    expect(duracionEnPalabras(120_000)).toBe('2 minutos');
    expect(duracionEnPalabras(1_000)).toBe('1 segundo');
    expect(duracionEnPalabras(0)).toBe('0 segundos');
  });
});

describe('fechaYHora', () => {
  it('usa la hora de Chile y el reloj de 24 horas', () => {
    expect(fechaYHora('2026-11-30T21:00:00Z')).toBe('lunes, 30 de noviembre, 18:00');
  });

  it('devuelve un texto vacío con una fecha inválida', () => {
    expect(fechaYHora('no-es-fecha')).toBe('');
  });
});
