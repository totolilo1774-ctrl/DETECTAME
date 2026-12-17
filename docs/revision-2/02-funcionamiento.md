# Revisión 2 · 02 — Prueba funcional (QA exploratoria)

Rama `construccion`, HEAD `a8c266b` (Detectame 2.1.0). Fecha: 1 y 2 de diciembre de 2026.

## Cómo se ha probado

- **Aislamiento.** Cada servidor arrancó con una carpeta temporal nueva (`%TEMP%\dtqa_*`) en `DETECTAME_DATOS`, puerto 8786, `DETECTAME_SIN_NAVEGADOR=1` y sin `ANTHROPIC_BASE_URL` en el entorno del proceso. Antes de cada tanda se comprobó con `GET /api/libros` que la base solo tenía libros añadidos por la prueba (0 al empezar). No se ha tocado `%APPDATA%\Detectame` ni el puerto 8765. Los servidores se pararon con `POST /api/salir` y las carpetas temporales se borraron (no queda ningún `dtqa_*`).
- **Cuatro arranques:** (1) desarrollo con `DETECTAME_FALSO=1`; (2) reinicio sobre la misma carpeta, para probar que los datos persisten; (3) desarrollo sin claves y después con claves falsas (las llamadas reales a Anthropic y Pangram devolvieron 401); (4) el ejecutable `dist\Detectame\Detectame.exe` en modo demo.
- **Datos sintéticos generados para la prueba:** novela de 90 000 palabras (unos 25–38 capítulos «Capítulo N», diálogo con rayas, emojis), cuatro libros humanos de 50–60 000 palabras (txt, docx, epub y uno sin metadatos), un PDF pequeño hecho con fpdf, seis textos «de IA» de 6 000 palabras (ChatGPT, Gemini y Mistral), un txt vacío, uno de 1 palabra, uno en CP1252, uno de 5,2 MB, un .docx renombrado a .epub y archivos rotos.
- **Herramientas:** API por HTTP (httpx), el navegador integrado para la interfaz y pypdf para leer los PDF exportados.

## Tiempos medidos (portátil del autor, servidor de desarrollo salvo que se diga otra cosa)

| Operación | Tiempo |
|---|---|
| Arranque hasta `sesion.json` (dev / exe) | 5,7–10 s / 10,5 s |
| Presupuesto de 90 000 palabras | 0,2–0,3 s |
| Análisis rápido de 90 000 palabras (corrector / juez) | 3,9 s / 4,1 s |
| Análisis completo demo de 90 000 palabras (31 bloques) | 6,6–13,8 s |
| Análisis rápido de 4 999 999 caracteres | 46,8 s |
| Tres análisis a la vez y «Recalcular todo» a la vez | 24,7 s en total, todos bien |
| `/api/humanizar` (demo) | 0,8 s |
| `/api/reanalizar_bloque` rápido / completo | 0,04 s / 0,06 s |
| Reanalizar desde la página (rápido) | 6,5 s |
| PDF rápido de 90 000 palabras con detector de demo (47 páginas) | 5,5–6 s |
| PDF rápido de 90 000 palabras con detector entrenado, desde la página (579 fragmentos) | **31 s** |
| Alimentar un libro de 50–60 000 palabras (txt, docx, epub) | 1,0–1,5 s (exe: 1,4–2,8 s) |
| `ia/ejemplo` (6 textos) | 1,3 s |
| Entrenar (293 000 palabras, 3 691 grupos) | 10,8 s (exe: 12,7 s) |
| Recalcular todo, 21 libros (dev) / 17 libros (exe, en varios procesos) | 5,8 s / 4,1 s |
| Abrir «Componentes de terceros» (589 000 caracteres) | 4,2 s |

## Lo que funciona bien

- Las dos vistas (corrector y juez) y los dos niveles funcionan de punta a punta con la novela entera. Los capítulos, el resumen del libro y los capítulos más sospechosos salen bien, y la navegación por capítulos y marcas también.
- Pedir propuestas, aplicar, deshacer (la pila se vacía bien) y reanalizar en nivel rápido funcionan. La edición a mano queda marcada («Has cambiado el texto…»).
- La ventana de resultados (`/resultados?de=…`) se sincroniza con la principal: al elegir un fragmento allí, la principal salta al capítulo y marca el subrayado. Al cerrarla, la columna vuelve a la principal en unos 10 s, gracias al latido.
- La validación está bien: textos de menos de 80 palabras, modo o nivel desconocidos, fragmentos fuera de rango, peticiones troceadas sin tamaño (411), más de 5 M caracteres (413), JSON de informe dañado, formatos no admitidos, PDF y DOCX rotos, y un DOCX renombrado a .epub (mensaje claro).
- Biblioteca: se proponen metadatos a partir del nombre y del EPUB (con aviso si la fecha es de 2023), se acepta la ficha incompleta, se rechazan los duplicados exactos y también los que solo cambian mayúsculas o espaciado, se controla el corte de 2022 al alimentar y al editar, los nombres reservados (`CON`) y las rutas trucadas (`../../evil.txt`) se limpian, y al quitar un libro se borra también su copia. El buscador aparece con más de 24 libros, no distingue tildes y busca por varias palabras.
- Se impide trabajar a la vez donde toca: recalcular durante el entrenamiento (409), entrenar durante el recálculo (409), dos entrenamientos (409). En cambio, analizar durante el recálculo sí se puede.
- Ajustes: con `DETECTAME_DATOS` las claves van a `config.env`. Se ha comprobado que se guardan, que se borran (una o las dos), que se quitan los saltos de línea (no se pueden inyectar variables) y que comillas, barras y `$` sobreviven a la ida y vuelta. Ninguna clave aparece en `detectame.log`. El tema y el tamaño se guardan y se aplican al recargar (`data-tema`, `data-tamano`).
- Reinicio: los 26 libros, el modelo entrenado y la clave guardada siguen ahí tras parar y volver a arrancar.
- Ejecutable: arranca, alimenta los cuatro formatos, recalcula en varios procesos sin dejar procesos colgados, entrena, analiza, exporta el PDF y sirve los textos legales y los rasgos.

## Errores

### E1 · Alto — «Reanalizar» tras un análisis completo no hace nada visible
- **Pasos:** Corrector → análisis **completo** → editar el texto a mano → pulsar «Reanalizar».
- **Esperado:** sale la confirmación del coste y, al aceptar, se reanaliza.
- **Real:** no pasa nada. `prepararAnalisis` muestra `#confirmar` y le da el foco a `#boton-confirmar`, pero `#confirmar` está dentro de `#entrada`, que está oculto mientras se ven los resultados. Lo comprobé en el DOM: `#confirmar` tiene `hidden=false`, y su padre `#entrada` tiene `hidden=true` y `display:none`. El texto de confirmación estaba ya escrito, pero no se veía. El foco se va a un botón invisible y el autor se queda sin poder reanalizar en nivel completo (en rápido sí funciona, porque no pide confirmación).
- **Dónde:** `detectame/static/app.js:146-156` (`prepararAnalisis`) y `:1585` (el botón «Reanalizar»). El bloque `#confirmar` está en `index.html`, dentro de `#entrada`.

### E2 · Medio — Los .txt en Windows-1252 se leen como Latin-1: comillas, rayas, € y apóstrofos se convierten en caracteres de control
- **Pasos:** subir un .txt guardado en ANSI (CP1252) con `“ ” — € ’` (`/api/leer` o alimentar).
- **Esperado:** `“Comillas” y raya — y euro €`.
- **Real:** `'\x93Comillas\x94 y raya \x97 y euro \x80 y apóstrofo \x92 …'`. En una novela española en ANSI, todas las rayas de diálogo desaparecen, lo que estropea el análisis (diálogo, frases) y la base.
- **Dónde:** `detectame/textos.py:119` (y `:210` para HTML). Habría que probar `cp1252` antes que `latin-1`.

### E3 · Medio — Con una clave inválida, el análisis completo «termina bien» con un aviso por cada bloque en vez de decir que la clave no vale
- **Pasos:** guardar en Ajustes una clave de Anthropic falsa → análisis completo de la novela.
- **Real:** estado `hecho` en 6,4 s, sin veredicto, con **33 avisos** (uno por bloque: «…no lo ha podido leer Claude: la API de Claude ha respondido con un error 401…») y `bloques_fallidos` = 31. Pangram aparece en inglés y en crudo: `Pangram no está disponible: Error returned by API: [401] {"detail":"Invalid API key"}`. Al guardar la clave no se comprueba nada.
- **Esperado:** cortar al primer 401 con un mensaje único («La clave de Anthropic no es válida: revísala en Ajustes») y, mejor aún, comprobar la clave al guardarla.
- **Dónde:** el bucle de bloques de `detectame/analisis.py` (`motivo_claude`, `analisis.py:200`); el mensaje de Pangram viene de `pangram_cliente.py`; el guardado, de `web.py:596-622`.

### E4 · Medio — El error de las propuestas de reescritura enseña el mensaje en bruto del SDK, en inglés
- **Pasos:** clave falsa → «Pedir propuestas de reescritura».
- **Real:** `No se han podido proponer alternativas: Error code: 401 - {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'invalid x-api-key'}, 'request_id': 'req_…'}.`
- **Esperado:** el mismo texto amable que en el análisis («la API de Claude ha respondido con un error 401…»), pasando el error por `motivo_claude`.
- **Dónde:** `detectame/web.py:776-781` (usa `{e}` directamente).

### E5 · Medio — El PDF no tiene glifos para los emojis
- **Pasos:** exportar el PDF de una novela con emojis (😂 🙄 👀…).
- **Real:** el registro dice `fpdf.output: Font MPDFAA+DejaVuSansOblique is missing the following glyphs: '👀' (\U0001f440), '🙄' (\U0001f644)`. pypdf extrae el carácter, pero en la página sale un hueco o un cuadro. En las citas de un informe que se entrega a terceros queda feo y cambia lo que se cita.
- **Dónde:** `detectame/informe_pdf.py:36` y `:425-427` (solo DejaVu). Falta una fuente de respaldo para emojis, o sustituirlos por su nombre.

### E6 · Bajo — Dos subidas a la vez del mismo libro: la segunda dice «puede que esté dañado»
- **Pasos:** dos `POST /api/alimentar` simultáneos con el mismo contenido nuevo.
- **Real:** la primera da 200. La segunda da 422 «No he podido leer ese archivo: puede que esté dañado.», y en el registro aparece `sqlite3.IntegrityError: UNIQUE constraint failed: libros.huella`.
- **Esperado:** «Ese libro ya está en la base.»
- **Dónde:** `detectame/referencia.py:384-391` (se comprueba la huella y se inserta después, en dos pasos) y `detectame/web.py:924-927`. Basta con capturar `sqlite3.IntegrityError` y convertirlo en `LibroRechazado("Ese libro ya está en la base.")`. Es raro desde la interfaz (sube los libros de uno en uno), pero puede pasar con dos ventanas abiertas.

### E7 · Bajo — Concordancia rota en el aviso de reanalizar
- **Real:** «…se conservan la explicación de antes que siguen en el texto.» (con un solo hallazgo).
- **Dónde:** `detectame/web.py:825-827`: el verbo y el relativo van siempre en plural.

### E8 · Bajo — La poda de tareas borra análisis completos terminados hace segundos
- **Pasos:** lanzar dos análisis completos (corrector y juez) y después 8 rápidos en el juez.
- **Real:** los dos completos dan 404 a los 5 s de terminar. Solo se protege el último de cada modo y el tope `MAX_TAREAS=6` se lleva los demás, aunque `VIDA_TAREA` sea de una hora. Con dos ventanas (o la de resultados de otro análisis) se pierde un informe que costó dinero.
- **Dónde:** `detectame/web.py:219-232`.

### E9 · Bajo (riesgo, solo en navegador) — La ventana de resultados se abre sola sin que el usuario la haya pedido
- **Qué pasa:** al terminar un análisis, `sondear` llama a `abrirResultados()` → `window.open` (`app.js:223`, `:744`). Esto ocurre segundos o minutos después del clic, así que Edge y Chrome lo tratan como ventana emergente no solicitada y la bloquean. El comentario de `app.js:742` («sin esperas delante») no se cumple en este caso. En el navegador integrado de la prueba, `window.open` cargó `/resultados` en la misma pestaña: la principal se perdió y la de resultados se quedó en «Esperando a la ventana principal…». Esto último puede deberse al navegador de pruebas, pero el bloqueo en Edge y Chrome es lo normal.
- **Afecta solo al modo navegador** (sin WebView2 o con `DETECTAME_NAVEGADOR=1`). Mejor dejar que la abra el botón «Ver resultados».

## Asperezas funcionales (no son errores)

1. **Los textos legales que se entregan dicen «Borrador de plantilla. Este texto no es definitivo»** (Condiciones y Privacidad). No debería venderse así.
2. **Exportar el PDF tarda 31 s** con el detector entrenado y 579 fragmentos (90 000 palabras, nivel rápido). El botón dice «Generando PDF…», pero no hay progreso ni forma de cancelar.
3. En el análisis **rápido**, la tabla «Capítulos» de la página y del PDF pone «Hallazgos 0» en todos los capítulos. Ahí no hay lectura de Claude, así que debería poner «—» u ocultarse la columna.
4. **Los análisis solo viven en memoria:** al reiniciar el programa, el informe se pierde y la página dice «No encuentro ese análisis…». Para una novela con análisis completo (≈1,4 €) conviene guardarlo en disco o, al menos, avisar antes de cerrar.
5. «Textos de IA de ejemplo» añade seis libros que se llaman todos «Relatos 1» o «Relatos 2» (tres de cada), y la respuesta los lista así, sin decir qué modelo es cada uno. La página sí explica que cuentan como una sola IA.
6. El buscador de la biblioteca no mira el nombre del archivo. Los libros sin título («Sin título», «sin_metadatos») solo se encuentran por la capa.
7. Si se alimenta sin título, se usa el nombre del archivo tal cual (`sin_metadatos`), mientras que «proponer» sugiere `sin metadatos`: la API y la interfaz no lo hacen igual.
8. «Proponer» no avisa de los archivos que luego fallarán (txt vacío, DOCX renombrado a .epub). El aviso llega al pulsar «Añadir».
9. `/api/leer` acepta un .txt vacío y devuelve un texto vacío sin decir nada.
10. El presupuesto de un texto vacío dice «0 palabras · 0 bloques · menos de 0,01 € de Claude».
11. Si se pide un análisis completo sin clave desde «reanalizar bloque», se hace uno rápido sin avisar (`claude_fallo: false`, sin `aviso`).
12. Con 31 bloques fallidos, la lista de avisos tiene 33 líneas casi iguales (ver E3). Convendría agruparlas.
13. «Estado de la base» (con «Recalcular» y «Entrenar») está plegado por defecto y esconde lo que más se usa tras alimentar.
14. «Texto nuevo» vacía la pila de deshacer sin preguntar (el texto se conserva).
15. «Componentes de terceros» pinta 589 000 caracteres de golpe (4 s). Convendría paginarlo o dejarlo plegado.
16. Las propuestas de reescritura dicen «frases de entre 9 y 16 palabras» para un fragmento de una sola frase de 9 palabras: el rango sale del contexto, no del fragmento.
17. El ejecutable de `dist` es de las 19:31 y el commit `a8c266b` de las 19:35: puede que no esté construido con el último código (dice 2.1.0).
18. Tras recargar, la página vuelve siempre a Corrector aunque se haya guardado `detectame.vista` (puede que sea a propósito).

## Lo que no se ha podido probar

- Las llamadas reales a Claude y Pangram (no había claves reales, como se pidió). La parte del completo se ha probado en modo demo y los errores, con claves falsas.
- La ventana nativa pywebview (WebView2) y su `abrir_resultados`. Se probó la sincronización por canal entre dos pestañas.
- La persistencia del tema entre sesiones del panel del navegador de pruebas: al reabrir el panel se borra su `localStorage`. Dentro de una misma sesión sí persiste al recargar.
