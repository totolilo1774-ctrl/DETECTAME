# 03 · Test quality review (pre-sale)

Repository `detectame`, branch `construccion`, HEAD `4e8b9d1`. Review date: 2026-11-30.
Scope: the `tests/` suite against `detectame/` (Python back end) and `detectame/static/` (front end). `corpus/` was not read. No project file was changed. The suite ran with the project venv (Python 3.13.18, Windows 11).

## 1. How the numbers were obtained

`pytest-cov` is not in `requirements.txt` and the venv has no `pip`. So I installed `pytest-cov 7.1.0` and `coverage 7.18.0` into a scratch folder with `uv pip install --target …`, put that folder on `PYTHONPATH`, and ran:

```
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --cov=detectame --cov-branch --cov-report=term-missing --durations=25
```

Result: **588 passed, 0 failed, 149 warnings, 308.6 s (5 min 08 s) with coverage on**. I did not time a run without coverage.

Recommendation: add `pytest-cov` and `pytest-timeout` to a separate `requirements-dev.txt` so that coverage can be reproduced and checked in CI.

## 2. Coverage

Total: **91 %** combined line and branch coverage. That is 4,101 statements with 279 missed (**93.2 % of lines**) and 1,238 branches with 128 partial.

| Module | Stmts | Miss | Branch | Partial | Cover |
|---|---:|---:|---:|---:|---:|
| `__main__.py` (launcher, window) | 256 | 78 | 56 | 9 | **68 %** |
| `demo.py` | 120 | 11 | 36 | 8 | **85 %** |
| `humanizador.py` | 304 | 35 | 112 | 15 | **86 %** |
| `informe_pdf.py` | 549 | 34 | 206 | 30 | 91 % |
| `web.py` | 646 | 48 | 118 | 9 | 91 % |
| `pangram_cliente.py` | 200 | 12 | 100 | 10 | 91 % |
| `textos.py` | 295 | 16 | 118 | 12 | 92 % |
| `voz.py` | 93 | 5 | 38 | 5 | 92 % |
| `comparador.py` | 157 | 7 | 62 | 5 | 94 % |
| `analisis.py` | 217 | 7 | 50 | 3 | 95 % |
| `claude_lector.py`, `detector.py`, `referencia.py` | | | | | 96 % |
| `config.py`, `metricas.py`, `veredicto.py`, `vista.py` | | | | | 97–99 % |
| `anexo.py`, `formato.py`, `normalizacion.py`, `rutas.py` | | | | | 100 % |
| **`static/*.js` (2,112 lines) and `*.html` (363 lines)** | — | — | — | — | **0 %, not measured, no tests** |

For a codebase this size, the Python back end is unusually well tested. The tests are behavioural, they have Spanish names that read like a specification, they inject fakes at the network boundary (Claude, Pangram), and they cover error paths, size limits (413), host and origin checks (403), schema migrations, and the equivalence of serial and parallel recalculation. The weak spots are concentrated: the desktop launcher, the whole front end, and a few error and cleanup branches.

Caveat: code that runs inside the `spawn` process pool is not traced, because coverage does not follow subprocesses here. `medir_archivo` shows as covered only because other tests also call it in-process.

## 3. Riskiest untested paths

Ordered by impact on a paying user.

### Critical: the front end (0 tests)

`app.js` (1,492 lines, about 115 functions) holds logic that can **corrupt or misreport the user's manuscript**, and none of it is exercised:

1. **`aplicarAlternativa` (app.js 477–564).** This function splices the replacement text into `inf.texto`, shifts the offsets of every chapter, mark, group, finding, prediction, evidence item and window by `delta`, renumbers ids, then merges the re-analysed block back in.
   - Chapters are shifted using cut-off `fin`; everything else uses `bloqueFinAntes`.
   - An off-by-one here silently misplaces highlights or chapter boundaries.
   - Undo (`deshacerCambio`) depends on a JSON snapshot.
2. **`componerTexto`, `capturarEdicion` and `leerPintado` (617–648).** The user's manual edits are rebuilt from `contenteditable.innerText`, with NBSP replacement and blank-line collapsing, then spliced back chapter by chapter from the end. `innerText` behaves differently across engines (WebView2 and Chrome versions), so this is the main path where an author could lose text.
3. **`parrafos` and `segmentos` (258–340).** These handle paragraph splitting and the priority of overlapping marks (a finding beats a bare figure, and among equals the shortest wins).
4. **Python and JS logic that drifts apart.** `actualizarCapitulos` (427–474) recomputes on the client what the server already computes:
   - **Bug candidate (a Prove-It test is needed).** The global verdict weight uses `/\w+/g` in JS (line 451). In JS, `\w` is ASCII-only, so `también` counts as 2 words and `pequeño` as 2. On the server, `contar_palabras` uses Python's Unicode `\w+`. The per-chapter weight uses yet another rule (`/\S+/g`, line 436). So after the user applies one alternative, the overall "% IA" shown can differ from what the server would report for the same text.
   - `pctEspanol` copies `formato.pct`. JS uses float `Math.round`, while Python uses `Decimal` with `ROUND_HALF_UP`.
   - The category thresholds `>= 70` and `<= 30` are hard-coded in JS. Python uses `UMBRAL_ALTO` and `UMBRAL_BAJO`.
5. **The two-window protocol** (BroadcastChannel; app.js 677–827, resultados.js). This covers the `hola`, `sigues`, `sigo` and `adios` heartbeat, the 6 s timeout, generation numbers that reject stale requests, and remote `aplicar-alternativa` calls. The current tests only grep that `new BroadcastChannel(NOMBRE_CANAL)` appears in the source.
6. **Book feeding UI** (`recibirArchivos`, `leerCarpeta`, `subirFila`, `alimentarLote`). Batch upload, the per-row metadata form, and partial failure.

### High: the desktop launcher (`__main__.py`, 68 %)

Lines 264–331 are uncovered, and they are the actual product experience:

- the window lifecycle in `_abrir_ventana`;
- the 120 s boot watchdog that should load `PAGINA_ERROR`;
- falling back to the browser when `webview.start` raises;
- `_hay_webview2` (detection of the WebView2 runtime);
- `_solo_ventana` (opening a second window when the app is already running);
- `_parar_servidor`.

The CI smoke test starts `Detectame.exe` with `DETECTAME_SIN_NAVEGADOR=1`, so it **never opens the window**. These paths can be verified only by hand (see section 7).

### Medium: back-end branches with no test

- `web.py 612–617`, `/api/reanalizar_bloque`. If Claude fails, `except Exception: hallazgos = []`: the findings disappear and the user is not told. This needs a test, and probably a UX decision.
- `web.py 684–689, 714–730, 755–761`. These are the cleanup branches that delete the copied file in `biblioteca/` when feeding fails, or when "IA de ejemplo" fails. If they are wrong, orphan files pile up on the user's disk.
- `web.py 570–585`. Alternatives that come with evidence, and the generic exception mapping.
- `web.py 829–830`. `entrenar` raising `ValueError`.
- `web.py 224–232`. The `_apagar` thread (the real shutdown is covered only by the CI smoke test on the exe).
- `web.py` keeps every finished analysis in `estado.tareas` and never removes it: each one holds the full text and report. There is no test or limit for memory growth in long sessions with whole books.
- `humanizador.py 344–356, 396–400`. The voice profile and own-sample sections of the prompt are never built in a test. This is the "respects your voice" selling point.
- `humanizador.py 489–491`. A failure in the judge call is silently counted as a "sentido" discard.
- `textos.py 136–151`. The Latin-1 fallback and media-type-less items when reading EPUB HTML. Real-world EPUBs will hit this.
- `pangram_cliente.py 124–148`. The anchor and fallback branches of `recolocar`.

## 4. Flaky and slow tests

| Test | Problem | Fix |
|---|---|---|
| `test_pangram_cliente.py::test_rendimiento_*` (3 tests, lines 107–194) | Wall-clock asserts `perf_counter() - t < 1`. They passed here even with coverage, but they are the first to fail on a loaded CI runner or a slow laptop. | Mark them `@pytest.mark.perf` and keep them out of the default run, or loosen the bound to about 5 s and rely on an operation counter. |
| `test_recalculo.py::test_en_paralelo_queda_igual_que_uno_a_uno` (5.8 s) and `test_en_paralelo_avisa_igual_de_los_que_fallan` (3.2 s) | They start a **real `spawn` ProcessPool** on Windows. They are valuable (they check that pickling works and that parallel results equal serial ones), but they are slow and sensitive to antivirus and resource load. | Keep them, mark them `slow`, and add `pytest-timeout` (for example 60 s) so that a hung pool cannot block CI. |
| `test_recalculo.py::test_importar_la_tarea_no_arranca_servidor_ni_ventana` (2.2 s) | Starts a subprocess Python. It is fine, but it is the same kind of slow. | Mark it `slow`. |
| `test_web.py::esperar` (line 61) | Polls background analysis threads with a 10 s deadline. It is acceptable, but every analysis test depends on thread scheduling. | Raise the limit when coverage or CI is on, or inject a synchronous runner into `crear_app` for tests. |
| `test_analisis.py:326` (`retrasos={0:0.3,…}`) | Uses `sleep` to force out-of-order completion. It is not flaky, but it is **weak**: it still passes if the threads happen to finish in order, so it may never exercise reordering. | Drive the order with a `threading.Event` or barrier, as `PangramFalso` already does. |
| 149 `ResourceWarning: unclosed database` | SQLite connections are never closed. The `base` fixture in `conftest.py` has no teardown. Some warnings are reported under `test_portada` and `test_estado`, which use no base fixture, so the **app itself may also leak a connection** (not confirmed: these warnings fire when garbage is collected, not where the leak happened). On Windows an open SQLite handle locks the file. | Add `yield` plus `base.cerrar()` to the fixtures, find out which app code opens the leaked connection, then run with `-W error::ResourceWarning`. |

Total runtime with coverage is about 5 minutes. The 25 slowest tests take about 70 s; the rest of the time is spread across many 0.3–1.5 s tests, mainly PDF generation and model training. With `pytest-xdist` (`-n auto`) it should drop to well under 2 minutes, because the tests already use `tmp_path` and do not share state.

## 5. Tests that check implementation details instead of behaviour

These do not hide bugs today. They make refactoring expensive, and a buyer's engineers will notice them.

- **`test_detector.py`** reaches into private members: `_pipe`, `_features`, `_vector`, `_pesos_muestra`, `_redactar` and `_cabeza`. At lines 321–327 it overwrites the sklearn `coef_`, `mean_`, `scale_` and `var_` arrays by hand. Instead, build a `Detector` from a small, deterministic training set and assert on `predecir()` and on the text it writes.
- **Raw SQL through `base._con` and `base._cache.clear()`**, in `test_comparador`, `test_detector`, `test_recalculo` and `test_referencia`. This is acceptable for migration tests and for the serial-versus-parallel dump comparison. Using it to *set up* states ("mark as pending", "delete feature rows") ties the tests to the schema. Add a small test helper or public method (for example `marcar_pendiente(libro_id)`).
- **Tests that grep source files:**
  - `test_paginas_sin_innerhtml_y_mismo_canal` (a line filter, not a parser, so `/* … */` blocks spread over several lines confuse it);
  - `test_apariencia_temas`;
  - `test_pagina_trae_las_cajas_de_ia` (asserts that literal strings exist in `app.js`);
  - `test_el_lanzador_llama_a_freeze_support_antes_de_nada` (parses the lines of `lanzador.py`).

  These are lints posing as tests. Keep the `innerHTML` ban as an ESLint rule (`no-restricted-properties`). Replace the rest with E2E assertions on the rendered page.
- **Full-sentence equality on UI copy** (for example `test_linea_de_la_capa_de_ia`). It breaks on any wording change. Assert on the numbers and names instead, and keep one snapshot-style test per message if the copy really is part of the contract.
- **`test_main.py`** monkeypatches private helpers such as `_salud_activa`, `_arrancar_servidor` and `_abrir_ventana`. This is acceptable, because those are the operating-system and GUI boundary.

## 6. Proposed test plan

### 6.1 Quick wins (about one day)

1. Add `requirements-dev.txt` with `pytest-cov`, `pytest-timeout`, `pytest-xdist` and `playwright`. Add a `pytest.ini` or `pyproject` section with:
   - markers `slow`, `perf` and `e2e`;
   - `addopts = -m "not e2e and not perf"`;
   - `--cov-fail-under=90`;
   - `timeout = 120`.
2. **CI.** `.github/workflows/windows.yml` runs `pytest` **only on `v*` tags and manual dispatch**, and on **Python 3.12**, while development uses 3.13. Add a `push` and `pull_request` workflow with a 3.12 and 3.13 matrix that runs unit tests with coverage. Run E2E in a separate job.
3. Close SQLite connections in the fixtures and make `ResourceWarning` fail the run.

### 6.2 Back-end unit tests to add (priority order)

| Priority | Test | Why |
|---|---|---|
| Critical | `reanalizar_bloque` when Claude raises: the response must say the findings are missing (or at least the current behaviour is pinned down) | Findings currently disappear without notice |
| Critical | Cleanup when feeding fails: failure during `alimentar`, during `ia/ejemplo` and during `ia/pegar` leaves no file in `biblioteca/` (`web.py 684–761`) | Disk leak on the user's machine |
| High | `construir_prompt` with `PerfilVoz` and own samples: the sections are present, no `«« »»` nesting, Spanish number format | The voice feature is untested |
| High | Judge call raises inside the humanizer: the alternative is dropped and the counter is right, and it is never returned unchecked | Quality-control promise |
| High | Task store: N analyses do not grow memory without limit (after adding eviction, test the limit and that ids older than the limit return 404 with the "reiniciado" message) | Long sessions with whole books |
| Medium | EPUB with Latin-1 HTML and items without media type; DOCX with tables, headers and footnotes; PDF without a text layer (scanned) must give a clear error | Files from the real world |
| Medium | `entrenar` raising `ValueError` must give a 422 with a Spanish message | Error path |
| Medium | Shared parity fixture: a JSON file of `(p, expected pct string, category)` cases produced from `formato.pct` and `veredicto._categoria`, run by both pytest and the JS tests | Prevents drift between Python and JS |

### 6.3 Front-end unit tests (no Node toolchain needed)

The scripts are classic, non-module scripts that define globals. The cheapest option is **Playwright for Python**: open the served page and call the pure functions through `page.evaluate`. Top-level `function` and `const` bindings can be reached by name from evaluated code. (The alternative is Node with `node:test` plus `jsdom` and loading the files through `vm`, but that adds a second toolchain to a Python-only project.)

Cases:

- `parrafos(texto, a, b)`: blank lines containing spaces or tabs, `\r\n`, leading and trailing whitespace, empty range, a range that starts in the middle of a paragraph.
- `segmentos`: overlapping marks, where a finding beats an evidence item and the shortest wins; marks that extend past the paragraph; adjacent marks.
- `desplazarRango` and `capituloDePosicion`: a position exactly at a chapter boundary, and the last chapter.
- **`aplicarAlternativa`**, with `api` stubbed through `page.route("**/api/reanalizar_bloque")`:
  - after replacing `[i, j)` with a longer, then a shorter, then an empty string, `inf.texto` is exactly `old[:i] + new + old[j:]`;
  - every mark and group after the block moves by `delta`, and every one before it stays put;
  - the chapter tramos still cover the text with no gaps;
  - `deshacerCambio` restores the previous report byte for byte;
  - a failed re-analysis keeps the text change and shows the warning.
- **Prove-It for the word-weighting bug.** Two groups with equal probability spread, one with accented prose and one with ASCII-only prose. The client-recomputed `veredicto.porcentaje_ia` must equal what `/api/analizar` returns for the same text. This test should fail today because of the ASCII `\w` at app.js:451.
- `pctEspanol` against the shared parity fixture, including 0, 0.0009, 0.005, 0.0095, 0.285, 0.695 and 0.705.
- `componerTexto`: edit two chapters through the DOM and check that the composed text equals the expected splice, and that the margin buttons are not included.
- The `atenderMensaje` protocol: messages with another window's `de` are ignored; a stale `generacion` is rejected with "El análisis ha cambiado"; when `sigo` does not arrive within 6 s, the results column comes back.

### 6.4 Minimal end-to-end smoke test

**Harness.** Add `tests/e2e/conftest.py` with a session fixture that:

1. creates `tmp = tmp_path_factory.mktemp("e2e")` and picks a free port;
2. starts `python -m detectame.web` as a subprocess with `cwd=tmp`, so that no `.env` is picked up, and with an environment that:
   - **removes** `ANTHROPIC_API_KEY` and `PANGRAM_API_KEY`;
   - sets `DETECTAME_FALSO=1`, so Claude, Pangram and the detector are the offline demo versions and nothing costs money;
   - sets `DETECTAME_DATOS=tmp/datos`, `DETECTAME_BIBLIOTECA=tmp/bib` and `DETECTAME_PUERTO=<port>`;
3. polls `/api/salud` and yields `http://127.0.0.1:<port>`;
4. at teardown, `POST /api/salir` with the right `Origin` header, then kills the process if it is still running.

This never touches the user's real `%APPDATA%\Detectame` or port 8765. Use `pytest-playwright` with Chromium, and also with `channel="msedge"`, which is closest to WebView2.

**Flows.** One test each, about 30–60 s in total:

1. **Paste, quick analysis, results window, PDF.**
   - Go to `/`, fill `#texto-entrada` with about 600 words, choose "rápido" and run the analysis.
   - Wait for marks or the verdict in `#texto`.
   - Click "Ver resultados", catch the popup with `context.expect_page()`, and check that the verdict there matches the main window.
   - Click a list item in the popup and check that the main window selects that fragment (BroadcastChannel).
   - Switch to Juez, re-run the analysis, then use `page.expect_download()` on the PDF button. Check that the bytes start with `%PDF` and that `pypdf` extracts the verdict percentage shown on screen.
2. **Complete analysis and humanizer** (demo Claude). In Corrector, select a highlighted fragment, ask for alternatives, apply one, check that the text changed only inside the range, then undo and check that the text is restored.
3. **Feed a book.**
   - In the Alimentar tab, upload a generated `.txt` with `set_input_files`, fill in author, title, year 1990 and layer "moderna", then feed it.
   - Check that the row appears with its word count.
   - Repeat with year 2022 and check the rejection message.
   - Remove the book and check that the row and the copy in `biblioteca/` are both gone.
4. **Recalculate.** With one book fed, click Recalcular and see "Todo está al día…". Mark the book as pending (directly in the test's SQLite file, before the server opens it, or through a fixture), recalculate, and watch the progress bar reach the end.
5. **Train.**
   - Seed through HTTP first, for speed: at least 30,000 words of human text across layers, plus "Añadir textos de IA de ejemplo", or three pasted AI texts.
   - Click Entrenar and check that the measurement card appears and `/api/estado` reports `detector: true`.
   - Run a quick analysis again and check that the verdict now comes from the user's own detector.
6. **Configuration.** Save a fake key `sk-ant-test-…`. The page shows "guardada" and never echoes the value, `tmp/datos/config.env` contains it, and removing it works.
7. **Accessibility pass**: run `axe-core` through `page.add_script_tag` on `/` and `/resultados` in the five themes.

**Run with:**

```
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt   (or: uv pip install …)
.venv\Scripts\python.exe -m playwright install chromium msedge
.venv\Scripts\python.exe -m pytest -m e2e tests\e2e -p no:cacheprovider --browser chromium --browser-channel msedge
```

In CI, add a `windows-latest` job after the unit tests, uploading traces on failure (`--tracing retain-on-failure`). This tests the **browser** path (`window.open`). The WebView2 path (`window.pywebview.api.abrir_resultados`, `ALLOW_DOWNLOADS`) stays manual.

## 7. Pre-release checklist on a clean Windows machine

Use a fresh Windows 10 22H2 VM and a fresh Windows 11 VM, with a standard (non-admin) user and no Python installed.

**Install**
- [ ] SmartScreen and antivirus reaction to the unsigned installer; check whether code signing is needed before selling.
- [ ] The installer runs without admin rights (or asks for them clearly). Start-menu icon, optional desktop icon, and an uninstall entry.
- [ ] Install path containing spaces and non-ASCII characters (for example a user profile named `José Núñez`), and with OneDrive redirecting the Desktop and Documents folders.
- [ ] **WebView2 missing**: on a stripped VM, remove or block the runtime and check that the app falls back to the browser cleanly (the `_hay_webview2` path).

**First run**
- [ ] The app opens in its own window. The Configuración tab is shown first. Pasting and saving a real Anthropic key and a Pangram key works. Keys are never shown again. `%APPDATA%\Detectame\config.env` is created.
- [ ] With no internet: the quick analysis works, and the complete analysis shows a clear Spanish error, not a stack trace.
- [ ] Start a second instance while the first is open: no second server, and a window opens or comes to the front.
- [ ] Port 8765 already taken by another program: a clear message or a fallback port.

**Main flows** (with real keys, small budget)
- [ ] Paste text, quick analysis, then "Ver resultados" opens the second native window. Clicking in it moves the main window. Closing it brings the results column back within about 6 s.
- [ ] Complete analysis of a 50,000-word novel (DOCX, PDF, EPUB): progress, time, the real cost compared with the estimate, and memory use in Task Manager.
- [ ] Juez, then PDF: the download dialog appears inside WebView2, the file opens in Edge and Acrobat, the accents and «» quotes render, and the "Rasgos de IA" annex is present.
- [ ] Corrector: apply an alternative, undo it, edit a chapter by hand, re-analyse. **Copy the final text out and diff it against the expected text.**
- [ ] Feed a whole folder of books, including a corrupt file and a duplicate. Run Recalcular and Entrenar, then run an analysis with the trained detector.
- [ ] Use up the Pangram balance, or use an invalid key: the analysis goes on without Pangram and says so.

**Display and accessibility**
- [ ] 100 %, 125 %, 150 % and 200 % DPI, and two monitors with different scaling (the `_escala_pantalla` code). Window position restored after the window was on a monitor that is now disconnected.
- [ ] The five themes (sistema, claro, oscuro, papel, contraste), Windows High Contrast, keyboard-only navigation, and Narrator reading the marks.

**Shutdown, upgrade, uninstall**
- [ ] "Salir" closes both windows and the process (check that no `Detectame.exe` is left in Task Manager). Closing the window with the X button does the same.
- [ ] Upgrade over a previous version: the base, trained model, keys and biblioteca are kept, and the "métricas antiguas" warning appears when relevant.
- [ ] Uninstall: decide and document whether `%APPDATA%\Detectame` (the user's base and keys) is kept. This is a privacy question for the product description.
- [ ] Check `%APPDATA%\Detectame` for log files with personal data or keys in plain text.

## 8. Summary for the buyer's due diligence

- **Strengths:** 588 fast, isolated, behaviour-focused back-end tests; 91 % branch-aware coverage; security limits tested; deterministic fakes for paid APIs; a smoke test of the packaged exe in CI.
- **Gaps to close before sale:**
  - no front-end tests at all, although about 2,100 lines of JS edit the user's manuscript;
  - the native-window launcher is untested and the CI smoke test does not cover it;
  - CI does not run tests on push or PR, and uses a different Python than development;
  - leaked SQLite connections;
  - a likely Python/JS mismatch in word weighting.
- **Estimated effort:** about 1 day for the quick wins and CI; 2–3 days for the back-end additions and JS unit tests; 2–3 days for the Playwright E2E suite; half a day per manual release pass on two VMs.
