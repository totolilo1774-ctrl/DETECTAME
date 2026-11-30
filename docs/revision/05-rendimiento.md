# 05 - Performance review (Detectame, branch `construccion`, HEAD 4e8b9d1)

Mode: **Deep for measurements I could take locally** (packaged exe on a throwaway port, dev venv, a copy of `referencia.sqlite`, a Chromium page driving the real UI). No Lighthouse/CrUX applies (local desktop app on 127.0.0.1), so no CWV scorecard; the relevant metrics are time-to-ready, analysis latency, memory and bundle size.
Stack: FastAPI + uvicorn on 127.0.0.1, SQLite, vanilla JS UI in pywebview/WebView2, PyInstaller `--onedir`, Python 3.13, 8 logical cores.

Constraints respected: `corpus/` never read; the app on 8765 and `%APPDATA%\Detectame` untouched (the base was copied to `%TEMP%\perf05`; the exe ran with `DETECTAME_DATOS=<temp>`, `DETECTAME_PUERTO=8794`, `DETECTAME_SIN_NAVEGADOR=1`, and was stopped with `POST /api/salir`). Nothing in the repo was modified except this report.

**Measurement caveat.** The machine was noticeably loaded and import time swings by about 2x between runs (Defender-style scanning of thousands of small files, other heavy processes). I give the quiet-machine and loaded numbers separately; relative shares were stable. Synthetic text has few "marks" (hallazgos), so the UI numbers are a lower bound for a real "completo" analysis.

---

## 1. Measured numbers

### 1.1 Startup (the "~30 s" problem)

| Measurement | Result |
|---|---|
| Packaged `Detectame.exe` (server-only mode) launch -> `/api/salud` answers | **29.7 s** (reproduces the ~30 s) |
| Dev venv `import detectame.web`, loaded machine (3 runs) | 34.8 / 38.1 / 38.3 s |
| Dev venv `import detectame.web`, quiet machine (2 runs) | 17.3 / 18.3 s |
| `-X importtime` (inflated, loaded): 4,226 modules imported | 59 s total |
| After imports: `app_desde_entorno` (model load 0.03 s, open DB 0.03 s, yaml rasgos) | well under 0.2 s |
| Static page load once the server is up (css+3 js, 106 KB) | DOMContentLoaded ~0.6 s |

So **startup is ~99 % Python imports**; the server logic itself is negligible. Breakdown (cumulative, from `-X importtime`, loaded run; quiet-machine absolute seconds from separate timings in brackets):

| Import | Share of `detectame.web` | Notes |
|---|---|---|
| `anthropic` | **40 %** (23.8 s) [9-10 s quiet] | The SDK eagerly imports **~2,340 modules** (`anthropic.types.beta.*`, `lib.vertex`, `lib.tracing`, opentelemetry...). `import anthropic.types.beta` alone = 11.5 s on the loaded machine. Needed only for the "completo" level, which needs an API key. |
| `sklearn` (+ scipy ~13 s self time, numpy, joblib) | **33 %** (19.5 s) [4.5 s quiet for the 4 submodules used, + joblib 3.6 s loaded] | Pulled in by `detector.py` top-level imports. The shipped model is `StandardScaler + LogisticRegression` (2.9 KB), i.e. inference is a dot product. |
| fastapi/starlette/pydantic | 7 % | Needed. |
| `fpdf`+fontTools (`informe_pdf`) | 4 % | Only needed for the PDF export endpoint. |
| `pangram` (+ requests/urllib3) | 3 % | Needed only with a Pangram key. |
| everything else (pypdf, docx, yaml, httpx, numpy...) | ~13 % | Mostly needed. |

Floor measured: importing only the web stack + fpdf + pypdf + docx + yaml + httpx + numpy takes **~6 s quiet**, versus ~17.5 s for the full `detectame.web`. Removing anthropic and sklearn from the import path should bring the packaged app from ~30 s to roughly **8-12 s** (my estimate: same ratio, 6/17.5 of the current time plus pywebview).

Other import-time facts:
- pywebview + pythonnet: `import webview` 1.9 s, `pythonnet` 1.2 s (main thread, concurrent with the server thread; the window with "Abriendo Detectame..." appears on this path, the page waits for the server).
- `detectame/__main__.py` is cheap (2 s with webview-free imports).

### 1.2 Quick-level analysis of a ~90,000-word novel

Synthetic Spanish text, 91,524 words, 505,615 chars, 38 "Capitulo N" chapters, 25 % dialogue (generated, not corpus), `nivel=rapido`, modo corrector, trained detector present, copy of the real base (51 books, 3.7 M words).

| Run | Time |
|---|---|
| Packaged exe, via `/api/analizar` + polling (3 runs) | 12.9 / 12.9 / 9.7 s |
| Packaged exe, from the page (loaded browser) | 7.5-7.8 s |
| Dev venv, fresh `BaseReferencia` per run (as `web._trabajar` does) | 5.0 - 5.7 s |
| Dev venv with `cProfile` | 12.1 s (profile overhead) |
| Response size | 32 blocks, 916 groups, **3.27 MB JSON** |

cProfile breakdown of the 12.1 s (profile-inflated; shares are what matter):

| Where | Time | Share |
|---|---|---|
| SQLite `execute` calls (6,988) inside `comparar` | 5.8 s | **48 %** |
| - `direccion_ia` -> `base.palabras()` + `base.fuentes_control()` called **3,469 times** (once per group x metric) | 5.0 s cumulative | |
| - `_valores_ordenados` cold loads (new `BaseReferencia` per analysis -> `_cache` is empty) | 2.2 s | |
| `buscar_rasgos` (41 regexes, 640 calls) | 1.77 s | 15 % |
| `calcular_metricas` | 1.63 s | 13 % |
| `_capitulos` -> `encontrar_encabezados` twice (`_titulo_en_mayusculas` builds a letter list for every paragraph) | 0.9 s | 7 % |
| detector `predecir` | 0.47 s | 4 % |
| `vista_informe` + `json.dumps` | 0.09 + 0.06 s | <2 % |

Prototype of the fixes (monkeypatched in a scratch script, not in the repo): memoise `palabras`/`fuentes_control`/`frecuencia`/`direccion_ia`, share the sorted-value cache across `BaseReferencia` instances, short-circuit `_titulo_en_mayusculas` with `len(linea) <= 60`:
**5.5 s -> 1.8-2.65 s (about 2.6x faster; second and later runs ~1.9 s).**

### 1.3 Base, percentile queries and indexes

Copy of the real base: 5 MB, 51 books (46 moderna, 1 clasicos, 4 ia_control), 47,595 groups (`parrafos`), 41,794 `parrafos_sin_medir` rows, 1,544 `parrafos_rasgos`.

| Query | Time | Note |
|---|---|---|
| `_valores_ordenados` for one metric (join + correlated `NOT EXISTS` + `ORDER BY`) | 0.165 s (47,140 rows) | Plan: SCAN p, correlated subquery on the autoindex, TEMP B-TREE for ORDER BY. Fine as a one-off. |
| All 4 metrics x 6 capa sets (what one analysis can touch) | 2.0 s | paid on **every** analysis because the cache lives in the instance |
| `palabras()` | 0.33 ms | x3,500 calls = 1.2 s |
| `fuentes_control()` | 0.54 ms | x3,469 calls = 1.9 s |

Indexes: `parrafos(libro_id)`, `parrafos_rasgos(libro_id)` plus the PK autoindexes. No index is missing for current queries; the cost is **how often** they run and that the cache is per-instance, not the schema. `journal_mode=delete`, page size 4096, freelist 8 pages: nothing to tune.

### 1.4 Recalculation (51 books, 3.7 M words, ~5 min reported)

I could not reproduce the 5 min without the corpus; what I measured on synthetic 91k-word books:
- `medir_archivo` serial: **1.8 s per 91k words** (metrics 0.74 s + rasgos 0.85 s, + ~0.2 s hash/words), i.e. ~20 us/word -> 3.7 M words ~ 73 s serial.
- 4 spawn workers, 12 books: 7.7 s vs 21.6 s serial = **2.8x** (70 % efficiency; 8 logical cores are available, `procesos_recalculo()` caps at 4).
- **File reading dominates for PDFs**: reading the same 91k words costs `.txt` ~0 s, `.epub` 0.05 s, `.docx` 0.65 s, **`.pdf` 5.1 s (pypdf) - 3x the measuring cost**. If the 51 books are mostly PDF, reading is >70 % of the 5 minutes; real PDFs (images, fonts, layout) will be worse than my fpdf-generated one.
- DB writes (47k group inserts, per-book transaction) are not significant.

### 1.5 UI rendering of a whole novel (real `app.js` against the real API, Chromium via the browser pane)

| Case | Result |
|---|---|
| 38 chapters: `JSON.parse` of 3.2 MB | 13-23 ms |
| 38 chapters: first `pintarAnalisis()` | 29 ms (49 ms to next frame), DOM 580 nodes, 99 nodes in `#texto`, 15.7k chars painted |
| 38 chapters: switching chapter | 1-2 ms |
| **Whole novel as ONE chapter** (no headings): 506k chars | 67 ms (86 ms to frame), **3,871 DOM nodes**, 3,387 inside `#texto` (contenteditable) |
| One-chapter switch / repaint | 38-64 ms |
| `JSON.parse(JSON.stringify(inf))` for undo snapshot | 31-40 ms; `structuredClone` (BroadcastChannel to results window) 30 ms |
| JS heap after 5 analyses in one page | 25-31 MB |

Verdict: **chapter-by-chapter painting already works and is fast; nothing to fix for rendering time.** The risks are in the payload (below), unbounded undo history, and untested typing latency in a 500 KB contenteditable when a book has no detectable chapters.

Payload composition (3.54 MB in `vista_informe` JSON, text of the book appears ~4 times):
`predicciones` 1.05 MB (each carries `tramo.texto`), `metricas` 1.03 MB (same), `capitulos` 0.58 MB (each carries its full chapter text), `texto` 0.57 MB, `grupos` 0.29 MB, `evidencias` 18 KB, `marcas` 11 KB. The UI never reads `inf.metricas`, `predicciones[].tramo.texto`, `capitulos[].tramo.texto` or `evidencias[].tramo.texto` (only `.inicio/.fin`). Removing `tramo.texto` everywhere: 3.54 MB -> **1.68 MB**; also dropping `metricas`: **1.23 MB** (-65 %). gzip would give 0.58 MB but is pointless on loopback.

### 1.6 Memory

| Point | Working set | Commit (private) |
|---|---|---|
| Packaged exe, idle after startup | 205 MB | 624 MB |
| After 5 quick analyses of 91k words | 253 MB | 674 MB |
| Dev python after imports only | 200 MB | 624 MB |
| - baseline python | 14 MB | 7 MB |
| - + web stack/fpdf/pypdf/docx/numpy | 87 MB | 297 MB |
| - + anthropic | 121 MB (+34) | 331 MB |
| - + sklearn/scipy/joblib | 196 MB (**+75**) | 620 MB (**+289**) |
| Spanish dictionary (humanizer, first "alternativas" request) | +~60-80 MB, 0.84 s load, 660k words in a `frozenset` | |

- `estado.tareas` is never pruned: every finished report (several MB of Python objects, ~10 MB per 90k-word analysis here) lives until exit.
- The WebView2 side adds the page + the second results window (its own copy of the 3.2 MB report via `BroadcastChannel`).
- The corrector's undo stack (`S.pilaDeshacer`, `app.js:486`) stores a full deep copy of the report per applied alternative and is unbounded.

### 1.7 PyInstaller bundle (`dist/Detectame`, 203 MB; installer 71 MB compressed)

`Detectame.exe` 33 MB (PYZ: 6,258 modules, 30.7 MB compressed) + `_internal` 171 MB.

| Component | Size | Excludable? |
|---|---|---|
| `scipy` 49.9 MB + `scipy.libs` (OpenBLAS) 19.3 MB | **69 MB** | Yes, if inference stops using sklearn (scipy is only there because of sklearn). |
| `sklearn` 13.6 MB (+5.4 MB in PYZ) | 19 MB | Yes if training moves out of the packaged app or is imported lazily (training still needs it - see fix 3 for the trade-off). |
| `numpy.libs` (OpenBLAS) 20.2 MB + numpy 6.1 MB | 26 MB | Stays (numpy needed). |
| `PIL` 12.9 MB (of which `_avif` 7.5 MB, `_imaging` 2.5, `_imagingft` 2.1) | 13 MB | Partly: only fpdf2 needs Pillow; exclude `PIL._avif`, `PIL._webp` and friends that fpdf never calls (test the PDF export). |
| `lxml` 6.8 MB | 7 MB | Needed by python-docx. |
| `detectame/datos/es_ES.dic.txt` 7.9 MB | 8 MB | Needed (could be shipped compressed; negligible). |
| `pydantic_core` 5.5, `libcrypto` 7.5, `python313.dll` 5.9 | | Needed. |
| PYZ junk: `pygments` 1.7 MB, `setuptools` 0.9 MB, `_pytest` 0.6 MB, `narwhals` 0.9 MB, `pytest` pulled in despite `excludes=["pytest"]` (the spec excludes `pytest`, not `_pytest`) | ~4 MB | Yes: add `_pytest`, `pygments`, `setuptools`, `pkg_resources`, `pip`, `narwhals` (if nothing needs it after fix 3). |
| `scipy.optimize/_highspy` 6.4 MB, `scipy.io/_fast_matrix_market` 2.7 MB, `scipy.interpolate`, `spatial`, `stats` | ~25 MB | Only via hooks/excludes while sklearn is still there; risky. Removing scipy altogether is the clean way. |

Estimated size without sklearn/scipy and with the junk excluded: **~203 MB -> ~105-110 MB** (installer ~71 MB -> ~40 MB).
Also: `dist/instalador` holds **7 installers, 483 MB** (1.0.0 ... 1.3.0), and `build/` 109 MB - disk clutter, not shipped (all ignored by git).

---

## 2. Top bottlenecks and fixes, ranked by impact

### 1. Lazy-import `anthropic` (and `pangram`) - saves ~40 % of startup (~9-10 s quiet, ~14 s loaded)
`detectame/analisis.py:18`, `detectame/claude_lector.py:8`, `detectame/web.py:872-873` (`app_desde_entorno` always does `import anthropic` / `from pangram import PangramText`, even with no key) and `detectame/pangram_cliente.py:9`.
- Create the client only when a key exists and import inside the function (`web.py:418`/`428` already do this for key updates).
- `analisis.py` uses `anthropic` for the type of `Dependencias.claude` and for `except anthropic.APIError` in `_remoto`: use `TYPE_CHECKING` for the annotation and import inside `_remoto`/`_motivo_api`, which only run at "completo" level (or wrap with `except Exception` and check `type(error).__module__.startswith("anthropic")`).
- Same for `claude_lector.py` (`import anthropic` only for exceptions/types) and `humanizador.py` (uses the client only on demand).
- Import on first "completo" analysis / first humanize request; if desired, warm it in a background thread after the page is ready (`threading.Thread(target=lambda: __import__("anthropic")).start()`), so it never blocks the page.
- Memory benefit: -34 MB WS until first use.

### 2. Remove sklearn/scipy from the runtime path (numpy-only inference) - saves ~25-33 % of startup, -75 MB RAM, -69 to -88 MB of bundle
The shipped detector is `StandardScaler + LogisticRegression` (`detector.py:285-312` already reads `scaler` and `clf.coef_`). Export `mean_`, `scale_`, `coef_`, `intercept_`, `features`, `medicion`, `version` to `modelo.json`/`.npz` at training time and implement `predict_proba` as `1/(1+exp(-(z @ coef + b)))`; the contribution computation already uses plain numpy.
- Keep `from sklearn...` inside `entrenar()` only (lazy), so training still works from the same code. Decide whether the installer should include sklearn at all: if training has to stay in the packaged app, ship sklearn but never import it at startup (still gains the startup and RAM, not the 88 MB of disk).
- `Detector.cargar` today also refuses models of another sklearn version (`detector.py:249`); a numpy model removes that fragility.
- Drop `joblib` from the startup path (it was 3.6 s loaded, imported at `detector.py:14`).
- Validation needed: probabilities must match sklearn to ~1e-12 on the stored base; the existing `tests/test_detector.py` is the place for that.

### 3. Fix the N+1 queries in the comparison and share the base cache across analyses - quick analysis 5.5 s -> ~2 s (2.6x)
`comparador.py:156-166` `direccion_ia` calls `base.palabras((CAPA_CONTROL,))` and `base.fuentes_control()` (two SQL queries) for every group x metric (3,469 times here); `comparador.py:236` `base.palabras()` per block; `_evidencia_rasgo` -> `frecuencia` per rasgo per block; `web.py` creates a **new** `BaseReferencia` per analysis (`abrir_base`), so `_cache` (sorted metric lists, 4 x 6 loads = 2 s) is rebuilt every time.
- Memoise `palabras`, `fuentes_control`, `frecuencia` and `direccion_ia` per metric inside `BaseReferencia` (store in `_cache`; it is already cleared on every mutation).
- Make the sorted-value cache process-wide, keyed by the DB path and invalidated when `alimentar`/`quitar`/`recalcular`/`cambiar_ficha` run (or keyed by `PRAGMA data_version` / file mtime), e.g. a `_Compartida` object in `_Estado` handed to each per-task `BaseReferencia`. Use `array('d')`/numpy for the lists (1.5 MB per 47k floats as Python objects).
- Optional: precompute `direccion_ia` for the 4 metrics once per analysis, not per group.
- Fixes for the remaining Python cost: compute `encontrar_encabezados` once in `_capitulos` (it is also called inside `detectar_capitulos`), and test `len(linea) <= _MAX_TITULO_MAYUSCULAS` first in `_titulo_en_mayusculas` (`textos.py:370`; saves ~0.8 s here).
- The regex rasgos (1.3-1.8 s for 91k words) can be sped up by compiling each rasgo's patterns into one alternation or by pre-filtering with `re.compile(...).search` on case-folded keywords, but this is second-order.

### 4. Shrink the report JSON (3.5 MB -> ~1.2-1.7 MB) and prune finished tasks
- In `vista.vista_informe`/`Informe.a_dict` drop `tramo.texto` for `metricas`, `predicciones`, `capitulos`, `evidencias` (the UI reads only `inicio/fin`; `app.js:510` writes `c.tramo.texto` back but nothing reads it) and drop `metricas` unless the PDF endpoint truly needs it (`validar_informe_dict` does not require it).
- Evict finished tasks: keep the last N (e.g. 4) or expire after ~30 min in `_Estado.tareas`; today each report stays in memory for the whole session (~10 MB per 90k-word analysis).
- Cap the undo stack (`app.js:486`: store a diff or keep at most ~5 snapshots; each is a full `JSON.parse(JSON.stringify(inf))` of the report).

### 5. Recalculation: parallelise reading, raise the worker cap, and measure per stage
- Reading dominates for PDFs (5.1 s vs 1.8 s measuring for 91k words). Raise `procesos_recalculo()` to `max(1, min(6, cpu-1))` (here 8 cores: 4 workers gave 2.8x; 6-7 should give ~4x), unless memory with huge PDFs was the reason for the cap - then cap by file size (e.g. 2 workers for PDFs > 20 MB).
- Log per-book `read`/`measure` seconds into `detectame.log` so the real 5 min can be attributed (I could not reproduce it without the corpus).
- Consider pypdf's `extract_text` alternatives only if PDFs are the majority; a cheap win is skipping books whose `huella`/size/mtime is unchanged (already done by "pendientes" for version changes; `Recalcular todo` ignores it).

### 6. Bundle slimming (after fix 2)
- `empaquetado/detectame.spec`: remove the `sklearn`, `scipy.*`, `joblib` entries from `collect_submodules`, and the sklearn/scipy `hiddenimports`; add `excludes=["_pytest", "pytest", "pygments", "setuptools", "pkg_resources", "narwhals", "scipy", "sklearn"]` (the last two only if training is dropped from the exe); exclude unneeded Pillow codecs (`PIL._avif`, `PIL._webp`).
- `collect_submodules("anthropic")` packs 2,397 modules (2.5 MB in the PYZ); harmless with lazy loading.
- Tidy `dist/instalador` (483 MB of old installers) and `build/`.

### 7. Smaller items
- `web.py:503` computes `trocear(...)` in the `/api/analizar` request path (0.35 s for a 505 KB text) and `presupuestar` computed it just before; pass the block count along or compute inside the worker thread.
- Humanizer dictionary (`humanizador.py:81`): 660k words in a `frozenset`, 0.84 s and ~60-80 MB on the first request; replace with a compact sorted-bytes/`marisa`-like lookup or load on a background thread when the page opens.
- UI: `pintarCapitulo` does `grupos.find(...)` per paragraph (O(paragraphs x groups)); fine at 916 groups, revisit if a "completo" report adds hundreds of marks. If no chapters are detected, the whole novel is one contenteditable of ~3.4k nodes (67-86 ms paint here); offer a "split into ~5,000-word sections" fallback when `capitulos.length == 1` and the text is long, and test typing latency there.
- `joblib` model version pinning (`detector.py:249`) silently drops the detector after a library bump; the numpy model in fix 2 removes this.

---

## 3. Expected effect if fixes 1-4 are applied

| Metric | Now | Estimate after |
|---|---|---|
| Time to page ready (packaged) | ~30 s | ~8-12 s |
| Quick analysis, 91k words | 5.5 s dev / 8-13 s packaged under load | ~2 s dev / ~4-5 s packaged |
| Report payload | 3.3 MB | ~1.2-1.7 MB |
| Idle RAM (WS / commit) | 205 / 624 MB | ~95 / ~335 MB |
| Bundle | 203 MB (installer 71 MB) | ~105-110 MB (installer ~40 MB) |

## 4. What was not measured

- Real corpus recalculation (corpus not read); the 5 min figure is unverified, reading cost per format was measured on synthetic equivalents.
- "Completo" level (needs Claude/Pangram keys and network).
- Window-appearance time of the pywebview shell (GUI timing not captured; the server was started without the window).
- Typing/scroll latency in WebView2 with a 500 KB contenteditable, and UI behaviour with hundreds of marks.
- Fixes were prototyped only as monkeypatches in scratch scripts; none applied to the repo, none covered by tests yet.
