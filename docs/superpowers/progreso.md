# SDD ledger — plan: /home/user/Detectame/docs/superpowers/plans/2026-11-28-detectame-plan.md

Scope of this run: Tasks 1 and 2 only (author approved starting these; Tasks 3+ wait on the "alimentador" redesign).
Spec: /home/user/Detectame/docs/superpowers/specs/2026-11-28-detector-ia-design.md

## Pre-flight scan
| Rows | Produces / consumes | Finding |
|---|---|---|
| T1 ↔ T2 | T1 `requirements.txt` (fpdf2, pypdf, python-docx) consumed by T2 tests/reader | consistent |
| T1 self | creates `.gitignore`, which the controller already committed | Ruling: T1 edits the existing .gitignore to include the plan's entries — harmless — none |
| T2 self | `test_trocear_corta_en_parrafo_y_no_supera_maximo` asserts `b.texto.endswith("palabra")` (trimmed tramos) and reconstructs original by joining slices with only "\n" removed; trimmed trailing spaces make that reconstruction fail | Ruling: tramos are whitespace-trimmed; the reconstruction assertion compares with ALL whitespace removed (`re.sub(r"\s", "", ...)`) — preserves the intent (no text lost, order kept) — if wrong, only a test assertion changes |
| T2 self | PDF fixture: plan allows generating it with fpdf2 in a fixture | Ruling: generate in conftest fixture, no binary committed |
| T2 ↔ later | `Tramo` used by T5/T7 | interface fixed as in plan |
Ruling: anthropic pinned to 1.17.0 (not 2.14.0) — SDK docs at hand cover 1.x — if wrong, a version bump in Task 5
Task 1: complete (commits bd548dd..1e169e4, review clean; minors noted: DETECTAME_PALABRAS_BLOQUE non-numeric/<=0 unvalidated — parked for final review)
Task 2: review 1 — Important: PDF tests skip silently without TTF (Review Focus item). Ruling: reviewer Minor 1 (weak page-number/header assertions) folded into this Important — both make the Review Focus test check nothing — cost if wrong: a slightly larger fix round.
Task 2: minor (deferred): fallback decoding latin-1 should be cp1252 (Windows .txt dashes/quotes)
Task 2: minor (deferred): corrupt/encrypted/image-only PDFs raise raw pypdf errors or return ""
Task 2: minor (deferred): width-based paragraph rebuild merges ~9/519 paragraphs in the real novel; "etc."/ellipsis + capital splits sentence; "—Vete. —dijo." splits
Task 2: fix round 1/5 (2 addressed, 0 open — PDF font guaranteed, assertions tightened; commits c88d57d..4cf6781)
Task 2: minor (deferred): PDF fixture no longer exercises "line starts with dash" paragraph-break rule
Task 2: complete (commits 1e169e4..4cf6781, review clean after 1 fix round)
PAUSE: Tasks 3+ wait — spec amended with §7.5 Alimentador (three layers); plan must be revised and spec amendment approved by author.
Plan revised (a75760f): 14 tasks, alimentador. Author decisions: three layers, cutoff year < 2022.
Ruling: author declined the Pangram credential form — run key-free tasks 5,6,7,8 now; Tasks 3,4,9+ wait for keys — order deviation is harmless (5-8 don't consume 3/4) — cost if wrong: none.
Task 5: review 1 — Important: inline noteref splits paragraph (textos.py:108)
Task 5: minor (deferred): <br/> inside <p> becomes paragraph break (brief says one paragraph per <p>) — verse lines count as paragraphs
Task 5: minor (deferred): missing spine member → KeyError fails whole book; text title pages not filtered; rootfile without full-path TypeError; encrypted zip RuntimeError uncaught; non-UTF8 XHTML silently replaced
Task 5: fix round 1/5 (1 addressed, 0 open — inline noteref; commits 0267ae9..593db9c)
Task 5: minor (deferred): inline-tag denylist misses code/q/cite/abbr etc. (would still split if they carry noteref)
Task 5: complete (commits a75760f..593db9c, review clean after 1 fix round)
Backup: pushed construccion to el-otro-reel-factory branch ccr-a8ced99c-b57yy4 (remote 'respaldo'). Ruling: no PR opened — a PR would propose merging an unrelated project into the reel factory's main — cost if wrong: author opens it manually.
Task 6: review 1 — Important: en_un_mundo_donde too broad + mixed signals; testimonio_de/papel_crucial include common words; negative tests too weak
Ruling: reviewer Minor 5 (possible double count of one span by several patterns of the same trait) folded into the loop as verify-and-fix — figures must be exact (spec goal 6) — cost if wrong: small extra test
Task 6: minor (deferred): en consecuencia/por consiguiente, imprescindibles/apasionantes may be common in human prose — judge with real base
Task 6: minor (deferred): Task 7 must use the same min_palabras as analysis; Task 8 must derive inicios_repetidos from the metric
Repo: pushed main+construccion to totolilo1774-ctrl/detectame; draft PR #1 construccion→main; subscribed.
Task 6: fix round 1/5 (3 addressed, 0 open; commits 4f6b82d..79fdf63)
Task 6: minor (deferred): testimonio_de description mentions símbolo; unmodified "es un testimonio de" alternative; hoy_en_dia fires on plain human use (calibrate with base); trait id en_un_mundo_donde misleading
Task 6: complete (commits 593db9c..79fdf63, review clean after 1 fix round)
Pangram MCP mini-test (550 human words + ~500 AI words): both calls failed — "The connected API billing account needs more API credits."
Task 7: review 1 — Approved with Important: percentil full scan per call (minutes on a novel) → fix loop
Task 7: minor (deferred): recalcular aborts on IntegrityError/OSError; recalcular accepts empty text; frecuencia accepts unknown rasgo_id; duplicate check outside insert txn
Task 7: fix round 1/5 (1 addressed, 0 open — percentile cache; commits d8d59cf..7c78bb9); full suite 97 passed
Task 7: minor (deferred): recalcular non-ValueError mid-loop skips cache clear; no test of cache invalidation by recalcular; cache per instance
Task 7: complete (commits 79fdf63..7c78bb9, review clean after 1 fix round)
Note: re-reviewer subagent attempted archive_session (denied by classifier, nothing changed).
Author approved own detector (spec §7.6, plan Tasks 15/16, commit 21bb4e7). Execution order: 15, 8, 16, then 3,4,9.. (3/4 need Pangram credits).
Task 15: review 1 — Approved; latent risk: parrafo_id = implicit rowid, VACUUM renumbers (confirmed by reviewer).
Ruling: treat as Important and fix now with explicit `id INTEGER PRIMARY KEY` on parrafos — no real author bases exist yet, so migration only needs to cover the Task-7-format fixture (old bases: add column via rebuild on open + Recalcular warning) — cost if wrong: one small extra fix round.
Task 15: minor (deferred): old-format base with zero books still warns; training step must surface avisos_apertura (Task 16/12)
Task 15: fix round 1/5 (1 addressed, 0 open — explicit parrafos.id; commit 42732e5); suite 107 passed
Task 15: minor (deferred): VACUUM test not proven RED; rebuild unguarded if libros exists without parrafos; no direct cascade assertion
Task 15: complete (commits 21bb4e7..42732e5, review clean after 1 fix round)
Spec/plan: whole-book analysis added (cc47f07) — affects Tasks 11/12/13.
Author: humanizer proposes only, author chooses (spec §7.8, plan Task 17). Order: 1,2,5,6,7,15,8,16,3,4,9,17,10,11,12,13,14
Task 8: review 1 — Important: "tan de frases cortas" ungrammatical; _pct "0,0 %"/"1,0 %"/half-even rounding; "Solo el 0 %" → "Ningún párrafo"
Ruling: fold in (a) vacuous `A and B or C` assertion (test asserting nothing = Important by rubric) and (b) no thousands separator for 4-digit numbers (RAE; author strict on orthography) — cost if wrong: trivial
Task 8: minor (deferred): test_mediana_por_capa weak; pluralisation edge cases
Task 8: fix round 1/5 (5 addressed, 0 open; commit c28d71c)
Task 8: minor (deferred): inicios_repetidos low tail «empieza tan pocas frases igual que la anterior» stilted; text's own value «menos del 0,1 %» odd
Task 8: complete (commits cc47f07..c28d71c, review clean after 1 fix round)
Author: Windows packaging requested → spec §7.9, plan Task 18 (PyInstaller+Inno Setup via GitHub Actions; data in %APPDATA%; keys via settings screen). Task 14 reduced to manual.
Task 16: review 1 (opus) — Important: explanation can cite absent rasgo / opposite-meaning metric (sign of push not checked)
Ruling: fold Minor 2 (unevaluated → 0 %) and Minor 3 (100 % / lowercase «menos del») into the loop — both misstate the measurement shown to the user, against spec "medición honrada" — cost if wrong: trivial
Task 16: minor (deferred): pushes <1 % dropped silently; joblib unpickle comment; heavy quoted rasgo names; skipped folds not reported
Task 16: fix round 1/5 (3 addressed, 0 open; commit da68eff); suite 179 passed
Task 16: minor (deferred): exact 99.0 % reads «Más del 99 %»; leftover print() in tests
Task 16: complete (commits c28d71c..da68eff, review clean after 1 fix round)
Ruling: Task 3 — build code + mocked tests now; Step 5 (real Pangram run + generar_textos_ia via API) deferred until author has Pangram API credits / keys — cost if wrong: none, step re-run later
Task 3: complete (commits da68eff..77674bf, review clean; Step 5 deferred)
Task 3: minor (deferred): short books warn; filter blocks <400 words; run with python -m; catch anthropic.APIError in generar_textos_ia; exit-1 path via main untested
Context skill written: .claude/skills/detectame-contexto/SKILL.md
Task 4: review 1 — Critical: custom aligner mis-anchors on repeated phrases (window shifted 132 chars, silent); Important: >300-char edit → 5 s; missing tests
Ruling: remove custom aligner; after normalisation, align at TOKEN level (word/punct tokens with char offsets) with SequenceMatcher(autojunk=False) over token lists, map tokens back to chars — robust (longest-match blocks) and ~10x fewer elements — cost if wrong: another round
Task 4: fix round 1/5 (2 addressed, 0 open — token-level alignment; commit 7001382); suite 214 passed
Task 4: minor (deferred): window ending exactly at a deletion in repetitive prose may extend over the deleted sentences (rare); accent-stripped tokens shrink windows; unused param; long docstring
Task 4: complete (commits 73837a6..7001382, review clean after 1 fix round)
Task 9: review 1 (opus) — Important: untrusted text not delimited (prompt injection); short/nested citas mis-placed; bare digit passes via evidencia
Ruling: fold Minor 4 (prompt Spanish/contradictions; use neutral wording «quien escribe»/«el texto», not «la autora») and Minor 5 (move cache_control onto the system block) — user-facing quality and correctness of caching — cost if wrong: trivial
Task 9: minor (deferred): dead except ValueError; newline loss in _depurar_cifras; document Pangram dict keys/evidencia coordinates for Task 11; transform_schema canonical helper
Task 9: fix round 1/5 (5 addressed, 0 open; commit b65345e). Task 9: minor (deferred): tag regex misses '< /tag', fullwidth, zero-width; nested cita tie-break; sentence-initial number weak; prompt polish («escriba quien escriba», «cláusula», «evidencias medidas»). Task 9: complete (commits 7001382..b65345e)
Trial base (scratchpad, not committed): 7 Spanish novels from author's Drive (moderna, 605.646 words). Comparador test: author's novel 2,5 indicios/1000 palabras vs Claude sample 5,1/1000 — weak separation.
FINDING (design): comparador flags BOTH tails at 5 % → ~10 % of human paragraphs per metric by construction; high-side extremes (rich vocabulary, very varied sentences) are not AI signs. Proposed: only AI-ward direction (from ia_control median, or fixed directions without control) and stricter threshold (≤1 %). Pending author decision.
Minor bug: proponer_metadatos accepts EPUB dc:date 0101 → anio=101; reject years <1400 or > current year.
Author approved comparador fix → Task 19 (commit above)
Task 19: complete (commits 7a2d80a..acf6a24, review clean). Novel 2,54→0,70 indicios/1000; short AI sample 5,05→2,53.
Task 19: minor (deferred): direccion_ia tie → «alto» (should fall back to fixed); recomputes SQL per paragraph; longitud_media_frase one-sided with control
Ruling: run 10, 11, 12 before 17 so the author gets a demo sooner (author asked for a demo) — 17 doesn't feed 10–12 except the /api/humanizar route, added later — cost if wrong: small web edit later
Task 10: review 1 — Important: «el menos del 0,1 %» ungrammatical; doubled period with nota_parcial
Ruling: fold Minor 3 (label which detector gives which figure) and Minors 4+6 (categoria from the value rounded as displayed, so «70 %» never reads «mixto») — user-facing consistency — cost if wrong: trivial
Task 10: minor (deferred): pangram.fraccion_ia None unguarded (typed float)
Task 10: fix round 1/5 (4 addressed, 0 open; commit 5e091ff); suite 271
Task 10: minor (deferred): whitespace-only nota_parcial; integer threshold constants; missing propio-side «menos» test; confirm pct and _entero round identically
Task 10: complete (commits acf6a24..5e091ff, review clean after 1 fix round)
Author decision: partial Pangram (some blocks failed) is still shown as second opinion with the note «Pangram analizó N de M bloques» — goes into Task 11 fix round
Task 11: review 1 (opus) — Approved, no Critical/Important. Fix round driven by author decision (partial Pangram as second opinion) + Minor 1 folded (heading misfires on «¡SOCORRO!», «MI», «1984.» — user-visible chapter list)
Task 11: minor (deferred): non-API exception in a worker fails whole book; Dependencias.pangram typing; progreso late in completo; prices into config; budget underestimates system prompt tokens
Task 11: fix round 1/5 (2 addressed; new Important: sleep-based ordering in test_pangram_falla_en_todos_y_deja_de_llamarlo; commit 09f76ec)
Task 11: fix round 2/5 (1 addressed; commit a5e4afa); test_analisis 24/24 ×5
Task 11: parked — fake-Pangram timeouts (BrokenBarrierError) could be swallowed as "Pangram failed" — Ruling: real but test-hygiene only, suite deterministic and fast; record timeouts in a list and assert empty in final cleanup — cost if wrong: a hidden 5 s stall in CI
Task 11: minor (deferred): assert inside fake stripped by -O
Task 11: complete (commits 5e091ff..a5e4afa, 2 fix rounds, 1 parked)
Task 12: review 1 (opus) — Important: no Origin/Host check (CSRF + DNS rebinding); author edits lost on re-render; no upload/body size cap
Ruling: fold (a) spec §7.7 book summary (capítulos más sospechosos, rasgos más frecuentes) — spec requirement missing; (b) Windows reserved filenames + >255-byte names (target is Windows); (c) Spanish copy fixes (lowercase after colon, consistent layer names, «Lectura de Claude» wording, «Se salta» not as bullet, rasgo names with «» instead of "" in rasgos.yaml); (d) focus ring on file labels — cost if wrong: a larger fix round
Task 12: minor (deferred): async handlers doing sync parsing; tasks kept forever / no concurrency cap; raw English exception text in task error; resumed-task 404 silently cleared; PDF tooltip on disabled button
Task 12: fix round 1/5 (7 addressed, 0 open; commit 6241991); suite 408
Task 12: minor (deferred → Task 18): Host allowlist depends on DETECTAME_PUERTO; build from actual server port or launcher must set it; non-numeric value crashes. proponer on event loop; stale «Ver en el texto» in edited chapters; chunked JSON body size
Task 12: complete (commits a5e4afa..6241991, review clean after 1 fix round)
Task 13: review 1 — Important: chapter «Pruebas» column disagrees with page and sections; «Opinión del modelo: no encaja en ningún rasgo de la lista» unnatural + repeated (also in app.js)
Ruling: fold Minor 3 (5000-char title crash → truncate), 4 (missing glyphs replaced visibly), 5 («Fuente: respaldo» wording, in vista FUENTES), 6 (section intro wording), 7 (409 test) — user-facing or crash — cost if wrong: trivial
Task 13: minor (deferred): page-break heuristic may leave dangling headings
Task 13: fix round 1/5 (6 addressed; commit eee639e); suite 425
Task 13: minor (deferred): «2 (2 sin confirmar)» → «2, sin confirmar» when all unconfirmed; page h4/chapter lists use full titles; new test duplicates vista logic
Task 13: complete (commits 6241991..eee639e, review clean after 1 fix round)
Ruling (Task 17): dictionary from PyPI package pyspellchecker (Spanish list) instead of committing a Hunspell file — network to LibreOffice hosts likely blocked; PyPI allowed — cost if wrong: smaller word list → more false «trampa» rejections; mitigated by allowing words present in the original and in the author's base
Ruling: accept wordfreq==3.1.1 over pyspellchecker (22 % of real novel words missing in pyspellchecker) — cost: 56 MB in installer; accent slips like «habia» accepted → reviewer to judge
Task 17: review 1 (opus) — Needs fixes. Important:
 1. Accent slips pass trampas (wordfreq accepts «dia», «esplendido», «habia»). Fix: reject a word whose accent-stripped form equals an accented word of the original/context but is spelt differently; vendor only wordfreq's large_es.msgpack.gz (1,6 MB, CC-BY-SA) with a licence file instead of the 56 MB package.
 2. No-detector cifras filter: too strict (whole-paragraph metric evidences reject every alternative), trivial when the fragment was never an evidence or base too small. Fix: differential before/after on the unit; say plainly when the figures can't show an improvement.
 3. Prompts vs surrealist style: writer «ni palabras inventadas» must keep the author's coinages/absurdities; judge needs a neutral line that deliberate absurdities/irony/inventions are correct.
 4. «Deshacer» silently discards typing done after «Aplicar» (app.js:605-611): warn+confirm or undo only when the applied text is still verbatim.
 Minors: mid-sentence capitals bypass dictionary (require proper nouns in original/context/own vocabulary; reject NFKC≠NFC); normalise alternative to NFC before applying; exclude voice samples overlapping the fragment; stale context after edits / indexOf first occurrence; cost «hasta X céntimos»; SIN_DETECTOR copy; packaging needs vendored file; no committed browser test for apply+undo. Also: one live API smoke test before the author uses it.

---
## Cierre en Antigravity (2026-11-29)
- Rama previa de la sesión anterior respaldada intacta en `origin/respaldo-sesion-anterior` (`6198aea`).
- Task 17 (Humanizador): implementado con diccionario real expandido de LibreOffice Hunspell `es_ES` (660.186 formas en `detectame/datos/es_ES.dic.txt` + `LICENCIA-diccionario.txt`, sin `wordfreq`), filtros de trampas (homoglifos latinos/no latinos, NFD, signos, diccionario), cifras (con y sin detector propio) y juez independiente en paralelo; integración web con tarjetas, aplicar/editar/deshacer y reanálisis de bloque; corrección Windows en `nombre_seguro` (`MAX_RUTA_WINDOWS = 240`, reservados tras recorte). Revisado y aprobado (commit `e41e9e6`).
- Task 13 (Informe PDF): implementado con `fpdf2` y fuentes `DejaVuSans` (`detectame/fuentes/`), tabla de capítulos, pruebas agrupadas, foto fija de `palabras_por_capa` al analizar, reconstrucción desde datos crudos reutilizando `vista.py`, `pct()`/`num()`, dedup en modo rápido, tope `MAX_MARCAS_PDF` y HTTP `500` ante fallos inesperados. Revisado y aprobado (commits `dd916c7`, `3aaa0dd`).
- Tasks 14 y 18 (Manual, Configuración, Salir e Instalador Windows): `detectame/rutas.py`, `detectame/config.py` (`config.env` + `guardar_claves`), `detectame/__main__.py` (sin consola, instancia única por `/api/salud`), `GET/POST /api/configuracion` sin fugas de claves, `POST /api/salir`, pestaña Configuración y botón «Salir» en la web, `empaquetado/` (PyInstaller + Inno Setup + icono), `.github/workflows/windows.yml` con prueba de humo, `README.md` y `docs/manual/instalar.md`. Revisado y aprobado (commit `3e7f28f`).
- Pulido y auditoría en vivo (commits `3aaa0dd`, `bd1f75b`): optimizado `recolocar` en `detectame/pangram_cliente.py` (de ~2 s a 0,06–0,09 s en Windows), resueltos los 4 fallos menores aplazados (EPUB raros, frase de «inicios repetidos», `recalcular` ante errores raros, etiqueta `en_un_mundo_donde`), auditoría E2E en navegador real sobre todas las pestañas (0 errores de consola, 0 errores 4xx/5xx) y sincronización de Resumen/Veredicto tras aplicar una alternativa. Suite completa: **493 passed, 0 failed**.
