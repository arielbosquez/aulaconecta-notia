import { describe, expect, it } from 'vitest';

import { anuncioAlCruzar, esUrgente, fraccionRestante, RelojLocal } from './reloj';

/** Un reloj que avanza solo cuando la prueba lo pide. */
function relojFalso() {
  let ahora = 1_000;
  return {
    ahora: () => ahora,
    avanzar: (milisegundos: number) => {
      ahora += milisegundos;
    },
  };
}

describe('RelojLocal', () => {
  it('cuenta hacia atrás desde lo que dijo el servidor', () => {
    const falso = relojFalso();
    const reloj = new RelojLocal(falso.ahora);
    reloj.sincronizar(41_200);
    expect(reloj.restante()).toBe(41_200);
    falso.avanzar(1_200);
    expect(reloj.restante()).toBe(40_000);
  });

  it('nunca baja de cero y entonces está agotado', () => {
    const falso = relojFalso();
    const reloj = new RelojLocal(falso.ahora);
    reloj.sincronizar(500);
    expect(reloj.agotado()).toBe(false);
    falso.avanzar(2_000);
    expect(reloj.restante()).toBe(0);
    expect(reloj.agotado()).toBe(true);
  });

  it('al sincronizar manda el servidor, aunque la cuenta local diga otra cosa', () => {
    const falso = relojFalso();
    const reloj = new RelojLocal(falso.ahora);
    reloj.sincronizar(60_000);
    falso.avanzar(5_000);
    // El servidor dice que queda menos (por ejemplo, la pestaña estuvo dormida).
    reloj.sincronizar(30_000);
    expect(reloj.restante()).toBe(30_000);
    // Y también si dice que queda más: la cuenta local nunca decide.
    reloj.sincronizar(45_000);
    expect(reloj.restante()).toBe(45_000);
  });

  it('un restante negativo del servidor cuenta como agotado', () => {
    const reloj = new RelojLocal(relojFalso().ahora);
    reloj.sincronizar(-300);
    expect(reloj.restante()).toBe(0);
    expect(reloj.agotado()).toBe(true);
  });
});

describe('fraccionRestante', () => {
  it('queda entre 0 y 1', () => {
    expect(fraccionRestante(30_000, 60_000)).toBe(0.5);
    expect(fraccionRestante(90_000, 60_000)).toBe(1);
    expect(fraccionRestante(-1, 60_000)).toBe(0);
    expect(fraccionRestante(10, 0)).toBe(0);
  });
});

describe('anuncioAlCruzar', () => {
  it('anuncia solo al cruzar cada umbral', () => {
    expect(anuncioAlCruzar(61_000, 60_000)).toBe('Queda 1 minuto.');
    expect(anuncioAlCruzar(31_000, 29_500)).toBe('Quedan 30 segundos.');
    expect(anuncioAlCruzar(10_200, 9_900)).toBe('Quedan 10 segundos.');
  });

  it('no repite el anuncio cada segundo', () => {
    expect(anuncioAlCruzar(29_000, 28_000)).toBeNull();
    expect(anuncioAlCruzar(45_000, 44_000)).toBeNull();
  });

  it('no anuncia cuando el tiempo ya se acabó', () => {
    expect(anuncioAlCruzar(11_000, 0)).toBeNull();
  });
});

describe('esUrgente', () => {
  it('marca los últimos 10 segundos de una pregunta normal', () => {
    expect(esUrgente(10_000, 60_000)).toBe(true);
    expect(esUrgente(10_001, 60_000)).toBe(false);
  });

  it('en una pregunta corta, solo el último tercio', () => {
    expect(esUrgente(9_000, 10_000)).toBe(false);
    expect(esUrgente(3_000, 10_000)).toBe(true);
  });

  it('con el tiempo agotado ya no es urgente', () => {
    expect(esUrgente(0, 60_000)).toBe(false);
  });
});
