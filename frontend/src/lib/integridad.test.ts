import { describe, expect, it } from 'vitest';

import {
  Ausencia,
  ColaDeEventos,
  EVENTOS_POR_ENVIO,
  EVENTOS_POR_MINUTO,
  RegistroIntegridad,
  type Entorno,
  type Evento,
  type ResultadoEnvio,
} from './integridad';

function relojFalso() {
  let ahora = 10_000;
  return {
    ahora: () => ahora,
    avanzar: (milisegundos: number) => {
      ahora += milisegundos;
    },
  };
}

/** Un navegador de mentira: documento y ventana que reciben eventos, sin DOM. */
function entornoFalso() {
  const reloj = relojFalso();
  const documento = Object.assign(new EventTarget(), {
    visibilityState: 'visible' as DocumentVisibilityState,
    fullscreenElement: null as Element | null,
  });
  const ventana = new EventTarget();
  let tic: (() => void) | null = null;
  const entorno: Entorno = {
    documento,
    ventana,
    ahora: reloj.ahora,
    programar: (accion) => {
      tic = accion;
      return () => {
        tic = null;
      };
    },
  };
  return { entorno, documento, ventana, reloj, tic: () => tic?.() };
}

/** Un envío que guarda cada lote y responde lo que se le indique. */
function envioFalso(respuesta: ResultadoEnvio = 'registrado') {
  const lotes: { lote: Evento[]; alOcultarse: boolean }[] = [];
  let siguiente = respuesta;
  const enviar = async (lote: Evento[], alOcultarse: boolean) => {
    lotes.push({ lote, alOcultarse });
    return siguiente;
  };
  return {
    enviar,
    lotes,
    responder: (otra: ResultadoEnvio) => {
      siguiente = otra;
    },
  };
}

function tecla(tipo: string, key: string): Event {
  return Object.assign(new Event(tipo), { key });
}

describe('ColaDeEventos', () => {
  it('entrega lotes de a lo más 20, en orden', () => {
    const cola = new ColaDeEventos(relojFalso().ahora);
    for (let i = 0; i < 25; i += 1) cola.agregar({ tipo: 'CLIC_DERECHO', duracion_ms: i });
    const primero = cola.tomarLote();
    expect(primero).toHaveLength(EVENTOS_POR_ENVIO);
    expect(primero[0]?.duracion_ms).toBe(0);
    expect(cola.tomarLote()).toHaveLength(5);
    expect(cola.cantidad).toBe(0);
  });

  it('descarta lo que pase del límite por minuto y vuelve a aceptar al minuto siguiente', () => {
    const reloj = relojFalso();
    const cola = new ColaDeEventos(reloj.ahora);
    for (let i = 0; i < EVENTOS_POR_MINUTO; i += 1) {
      expect(cola.agregar({ tipo: 'INTENTO_COPIAR' })).toBe(true);
    }
    expect(cola.agregar({ tipo: 'INTENTO_COPIAR' })).toBe(false);
    expect(cola.descartados).toBe(1);
    reloj.avanzar(60_000);
    expect(cola.agregar({ tipo: 'INTENTO_COPIAR' })).toBe(true);
  });

  it('un lote devuelto queda primero', () => {
    const cola = new ColaDeEventos(relojFalso().ahora);
    cola.agregar({ tipo: 'PERDIO_FOCO' });
    const lote = cola.tomarLote();
    cola.agregar({ tipo: 'RECUPERO_FOCO' });
    cola.devolver(lote);
    expect(cola.tomarLote().map((evento) => evento.tipo)).toEqual(['PERDIO_FOCO', 'RECUPERO_FOCO']);
  });
});

describe('Ausencia', () => {
  it('mide cuánto duró y solo la primera vez que empieza', () => {
    const reloj = relojFalso();
    const ausencia = new Ausencia(reloj.ahora);
    expect(ausencia.terminar()).toBeUndefined();
    ausencia.empezar();
    reloj.avanzar(1_000);
    ausencia.empezar();
    reloj.avanzar(2_500);
    expect(ausencia.terminar()).toBe(3_500);
    expect(ausencia.abierta).toBe(false);
  });
});

describe('RegistroIntegridad', () => {
  it('registra salir y volver a la pestaña con la duración, y envía al ocultarse con keepalive', async () => {
    const falso = entornoFalso();
    const envio = envioFalso();
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();

    falso.documento.visibilityState = 'hidden';
    falso.documento.dispatchEvent(new Event('visibilitychange'));
    await Promise.resolve();
    expect(envio.lotes[0]).toEqual({ lote: [{ tipo: 'SALIO_DE_PESTANA' }], alOcultarse: true });

    falso.reloj.avanzar(4_000);
    falso.documento.visibilityState = 'visible';
    falso.documento.dispatchEvent(new Event('visibilitychange'));
    await registro.enviarPendientes(false);
    expect(envio.lotes[1]?.lote).toEqual([{ tipo: 'VOLVIO_A_PESTANA', duracion_ms: 4_000 }]);
    expect(envio.lotes[1]?.alOcultarse).toBe(false);
  });

  it('registra perder y recuperar el foco', async () => {
    const falso = entornoFalso();
    const envio = envioFalso();
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    falso.ventana.dispatchEvent(new Event('blur'));
    falso.reloj.avanzar(1_500);
    falso.ventana.dispatchEvent(new Event('focus'));
    // Un focus sin blur previo (por ejemplo, al cargar) no cuenta.
    falso.ventana.dispatchEvent(new Event('focus'));
    await registro.enviarPendientes(false);
    expect(envio.lotes[0]?.lote).toEqual([
      { tipo: 'PERDIO_FOCO' },
      { tipo: 'RECUPERO_FOCO', duracion_ms: 1_500 },
    ]);
  });

  it('bloquea copiar, cortar, pegar y el menú contextual, y los registra', async () => {
    const falso = entornoFalso();
    const envio = envioFalso();
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    const eventos = ['copy', 'cut', 'paste', 'contextmenu'].map(
      (tipo) => new Event(tipo, { cancelable: true }),
    );
    for (const evento of eventos) falso.documento.dispatchEvent(evento);
    expect(eventos.every((evento) => evento.defaultPrevented)).toBe(true);
    await registro.enviarPendientes(false);
    expect(envio.lotes[0]?.lote.map((evento) => evento.tipo)).toEqual([
      'INTENTO_COPIAR',
      'INTENTO_CORTAR',
      'INTENTO_PEGAR',
      'CLIC_DERECHO',
    ]);
  });

  it('cuenta una sola vez la tecla Imprimir Pantalla aunque lleguen keydown y keyup', async () => {
    const falso = entornoFalso();
    const envio = envioFalso();
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    falso.ventana.dispatchEvent(tecla('keydown', 'PrintScreen'));
    falso.ventana.dispatchEvent(tecla('keyup', 'PrintScreen'));
    falso.ventana.dispatchEvent(tecla('keyup', 'a'));
    await registro.enviarPendientes(false);
    expect(envio.lotes[0]?.lote).toEqual([{ tipo: 'TECLA_IMPRIMIR_PANTALLA' }]);
  });

  it('registra la salida de pantalla completa solo si estaba en ella', async () => {
    const falso = entornoFalso();
    const envio = envioFalso();
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    falso.documento.dispatchEvent(new Event('fullscreenchange'));
    expect(registro.pendientes).toBe(0);
    falso.documento.fullscreenElement = {} as Element;
    falso.documento.dispatchEvent(new Event('fullscreenchange'));
    falso.documento.fullscreenElement = null;
    falso.documento.dispatchEvent(new Event('fullscreenchange'));
    await registro.enviarPendientes(false);
    expect(envio.lotes[0]?.lote).toEqual([{ tipo: 'SALIO_DE_PANTALLA_COMPLETA' }]);
  });

  it('envía cada cierto tiempo y reintenta un lote si no hubo conexión', async () => {
    const falso = entornoFalso();
    const envio = envioFalso('reintentar');
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    registro.registrar({ tipo: 'RECONEXION' });
    falso.tic();
    await Promise.resolve();
    expect(envio.lotes).toHaveLength(1);
    expect(registro.pendientes).toBe(1);

    envio.responder('registrado');
    await registro.enviarPendientes(false);
    expect(envio.lotes).toHaveLength(2);
    expect(registro.pendientes).toBe(0);
  });

  it('con la prueba terminada deja de escuchar y de enviar', async () => {
    const falso = entornoFalso();
    const envio = envioFalso('terminado');
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    falso.documento.dispatchEvent(new Event('copy', { cancelable: true }));
    await registro.enviarPendientes(false);
    const copiar = new Event('copy', { cancelable: true });
    falso.documento.dispatchEvent(copiar);
    expect(copiar.defaultPrevented).toBe(false);
    registro.registrar({ tipo: 'RECONEXION' });
    expect(registro.pendientes).toBe(0);
  });

  it('un lote rechazado (por ejemplo, 429) no se reintenta', async () => {
    const falso = entornoFalso();
    const envio = envioFalso('descartar');
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    registro.registrar({ tipo: 'CLIC_DERECHO' });
    await registro.enviarPendientes(false);
    expect(registro.pendientes).toBe(0);
  });

  it('al detenerse envía lo pendiente y quita los escuchadores', async () => {
    const falso = entornoFalso();
    const envio = envioFalso();
    const registro = new RegistroIntegridad(envio.enviar, falso.entorno);
    registro.iniciar();
    registro.registrar({ tipo: 'PERDIO_FOCO' });
    await registro.detener();
    expect(envio.lotes).toHaveLength(1);
    const copiar = new Event('copy', { cancelable: true });
    falso.documento.dispatchEvent(copiar);
    expect(copiar.defaultPrevented).toBe(false);
  });
});
