# NotIA · Evaluación con OWASP MASVS del cliente móvil

NotIA no tiene una aplicación móvil nativa. Un alumno que rinde desde su celular usa el **cliente web** (Astro estático con islas Svelte) en el navegador del teléfono: Chrome en Android o Safari en iOS. Este documento evalúa ese cliente con el estándar de OWASP para aplicaciones móviles.

- **Estándar:** OWASP MASVS **v2.1.0**, la versión vigente al 09-12-2026 (la última publicada en [github.com/OWASP/masvs/releases](https://github.com/OWASP/masvs/releases); agrega la categoría MASVS-PRIVACY). Los enunciados de los controles se copiaron de `controls/MASVS-*.md` de ese repositorio.
- **Alcance:** lo que corre en el teléfono (HTML, JavaScript, cookies, almacenamiento del navegador) y su comunicación con la API en `https://app-notia-515e00.azurewebsites.net`. El backend se evalúa con ASVS en `docs/ARQUITECTURA.md` (sección 15.1) y `docs/TRAZABILIDAD.md`.
- **Cómo leer el estado:** *Cumple* (implementado y con evidencia), *Parcial* (una parte cumple; la fila dice qué falta), *No aplica* (el control supone una app nativa o un mecanismo que un sitio web no tiene; la fila dice qué lo reemplaza).

## Diferencia de fondo: app nativa contra web

Varios controles de MASVS suponen que la app vive instalada en el teléfono: guarda archivos propios, trae su propio código, decide qué certificados acepta y puede revisar si el dispositivo tiene root. En la web, el navegador hace de sistema operativo: aísla cada origen, administra el almacén de certificados y se actualiza solo. Por eso NotIA aplica el principio contrario al de una app nativa: **el teléfono no guarda ni decide nada sensible**. El texto de la pregunta (en modalidad NotIA), la respuesta correcta, los puntajes, las notas y el tiempo restante oficial se deciden en el servidor (regla 9 de `CLAUDE.md`, RS-08 y RS-09). Así, un teléfono comprometido no puede cambiar el resultado de una prueba.

## Resumen

| Grupo | Cumple | Parcial | No aplica |
| --- | --- | --- | --- |
| MASVS-STORAGE | 2 | 0 | 0 |
| MASVS-CRYPTO | 2 | 0 | 0 |
| MASVS-AUTH | 2 | 0 | 1 |
| MASVS-NETWORK | 1 | 0 | 1 |
| MASVS-PLATFORM | 2 | 1 | 0 |
| MASVS-CODE | 3 | 1 | 0 |
| MASVS-RESILIENCE | 0 | 2 | 2 |
| MASVS-PRIVACY | 2 | 2 | 0 |
| **Total (24 controles)** | **14** | **6** | **4** |

## MASVS-STORAGE · Almacenamiento

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **STORAGE-1** · La app guarda de forma segura los datos sensibles. | Cumple | El cliente no guarda datos sensibles en el teléfono: no usa `localStorage`, `sessionStorage`, IndexedDB, Cache Storage ni service workers (`grep` en `frontend/src`: la única mención es el comentario de `frontend/src/lib/api.ts:13`, "Nada se guarda en localStorage ni sessionStorage"). Los tokens viven en cookies `HttpOnly`, `Secure`, `SameSite=Strict` con prefijo `__Host-` y `__Secure-` (`backend/apps/cuentas/cookies.py`, `config/sesion.py`; pruebas `test_las_cookies_de_sesion_son_httponly_secure_y_samesite_strict` y `test_los_nombres_de_las_cookies_llevan_prefijo_solo_en_produccion`). El JavaScript solo lee la cookie `csrftoken` (`api.ts:70`), que no da acceso por sí sola. | Agregar una prueba de Playwright que, al terminar el recorrido del alumno, revise que `localStorage`, `sessionStorage` e IndexedDB estén vacíos, para que un cambio futuro no lo rompa sin aviso. |
| **STORAGE-2** · La app evita la filtración de datos sensibles. | Cumple | La API responde con `Cache-Control: no-store` (`apps/core/middleware.py:124`, `test_la_api_no_se_guarda_en_cache`), así que ni el navegador ni un proxy guardan respuestas con datos del alumno; los audios e imágenes también (`test_el_audio_de_una_pregunta_que_no_esta_en_curso_no_se_entrega`). El audio se reproduce como Blob con un objectURL que se revoca al cambiar de pregunta (sección 14.5). Los formularios con credenciales usan `method="post"`, de modo que la contraseña nunca queda en la URL ni en el historial aunque el JavaScript no cargue (H-02, `test_sin_javascript_el_ingreso_no_envia_la_clave_por_get`). `Referrer-Policy: same-origin`. En NotIA, el texto de la pregunta nunca llega al teléfono (RS-08). | En el campo de contraseña, declarar `autocomplete="current-password"` / `"new-password"` en todos los formularios (hoy depende de lo que pase cada pantalla a `Campo.svelte`), para que el gestor del teléfono no la guarde en un campo equivocado. |

## MASVS-CRYPTO · Criptografía

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **CRYPTO-1** · La app usa criptografía actual y robusta según las buenas prácticas. | Cumple | El cliente no implementa criptografía propia: delega en TLS 1.2/1.3 del navegador (App Service con TLS 1.2 mínimo, sección 18.1). En el servidor: Argon2id para contraseñas (RS-01), JWT HS256 con una llave distinta de `SECRET_KEY` (RS-04), Fernet (AES-128-CBC + HMAC-SHA256) para el secreto TOTP (RS-06) y `secrets` para tokens y contraseñas temporales. | Ninguna urgente. Si se agregara cifrado en el navegador, usar solo Web Crypto API, nunca una librería copiada. |
| **CRYPTO-2** · La app administra las llaves según las buenas prácticas. | Cumple | Ninguna llave llega al teléfono. Las llaves del servidor (`DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`, `MFA_ENCRYPTION_KEY`) viven en Key Vault con RBAC, soft delete y purge protection, y App Service las lee con su identidad administrada (RS-14); `validar_llaves` rechaza llaves débiles o repetidas (`apps/core/llaves.py`). | Documentar un procedimiento de rotación de `JWT_SIGNING_KEY` (cierra todas las sesiones) y de `MFA_ENCRYPTION_KEY` (exige volver a cifrar los secretos TOTP). |

## MASVS-AUTH · Autenticación y autorización

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **AUTH-1** · La app usa protocolos seguros de autenticación y autorización. | Cumple | La autenticación y la autorización ocurren en el servidor: Argon2id, bloqueo tras 5 fallos, límite por IP, mensajes sin enumeración, JWT de 5 minutos y refresco de 8 horas con rotación y lista negra, CSRF exigido, autorización por rol y por objeto en cada endpoint (RS-01 a RS-07). El cliente nunca decide permisos: si una pantalla protegida recibe 401 o 403, vuelve a `/ingresar/`. | Ver RA-03 y `docs/PRUEBA_DE_CARGA.md`: con 400 alumnos detrás de la misma IP del colegio, el límite de 10 logins por minuto por IP bloquearía el ingreso. Hay que ajustarlo antes de una prueba real (por ejemplo, por cuenta + IP). |
| **AUTH-2** · La app hace la autenticación local de forma segura según la plataforma. | No aplica | NotIA no tiene autenticación local (huella, rostro o PIN del teléfono): cada sesión se valida en el servidor. | Si en el futuro se usaran passkeys (WebAuthn) para el personal, deben verificarse en el servidor, no solo en el teléfono. |
| **AUTH-3** · La app protege las operaciones sensibles con autenticación adicional. | Cumple | Docentes y administradores tienen 2FA TOTP obligatorio, con códigos de recuperación de un solo uso (RS-06); cambiar la contraseña exige la actual (`test_cambiar_la_contrasena_exige_la_actual`). El alumno no tiene operaciones de ese nivel. | Pedir de nuevo el código TOTP antes de publicar notas o exportar el CSV (reautenticación por operación). |

## MASVS-NETWORK · Comunicación por red

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **NETWORK-1** · La app protege todo el tráfico de red según las buenas prácticas. | Cumple | Solo HTTPS (`SECURE_SSL_REDIRECT`, App Service `https-only`), TLS 1.2 mínimo (TLS 1.3 negociado por los navegadores actuales), HSTS de un año con `includeSubDomains` y `preload` (`config/settings/prod.py`, `test_hsts_solo_con_https_y_configurado`). Las cookies son `Secure`. La CSP limita `connect-src` a `'self'`: el JavaScript no puede enviar datos a otro dominio. Comprobado sobre la URL pública con `curl -I` y ZAP (`docs/reportes/zap-azure.*`). Detrás, PostgreSQL y Storage también exigen TLS (sección 18.5). | Inscribir el dominio propio (cuando exista) en la lista de *HSTS preload* de los navegadores; `azurewebsites.net` no lo permite. |
| **NETWORK-2** · La app fija la identidad de los servidores que controla el desarrollador (pinning). | No aplica | Un sitio web no puede fijar certificados: el navegador decide con su almacén de certificados (la cabecera HPKP fue retirada de los navegadores por riesgosa). El certificado de `*.azurewebsites.net` lo administra Microsoft. | Lo más cercano en la web: con dominio propio, publicar registros CAA en el DNS que limiten qué autoridades pueden emitir su certificado, y vigilar la transparencia de certificados (CT). |

## MASVS-PLATFORM · Interacción con la plataforma

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **PLATFORM-1** · La app usa los mecanismos de comunicación entre procesos (IPC) de forma segura. | Cumple | El equivalente web es la comunicación entre ventanas y orígenes. NotIA no usa `postMessage`, `window.open`, iframes ni service workers (`grep` en `frontend/src`). `Cross-Origin-Opener-Policy: same-origin` aísla la ventana de las que abra otro sitio, `Cross-Origin-Resource-Policy: same-origin` impide que otros sitios carguen sus recursos, y WhiteNoise no envía `Access-Control-Allow-Origin` (H-03). | Agregar `Cross-Origin-Embedder-Policy: require-corp` si en el futuro se necesitara aislamiento entre orígenes completo. |
| **PLATFORM-2** · La app usa los WebViews de forma segura. | Cumple | En la web, el control equivale a cómo la página se deja incrustar y qué código ejecuta. `frame-ancestors 'none'`: ninguna app ni sitio puede mostrar NotIA dentro de un WebView o iframe ajeno (evita *clickjacking*). La CSP no permite `unsafe-inline` ni `unsafe-eval` (los scripts van con hash), `object-src 'none'`, `base-uri 'none'` y `form-action 'self'` (RS-13, `test_la_csp_es_la_de_la_arquitectura_y_sin_unsafe`). En Svelte está prohibido `{@html}`. | Agregar `require-trusted-types-for 'script'` a la CSP cuando las islas lo soporten, para cerrar del todo la inyección en el DOM. |
| **PLATFORM-3** · La app usa la interfaz de usuario de forma segura. | Parcial | `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()` (`apps/core/middleware.py:24`): la página no puede pedir esos permisos del teléfono. La pantalla completa se pide solo con un clic del alumno (`Prueba.svelte:110` y `:133`) y, si sale, queda registrado y aparece un botón para volver. La interfaz no muestra datos que no correspondan (en NotIA, nunca el texto de la pregunta). **Falta:** el navegador del teléfono puede sacar capturas de pantalla o grabar; una web no puede impedirlo (en Android nativo existe `FLAG_SECURE`). | Agregar a `Permissions-Policy` `display-capture=()`, `usb=()`, `bluetooth=()`, `serial=()` y `clipboard-read=()`. Que el docente conozca esta limitación; la marca de agua con el nombre del alumno ayuda a disuadir. |

## MASVS-CODE · Calidad del código

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **CODE-1** · La app exige una versión actualizada de la plataforma. | Parcial | Los navegadores de Android e iOS se actualizan solos. El build de Astro apunta a navegadores actuales y la CSP con hashes exige soporte de CSP nivel 2. **Falta:** no se detecta ni se rechaza un navegador viejo. | Mostrar un aviso en `/ingresar/` si faltan funciones necesarias (por ejemplo, `fetch` con `keepalive`), en vez de fallar a mitad de la prueba. |
| **CODE-2** · La app tiene un mecanismo para obligar las actualizaciones. | Cumple | Cada visita descarga la versión vigente: el HTML va con `Cache-Control: no-cache` y los archivos con hash, como inmutables (F-16, `test_las_pantallas_siempre_se_revalidan_y_los_archivos_con_hash_son_inmutables`). Tras un despliegue, nadie queda con una versión vieja. | Ninguna necesaria. |
| **CODE-3** · La app usa solo componentes sin vulnerabilidades conocidas. | Cumple | `package-lock.json` fijado, `npm ci`, `audit-ci` en el CI, Dependabot semanal con `cooldown` (H-01), Semgrep con `p/javascript` y `p/typescript`; en el backend, `pip-audit` con dependencias fijadas por hash (RS-15). Plazos de corrección en `docs/NIVEL_DE_SERVICIO.md`. | Generar un SBOM (CycloneDX) del frontend en cada versión. |
| **CODE-4** · La app valida y sanea todas las entradas no confiables. | Cumple | Toda entrada se valida en el servidor con `SerializadorEstricto` (rechaza campos desconocidos) y listas cerradas (RS-10). En el cliente, Svelte escapa todo lo que muestra y `{@html}` está prohibido; la CSP sin `unsafe-inline` corta un XSS aunque algo se escapara. | Agregar `eslint-plugin-svelte` con la regla `svelte/no-at-html-tags` como error en el CI, para que la prohibición la vigile una herramienta. |

## MASVS-RESILIENCE · Resistencia a la ingeniería inversa y la manipulación

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **RESILIENCE-1** · La app valida la integridad de la plataforma. | No aplica | Una página web no puede saber si el teléfono tiene root o jailbreak. NotIA lo compensa con el diseño: nada de lo que el teléfono haga cambia el tiempo, la corrección ni la nota (RS-08, RS-09). | Ninguna en la web. Si algún día hubiera app nativa, usar Play Integrity / App Attest. |
| **RESILIENCE-2** · La app implementa mecanismos contra la manipulación. | Parcial | Manipular el JavaScript no sirve: el servidor decide el tiempo (`test_responder_valida_los_datos` rechaza un `restante_ms` enviado por el navegador), valida cada respuesta y no entrega la correcta. Los scripts van con hash en la CSP: un script inyectado o alterado en tránsito no se ejecuta. **Falta:** el alumno puede usar las herramientas del navegador sobre su propia página (por ejemplo, para quitar la marca de agua). | Registrar como evento de integridad cuando el servidor rechaza una petición mal formada del alumno (señal de manipulación), para que el docente la vea junto a los demás eventos. |
| **RESILIENCE-3** · La app implementa mecanismos contra el análisis estático. | No aplica | El código del cliente se puede leer siempre (así funciona la web) y no contiene nada que proteger: ni preguntas, ni respuestas, ni llaves. Ofuscarlo no agregaría seguridad. | Ninguna. |
| **RESILIENCE-4** · La app implementa técnicas contra el análisis dinámico. | Parcial | Los eventos de integridad registran salidas de la pestaña, pérdida de foco, salida de pantalla completa, intentos de copiar, cortar, pegar, clic derecho e Imprimir Pantalla (`frontend/src/lib/integridad.ts`, sección 7.5), con un límite de 60 por minuto en el servidor. Son señales para el docente, no un bloqueo. | Registrar también el cambio de tamaño de la ventana (pantalla dividida en el teléfono), que hoy no se detecta. |

## MASVS-PRIVACY · Privacidad

| Control | Estado | Evidencia en el código | Mejora |
| --- | --- | --- | --- |
| **PRIVACY-1** · La app minimiza el acceso a datos y recursos sensibles. | Cumple | No pide cámara, micrófono, ubicación ni pagos (`Permissions-Policy`); el modelo de usuario no guarda RUT, fecha de nacimiento, dirección, teléfono ni salud (`test_no_guarda_datos_personales_innecesarios`, RS-17); los avisos al docente y la asignación de modalidad no tienen campo de texto libre ni motivo. | Ver PLATFORM-3. |
| **PRIVACY-2** · La app evita que se identifique al usuario. | Cumple | Sin analítica, sin rastreadores y sin recursos de terceros: la CSP solo permite `'self'` y las fuentes están autoalojadas con `@fontsource`. Ningún tercero ve qué alumno entra ni cuándo. Los registros enmascaran contraseñas, tokens y cookies (sección 12.8). | Recortar en Log Analytics la IP del cliente a /24 cuando no se esté investigando un incidente. |
| **PRIVACY-3** · La app es transparente sobre la recogida y el uso de datos. | Parcial | El consentimiento del apoderado es requisito para ingresar (RS-17) y la marca de agua muestra al alumno que la sesión está identificada. **Falta:** `docs/PRIVACIDAD.md` y un aviso en `/ingresar/` que diga qué eventos se registran durante la prueba. | Mostrar en `/alumno/preparar` la lista de eventos de integridad que se registran, antes de empezar. |
| **PRIVACY-4** · La app ofrece al usuario control sobre sus datos. | Parcial | Las solicitudes de acceso y rectificación se atienden por el colegio (Ley 21.719). **Falta:** una forma, dentro de NotIA, de que el alumno o su apoderado vea qué datos hay de él. | Agregar a `/alumno/` una vista "Mis datos" con su cuenta, sus intentos y sus eventos de integridad, solo de lectura. |

## Mejoras priorizadas

1. **Límite de login por IP con 400 alumnos en un mismo colegio** (AUTH-1): es la que más afecta a una prueba real. Ver `docs/PRUEBA_DE_CARGA.md`.
2. **Permissions-Policy más amplia** (PLATFORM-3) y regla de ESLint contra `{@html}` (CODE-4): cambios pequeños que dejan vigilados controles que hoy dependen de la disciplina del equipo.
3. **Transparencia y control de datos** (PRIVACY-3 y PRIVACY-4): aviso de eventos y vista "Mis datos", junto con `docs/PRIVACIDAD.md`.
4. **Prueba automática de almacenamiento vacío** (STORAGE-1).
