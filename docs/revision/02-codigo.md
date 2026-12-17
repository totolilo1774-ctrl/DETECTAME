# Code review 02: maintainability before sale

Scope: whole codebase at `construccion` / `4e8b9d1`. This was a read-only audit: the only file written is this report. `corpus/` was not read.
Reviewer stance: Staff-level judgment audit (correctness, readability, architecture, security, performance), focused on what a buyer or a new maintainer will run into.

## Verdict

**REQUEST CHANGES before sale. Nothing here blocks a merge. These are maintainability and supportability debts.**

The core is well above average for code built in two days. It has 588 passing tests, a careful local-only HTTP guard, typed dataclasses, a disciplined "no innerHTML" UI, Spanish user messages throughout, and a schema that never stores book text. The debts sit at the seams:

- the 900-line `web.py`;
- business rules re-implemented in JavaScript;
- PDF generation from a client-supplied dict;
- ad-hoc migrations;
- no version identity anywhere;
- almost no server-side logging of caught failures.

### Verification

- **Tests.** `.venv\Scripts\python.exe -m pytest -q` gave **588 passed in 188 s**. I read the tests alongside the code. They are strong on the Python core (web, PDF, referencia, recalculation). There are **no JavaScript tests**: `app.js`, `comun.js` and `resultados.js`, about 1,900 lines, are covered only by manual end-to-end checks.
- **Linter.** `uvx ruff check detectame tests` found **89 findings, 38 auto-fixable**. Ruff rules were applied as resolved by the installed ruff; the repo has no ruff config. Breakdown:
  - BLE001 blind-except: 17
  - I001 unsorted-imports: 16
  - F401 unused-import: 9. 2 are in package code (`detector.py:23` `METRICAS`, `web.py:40` `MAX_MARCAS_PDF`); 7 are in tests.
  - LOG015 root-logger calls: 7
  - TRY004: 5
  - SIM102, B008, FURB167, SIM905, S110 (try-except-pass), C408: 3 each
  - Others: 1–2 each, including ASYNC230 (blocking `open` in an async handler, `web.py:673`), SIM115 (`__main__.py:39,41`), PLW1510 and B017 in tests.
- **Build.** I did not rebuild. The existing `dist\Detectame` is about 201 MB.

---

## Important

**I1. `web.py` is a 900-line god module; all routes live inside one 550-line closure.**
`web.py:284-834`. `crear_app()` defines every endpoint (analysis, PDF, humanizer, library, IA layer, recalculation, training, config, shutdown) as nested functions sharing `estado`, `rutas` and `abrir_base` by closure. It also holds file-name sanitising (`nombre_seguro`), upload streaming, and dependency (re)construction for Anthropic and Pangram clients (`web.py:406-436`, duplicated with `app_desde_entorno` `web.py:851-878`).

Consequences:
- No endpoint can be read, reused or tested in isolation.
- Business logic, such as the humanizer evidence-shifting loop at `web.py:559-578`, hides in HTTP handlers.
- Every new feature grows the closure.

*Fix:* split into routers with `fastapi.APIRouter`: `rutas_analisis.py`, `rutas_biblioteca.py`, `rutas_config.py`. Share state through `app.state` plus a `Depends(obtener_estado)` provider.

Move non-HTTP logic into service modules:
- `nombre_seguro` and upload saving go to `biblioteca.py`;
- the humanizer evidence gathering goes into `humanizador.py`;
- client construction goes to one `construir_dependencias(ajustes, demo)` in `config.py` or a new `dependencias.py`. Both `app_desde_entorno` and `/api/configuracion` would call it.

**I2. Business rules are re-implemented in the browser, and they already diverge.**
`static/app.js:419-474` (`pctEspanol`, `actualizarCapitulos`) re-derives three things after a humanizer edit:
- the chapter percentages;
- the overall verdict, with the categories hard-coded as `>= 70` and `<= 30`;
- the intensities (`0.8` and `0.5`).

These copy `veredicto.py:12-13`, `vista.py:34-36`, `formato.pct` and `analisis._capitulos`. The top of `comun.js` claims "aquí no se formatea ningún número", which is no longer true.

There is a concrete divergence. Word weights use `/\S+/g` for chapters (`app.js:436`) and `/\w+/g` for the global verdict (`app.js:450`). JavaScript `\w` without the `u` flag is ASCII-only, so «canción» counts as 2 words. Python `contar_palabras` uses Unicode `\w+` (`textos.py:30`). After an edit, the verdict weights therefore differ from what the server would compute. The category thresholds will silently drift the first time someone tunes `UMBRAL_ALTO`.

*Fix:* have `/api/reanalizar_bloque` accept the whole edited informe, or a list of predictions plus the chapter spans, and return the recomposed `capitulos`, `veredicto` and `resumen_libro`. To do that, factor a `recomponer(informe_dict)` in `vista.py` that reuses `_capitulos`, `_categoria` and `pct`. Then delete `pctEspanol` and the threshold literals from `app.js`.

**I3. The PDF is rebuilt from a client-supplied report dict, which forces a 300-line validation and re-derivation layer.**
`informe_pdf.py:68-381` (`validar_informe_dict`, `_normalizar_*`, `_construir_crudo`) exists because `/api/informe.pdf` (`web.py:515-546`) receives the whole view dict back from the browser. The layer has two code paths, `Informe` versus `Mapping` (`informe_pdf.py:286-291`). It also has heuristic branches: "raw lists present → recompute marks, else trust `marcas`" (`informe_pdf.py:314-362`).

There is a latent trap. After a humanizer edit, `app.js:497-502` filters the raw `hallazgos`, `evidencias` and `predicciones` but never merges the new raw items, only `marcas` and `grupos` (`app.js:533-549`). Because raw lists are present, the PDF path would recompute marks and silently drop the re-analysed block. Today the PDF button only exists in Juez mode and the humanizer only in Corrector mode, so the trap is not reachable. It becomes reachable as soon as anyone adds "export PDF" to Corrector.

*Fix:*
- Keep the finished `Informe` server-side: it is already in `estado.tareas[id].informe`.
- Make the PDF endpoint `POST /api/informe.pdf {tarea: id}`.
- For edited reports, store the edited state server-side via the re-analysis endpoint (see I2).
- Then delete the dict-validation path, or keep only a thin path for tests.

**I4. Caught failures are not logged, so a customer's bug report will have nothing behind it.**
`web.py` imports no `logging` at all. Every broad `except Exception` turns the error into a Spanish message and drops the traceback:
- `_trabajar` at `web.py:484-487` (the whole analysis);
- `/api/leer` at `web.py:452`;
- `/api/informe.pdf` at `web.py:540`;
- `/api/humanizar` at `web.py:584`;
- `/api/reanalizar_bloque` at `web.py:616`, which also silently drops Claude's reading and shows the user fewer marks with no notice;
- `/api/alimentar` at `web.py:687`;
- `/api/ia/ejemplo` at `web.py:714,728`.

`Detector.cargar` swallows everything too (`detector.py:252`). `humanizador.py:489` counts any exception, including bugs, as "failed the meaning check". The log file only exists in frozen mode (`__main__.py:30-45`), it is opened by hand without a context manager, and it rotates only at start-up.

*Fix:*
- Add `log = logging.getLogger(__name__)` per module and `log.exception(...)` in every broad except. Keep the user message.
- Configure logging once in `main()` with a `RotatingFileHandler(carpeta_datos/detectame.log, 1 MB, 3)`, in all modes.
- In `reanalizar_bloque`, return an `aviso` when the Claude reading failed, rather than silently returning `[]`.

**I5. There is no single source of truth for the application version.**
- The installer version comes from the git tag in CI (`windows.yml:44-53`).
- `instalador.iss:5-7` defaults to `0.1.0`, while CI defaults to `0.0.0-dev`.
- The Python package has no `__version__`. There is no `pyproject.toml`.
- The PyInstaller spec sets no Windows version resource.
- The UI, the PDF footer (`informe_pdf.py:428`), `/api/salud` and the log never show a version.
- `modelo.joblib` and `referencia.sqlite` store a sklearn version and a metric version, but not an app version.

A buyer cannot tell which build a customer runs, and support cannot correlate a PDF with a release.

*Fix:*
- Add `pyproject.toml` with `version = "x.y.z"` and `detectame/__init__.py: __version__ = importlib.metadata.version(...)`, or a plain constant.
- Have CI read that version and fail if the tag disagrees.
- Pass it to ISCC (`/DVersion`) and to a PyInstaller `version_file`.
- Show it in `/api/salud`, the UI footer, the PDF footer and the first log line.

**I6. A dependency update silently destroys the user's trained detector.**
`detector.py:249-250` returns `None` when `version_sklearn` differs. `/api/libros` then reports `medicion: null` and the UI simply looks untrained. The user is never told why, even though they may have spent an hour curating the AI layer. Because `requirements.txt` pins `scikit-learn==1.9.1` but CI installs unpinned transitive dependencies (numpy and scipy are not pinned), even a rebuild of the same tag can change behaviour.

*Fix:*
- Have `Detector.cargar` return a reason, for example `(None, "modelo de otra versión")`, and surface an `aviso_apertura`-style message: «El detector se entrenó con otra versión: vuelve a pulsar Entrenar».
- Pin the full dependency tree with a lock file (`pip-compile`/`uv pip compile` with hashes) and install from it in CI.

---

## Moderate

**M1. Schema creation and migration run on every connection, that is, every HTTP request.**
`referencia.py:187-262`. Each `BaseReferencia(...)` runs table detection, a possible table rebuild (`_migrar_parrafos_con_id`), an `executescript` of every `CREATE … IF NOT EXISTS`, a meta insert and a `hay_pendientes()` query. `web.py:306-311` opens one per request, and `/api/libros` opens one every time the tab refreshes. The migration state is inferred from which tables exist; there is no explicit schema version. Each future migration adds another `existia and not tenia_x and …` branch.

*Fix:* use `PRAGMA user_version` with an ordered list of migration functions, run once in `crear_app()` at start-up. Make `BaseReferencia.__init__` only connect and set `PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000`, and consider `journal_mode=WAL` so analysis reads never wait on recalculation writes.

**M2. The per-connection percentile cache is useless across requests.**
`referencia.py:192,465-482`. `_cache` lives on the connection object, which is discarded after every request, so each analysis and each `/api/reanalizar_bloque` re-reads and sorts every metric column of the whole base. That is cheap today but grows linearly with the library.

*Fix:* add a process-level cache keyed by `(metric, layers, data_version)`. `data_version` can be bumped in `meta` on `alimentar`, `quitar` and `recalcular`.

**M3. Finished analyses are never evicted.**
`web.py:158,503`. `estado.tareas` keeps every `Tarea` with its full view dict, which includes the full text (up to `LIMITE_CARACTERES` = 5M chars) plus every mark, for the life of the process. Ten book-length analyses mean hundreds of MB. The dict is also written outside `estado.cerrojo` (`web.py:503`).

*Fix:* keep only the last N tasks (for example N = 4: one per mode plus spares) or evict finished ones after T minutes. Insert under the lock.

**M4. Background work is not mutually exclusive.**
Three things can overlap:
- `/api/entrenar` (`web.py:821-832`) can run while `/api/recalcular?todo=1` is rewriting books. With `todo`, there are no "pending" books, so `puede_entrenar` does not block it, and the model trains on a half-recalculated base.
- `/api/alimentar` and `/api/libros/{id}` DELETE can run during a recalculation. Deletes are only caught later as FK errors turned into warnings.
- There is no cap on concurrent `/api/analizar` jobs: each one starts a thread plus a 4-thread Claude pool (`analisis.py:299`).

*Fix:* add one `estado.trabajo_base: threading.Lock` (or a small state machine) that covers recalculation, training and deletes. Return 409 «Espera a que termine…» while it is held. Cap running analyses at 1–2.

**M5. One unexpected block failure throws away a paid full analysis.**
`analisis._remoto` (`analisis.py:166-186`) catches only `LecturaFallida` and `anthropic.APIError`. Any other exception (a bug in `verificar`, a `KeyError` in a Pangram response, an `httpx` error not wrapped by the SDK) propagates through `f.result()` (`analisis.py:303`). It kills the whole job after every other block's Claude call has already been billed.

*Fix:* catch `Exception` per block, log it, and record `aviso_claude = "El bloque N no se pudo explicar (error interno)."`. The report then still renders.

**M6. Internal exception text leaks into user-facing Spanish messages.**
`web.py:485-487`, `585`, `715`, `730` and `referencia.py:145,149,419` interpolate `str(e)`. That text can be English SDK text, SQLite text ("database is locked") or a bare `KeyError: 'x'`. This breaks the otherwise consistent Spanish UX.

*Fix:* map known exception types to Spanish messages. For the rest, show «error interno (detalles en detectame.log)» and log the traceback (see I4).

**M7. Error kinds are detected by matching message substrings.**
- `web.py:724,758`: `"ya está" in str(e)` decides "duplicate".
- `comun.js:90`: `a.startsWith("Base de referencia pequeña")` decides the empty-state text.
- `app.js:908`: `p.aviso.startsWith("Formato no admitido")`.

Rewording a message breaks the behaviour, and the tests would not necessarily notice.

*Fix:* add `class LibroDuplicado(LibroRechazado)`. Give warnings and proposals a machine code next to the text, for example `{"codigo": "base_pequena", "texto": …}` and `Propuesta.formato_admitido: bool`.

**M8. Train/inference feature skew risk from duplicated logic.**
The "which paragraph group owns this trait match" rule (bisect plus the between-groups fallback) is written twice:
- `referencia.medir_texto` at `referencia.py:125-130` (training rows);
- `Detector._vector` at `detector.py:260-268` (inference).

The `rasgo:<id>` per-1,000-words feature formula is also duplicated (`referencia.py:559` and `detector.py:273`). If one copy changes, the model silently scores on features it was not trained on.

*Fix:* add one `asignar_a_grupos(inicios, fines, coincidencias)` and one `fila_rasgos(palabras, cuentas, ids)` in a shared module (for example `metricas.py`), used by both.

**M9. Juez rendering is duplicated between PDF and web, strings included.**
The selection logic (confirmed versus "solo Claude" indicios, the fallback to detector groups with intensity >= 2, grouping by chapter) and the Spanish copy are written twice:
- `informe_pdf.py:48-53` (`NOTA_LIMITES`, `NOTA_SIN_PRUEBAS`, `NOTA_GRUPOS_RAPIDO`, `NOTA_INDICIOS`) and `informe_pdf.py:743-772`;
- `comun.js:267-303`, with the same sentences hard-coded.

*Fix:* have `vista.vista_informe` emit a `secciones_juez` structure (lists of mark ids plus their notes). Both the PDF and `nodosPruebas` render from it, so the copy lives in one Python place.

**M10. Constants and helpers are duplicated across modules.**

| What | Where |
|---|---|
| Layer display names (three copies) | `web.py:58-61`, `informe_pdf.py:40-46`, `app.js:834-840` |
| `HOST` / `PUERTO` | `web.py:50-51`, `__main__.py:18-19` |
| `DETECTAME_PUERTO` parsing (three copies, all crash with a bare `ValueError` on a bad value) | `web.py:862`, `web.py:897`, `__main__.py:338` |
| Data-folder layout (two copies; `ruta_base` and `ruta_modelo` are dead outside tests) | `rutas.py:31-48` and `web.Rutas` (`web.py:76-96`) |
| Year-parsing regex | `web.py:669`, `web.py:768` |
| Key cleaning | `web.py:416,426`, `config._limpiar_linea` |
| `_sin_repetir` | `analisis.py:273`, `vista.py:52` |
| Pre-2022 layer rule (with different wording) | `referencia.py:324-327`, `referencia.py:534` |

*Fix:* one `capas.py` (ids, names, descriptions, year rule) served to the UI via `/api/estado` or `/api/capas`. Use `rutas.py` as the only path authority (`Rutas` built from it). Add one `leer_puerto(ent)` with validation and a Spanish error.

**M11. Modules import each other's private helpers.**
- `informe_pdf.py:21-31` imports `_capitulo`, `_grupos`, `_marcas`, `_porcentaje`, `_sin_repetir` and `_veredicto` from `vista`.
- `web.py:44` imports `referencia._desde_nombre`.
- `__main__._parar_servidor` reads `web._servidor_activo` (`__main__.py:326-331`).
- `__main__.py:261,275` calls `api._vincular` and `api._al_cerrar_principal`. The underscore is forced by pywebview, which is fine, but the class should then document that it is the internal API.

*Fix:* promote what is shared to public names, or move it into the module that needs it. Expose `web.detener_servidor()`.

**M12. Pricing and model configuration are frozen in code.**
`analisis.py:35-42` hard-codes USD-per-MTok prices for five model ids, plus a fixed EUR rate of 0.92. `config.py:12` hard-codes the default model id. An unknown `DETECTAME_MODELO` silently falls back to Opus pricing (`analisis.py:137`). Prices and model ids change; the estimate will quietly go wrong after sale.

*Fix:* move the table to a data file (`datos/precios.yaml`) with a `fecha` field. Show «tarifa de <fecha>» in the estimate. Warn when the model is not in the table.

**M13. A production build reads `.env` from the current working directory.**
`config.py:57` and `web.py:841`. In the installed app the CWD depends on how the app was launched. A stray `.env` in that folder overrides keys and even `DETECTAME_DATOS`. `leer_entorno` reads `config.env` via `ruta_config()`, which consults `os.environ` and not the merged mapping. So a `DETECTAME_DATOS` set in `./.env` changes where the database lives but not where `config.env` is read from.

*Fix:* only honour `./.env` when not frozen (`not getattr(sys, "frozen", False)`). Resolve `DETECTAME_DATOS` first, then read `config.env` from that folder.

**M14. Settings from the environment are not validated.**
`int(DETECTAME_PALABRAS_BLOQUE)` (`config.py:76`) accepts 0 or negative values and crashes on text. The port is parsed the same way (see M10). A crash before the window opens produces only the generic error page.

*Fix:* validate ranges in `cargar_ajustes` and raise a Spanish `AjustesNoValidos`.

**M15. The CI pipeline is not reproducible and does not exercise the shipped path.**
- CI uses Python **3.12** (`windows.yml:28`), development uses 3.13, and the README says "3.12 o superior".
- `requirements.txt` mixes runtime and dev (`pytest`) dependencies and pins no transitive packages.
- The smoke test sets `DETECTAME_SIN_NAVEGADOR=1` (`windows.yml:69`), which skips pywebview entirely (`__main__.py:348`). The WebView2 window path, the one customers use, is never started in CI.
- The job has `contents: write` for all steps, including running tests, and actions are pinned to moving major tags.

*Fix:*
- Pin one Python version everywhere (3.13) and use a lock file.
- Split `requirements-dev.txt`.
- Add a smoke step that starts the window path, with a hidden or offscreen window, or at least imports `webview.platforms.winforms` in the frozen exe.
- Scope `contents: write` to the release step job, and pin actions by SHA.

**M16. Packaging gaps for a commercial product.**
- **Bundle size.** The `.spec` collects all submodules of `anthropic`, `sklearn`, `scipy.*` and `webview` (`detectame.spec:28-43`). That explains much of the 201 MB bundle and makes hidden-import maintenance fragile.
- **No Windows metadata.** There is no version resource and no code signing (documented as a known SmartScreen warning). `AppPublisher=Detectame` is generic, and the installer has no `LicenseFile` or EULA.
- **No third-party notice file.** The bundle ships `fpdf2`, which is LGPL-3.0, alongside BSD/MIT packages and the LibreOffice es_ES dictionary. `datos/LICENCIA-diccionario.txt` still contains unfilled template placeholders (`__LOCALES__`, `__VERSION__`).

*Fix:*
- Trim `collect_submodules` to what PyInstaller's hooks miss, guided by `--debug=imports` / a warn file.
- Add `version_file`, `AppPublisher` and `LicenseFile`.
- Generate `THIRD_PARTY_NOTICES.txt` (for example with `pip-licenses`) and ship it with the installer.
- Get a legal check on LGPL compliance for fpdf2 (onedir keeps it replaceable, which helps) and on the dictionary licence.

**M17. Documentation has drifted from the code.**
- `README.md:14,95` still says the app opens in the browser, that relaunching "abre otra pestaña", and "luego cierra la pestaña del navegador". The app now opens its own pywebview window, and `docs/manual/instalar.md:28-31` is already correct.
- `.env.ejemplo` says that without the Anthropic key "la aplicación no arranca". The code starts without it (`web.py:858-860`).
- The spec contradicts itself. §5 says the app "se niega a arrancar sin ninguna de las dos". §2, §6 and §7.2 say "Pangram dicta el veredicto". §7.6 makes the own detector primary and Pangram a second opinion, and that is what the code does. §7.5 says `datos/referencia.sqlite`, while the code uses `%APPDATA%\Detectame`. §7.9 promises a manual "con capturas", and the manual has none.
- `docs/superpowers/progreso.md:131` reports "493 passed"; the suite now has 588.
- `docs/superpowers/plans/…` is a build-time artefact that a buyer may mistake for current design.

*Fix:*
- Update the README launch and exit paragraphs and `.env.ejemplo`.
- Add a "Superseded by §7.6" banner to the old spec sections, or rewrite the spec to match.
- Move `plans/` and `progreso.md` to `docs/historia/` with a note.

---

## Minor

- **m1.** `web.py:673` opens a blocking file with `open()` inside the async `alimentar` (ruff ASYNC230), so writes of up to 100 MB block the event loop between chunks. *Fix:* use `aiofiles`, or do the write in `run_in_threadpool`.
- **m2.** `Dependencias.pangram: object | None` (`analisis.py:103`) and `_Estado.detector: object | None` (`web.py:156`) lose type checking. *Fix:* use `PangramText | None` and `Detector | None` behind a `TYPE_CHECKING` import.
- **m3.** `nombre_seguro` (`web.py:103-129`) loops `while True` with no upper bound. *Fix:* cap at about 10,000 and raise a Spanish error.
- **m4.** Concurrent `alimentar` calls of the same book race past the duplicate-fingerprint check (`referencia.py:334`), hit the `UNIQUE` constraint, and the generic handler reports «puede que esté dañado» (`web.py:687-689`). *Fix:* catch `sqlite3.IntegrityError` and raise `LibroRechazado("Ese libro ya está en la base.")`.
- **m5.** `cambiar_ficha` and `quitar` look a book up by loading every book (`referencia.py:531`, `web.py:779`). *Fix:* use a `libro(id)` query.
- **m6.** EPUB metadata is parsed with `xml.etree.ElementTree` on untrusted files (`referencia.py:597-603`, `textos.py`). Python's expat refuses external entities, so the risk is low. Using `defusedxml` is cheap hardening for a product that parses user-supplied archives.
- **m7.** `cargar_anexo` is `lru_cache`d and returns a mutable dict that is shared by `/api/rasgos` and the PDF (`anexo.py:36,80`). *Fix:* return a deep copy or an immutable structure.
- **m8.** `ANIO_DESCONOCIDO = 0` is a sentinel stored in a `NOT NULL` column (`referencia.py:66`). *Fix:* use a nullable column at the next real migration (M1 makes that easy).
- **m9.** The root logger is used directly (ruff LOG015 ×7, `__main__.py`, `referencia.py:179`), and there are 3 `try/except: pass` blocks (`__main__.py:223,237,278`). *Fix:* use module loggers and log at debug level.
- **m10.** The `api()` helper (`comun.js:28-39`) and `descargarPdf` (`comun.js:314-319`) duplicate error-body parsing, and uploads use a hand-rolled `XMLHttpRequest` (`app.js:941-972`). *Fix:* use one helper.
- **m11.** The UI polls `/api/tareas` every 700 ms and `/api/recalcular` every 1 s (`app.js:188,1090`), and `/api/estado` re-reads `config.env` from disk under the global lock on every call (`web.py:365-387`). This is fine locally but worth a note.
- **m12.** No JavaScript lint or test tooling exists. *Fix:* add ESLint, plus a small Playwright or `node --test` suite for `actualizarCapitulos` and `aplicarAlternativa`. Those are the riskiest client functions.
- **m13.** There is no ruff or formatter configuration in the repo. *Fix:* add `[tool.ruff]` to the new `pyproject.toml` and run `ruff check --fix`, which clears 38 findings including all import-order and unused-import ones.

---

## What is done well

- **Local-only guard.** `web.py:313-326` checks the Host header against DNS rebinding and checks Origin and `Sec-Fetch-Site` on mutating requests, with a body-size cap. This is better than most local apps.
- **Upload handling.** Uploads are streamed with a hard cap (`_leer_limitado`). `nombre_seguro` handles Windows reserved names, MAX_PATH and races with `xb`.
- **Privacy by design.** The schema stores metrics, never book text. That is stated in the docstring and respected in the code.
- **Recalculation.** It is parallel, deterministic (results are saved in order so ids stay stable), degrades to sequential if the pool fails, uses `spawn` everywhere, and `freeze_support()` is placed correctly in `lanzador.py`.
- **XSS discipline.** The UI never puts author text into `innerHTML` (`el()`/`textContent` only).
- **Server-side copy.** All Spanish number formatting and copy is centralised server-side in `formato.py` and `vista.py`. I2 is a regression from that good design, not the design itself.
- **Tests.** The Python suite is meaningful: it covers HTTP guards, migrations from old databases, PDF edge cases, and recalculation with multiple processes.

---

## Refactors worth doing before sale (in order)

1. **Version identity (I5).** Add `pyproject.toml` with the version, `__version__`, CI tag check, the exe version resource, and show the version in `/api/salud`, the UI, the PDF and the log. This is half a day and makes everything else supportable.
2. **Logging (I4, M6).** Add module loggers, a rotating file handler in all modes, `log.exception` in every broad except, and Spanish-only user messages. About half a day.
3. **Split `web.py` (I1, M10, M11).** Create routers plus `capas.py`, `biblioteca.py`, `dependencias.py`, with one path and port authority. This is mechanical, and the existing `test_web.py` protects it. One to two days.
4. **Move rules back to the server (I2, I3, M9).** Keep reports server-side by task id, generate the PDF from the stored `Informe`, recompose after humanizer edits on the server, and emit the juez sections from `vista.py`. This deletes `pctEspanol`, `actualizarCapitulos` and most of the dict normalisation in `informe_pdf.py`. Two to three days, and the biggest maintainability win.
5. **Database lifecycle (M1, M2, M4).** Use `user_version` migrations at start-up, `busy_timeout` and WAL, a process-level percentile cache, and one lock for jobs that rewrite the base. About one day.
6. **Shared feature extraction (M8).** One function for group assignment and trait rows, used by both training and inference. Two hours, and it removes a silent-accuracy risk.
7. **Reproducible build (I6, M15, M16).** Add a lock file, one Python version, separate dev requirements, a window-path smoke test, trimmed hidden imports, third-party notices and a licence or EULA, plus the model-version message in the UI.
8. **Documentation pass (M17).** Fix the README launch text and `.env.ejemplo`, mark superseded spec sections, and archive the build plans.
