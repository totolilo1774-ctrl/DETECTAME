# 04 — Accessibility audit (WCAG 2.2 AA)

Scope: `detectame/static/` (index.html, resultados.html, app.js, comun.js, resultados.js, tema.js, estilo.css) and the pywebview window setup in `detectame/__main__.py`. Branch `construccion`, HEAD `4e8b9d1`, audited 2026-11-30.

## Summary

- Critical: 1
- Serious: 6
- Moderate: 6
- Minor: 7
- Tools and methods: code reading; a live throwaway instance (port 8795, empty temp data dir) driven in a Chromium browser pane. I ran: computed-contrast script over every theme token pair (claro, oscuro, papel, contraste), Tab/Enter keyboard walk-through, `document.activeElement` tracing, reflow at 320 / 450 / 640 CSS px, and BroadcastChannel sync between two tabs (main + `/resultados`). I did not run axe-core, NVDA or Narrator. Findings that depend on screen-reader output are tagged **manual** and are not verified.
- Test limitation: with an empty reference base the quick analysis produced no underlines. To test them I injected two synthetic marks and one paragraph group into the live report (`S.informes.corrector`) and re-rendered with the app's own `pintarResultado()`. The DOM it built is the production DOM.

## Scorecard

| Criterion | Status | Notes |
|---|---|---|
| Keyboard navigation | Partial | Everything can be reached. Focus is lost after analysis finishes, after Cancel, at the end of the list and when the results window re-renders. Tabs have no roving tabindex. Global single-key j/k shortcuts. |
| Screen reader support | Partial | Good labels and `lang`. Underlines are `role=button`, but their intensity and type are not exposed. Choosing a fragment produces no announcement. Tab semantics are incomplete. |
| Color contrast | Partial | All text pairs pass 4.5:1 in all 5 themes (lowest 5.11:1). Underline vs its own highlight passes 3:1 (lowest 3.71:1). Field borders and the editable-text focus ring are 1.33–1.54:1 (fail). |
| Forms and errors | Pass (with gaps) | Every field has a visible label. Errors live in `role=alert` or `aria-live` regions, but none is tied to its field. |
| Content structure | Pass (with gaps) | `lang="es"` on both pages, one h1 each, landmarks. The results window skips from h1 to h3. |
| Zoom / resize | **Fail** | The desktop window blocks every zoom gesture and the app has no text-size control. The tab strip overflows at 450 px or less. |

---

## Critical

### C1. Text cannot be enlarged in the desktop window (zoom blocked, no in-app text size)
- **WCAG SC:** 1.4.4 Resize Text (AA)
- **Location:** `detectame/__main__.py:258-260`, `:318`, `:156-159` (`webview.create_window(...)` with no `zoomable=True`). pywebview behaviour: `.venv/Lib/site-packages/webview/js/customize.js:96-110` cancels Ctrl+wheel and pinch when `zoomable` is False (the default). `.venv/Lib/site-packages/webview/platforms/edgechromium.py:286` sets `AreBrowserAcceleratorKeysEnabled = debug`, which in WebView2 also turns off Ctrl+Plus, Ctrl+Minus and Ctrl+0. `estilo.css:128` fixes `html { font-size: 16px }`, and nothing in Configuración changes text size.
- **Description:** In the packaged app a user cannot zoom with Ctrl+wheel, Ctrl+Plus/Minus or pinch, and no setting enlarges text. The intended users are writers, possibly older, who read whole chapters in this window, so this is the main barrier in the product.
- **User impact:** Low-vision users and anyone who needs text larger than about 15–17 px. Windows "Text size" (Accessibility settings) is not reliably passed on to WebView2 content (**manual**: check on Windows 11 that Settings > Accessibility > Text size at 200% has no effect in the Detectame window).
- **How to reproduce:** Launch the installed app (not the browser), press Ctrl+Plus and Ctrl+wheel. Nothing happens. In code: `grep zoomable detectame/__main__.py` returns nothing.
- **Fix:**
  1. Pass `zoomable=True` to all three `create_window` calls. Ctrl+wheel and pinch then work.
  2. Because the accelerator keys stay disabled, add an in-app "Tamaño del texto" control in Configuración → Apariencia (radio buttons 100/125/150/200 %). It sets `document.documentElement.style.fontSize` and is stored next to `detectame-tema` in `tema.js`, so the results window follows through the existing `storage` event. Also replace `html { font-size: 16px }` with `html { font-size: 100% }` and the `body` `15px` with `0.9375rem` so the scale applies everywhere.
  3. Optionally map Ctrl+Plus / Ctrl+Minus / Ctrl+0 to that control in `app.js` and `resultados.js`.
  4. Once this ships, fix S6, because at 200 % the main window (min 900 px wide) is about 450 CSS px wide.

---

## Serious

### S1. Underline intensity and type are not exposed to assistive technology, and on screen they are told apart only by colour
- **WCAG SC:** 1.3.1 Info and Relationships (A); 1.4.1 Use of Color (A)
- **Location:** `app.js:334-337` (`el("mark", { class: \`m i${m.intensidad} ${m.estilo}\`, tabindex: "0", role: "button", title: ... })`); `estilo.css:248-250`; legend `index.html:84-90`.
- **Description:** Each underline is announced as a button whose name is the underlined sentence. Its intensity (intensa / clara / leve) and its type (hallazgo vs cifras) are in CSS classes only. The `title` is set only for "Solo Claude" and "Cifras fuera de lo normal". On screen, "clara" and "leve" are both 2 px solid lines that differ only in hue (claro: `#b4530a` vs `#9a6a00` on near-identical pale backgrounds). Only "intensa" is thicker (3 px). `role=button` also hides the `<mark>` semantics.
- **User impact:** Screen-reader users (NVDA/JAWS/Narrator with Edge/WebView2) hear "No se trata solo de…, botón" with no way to tell a strong signal from a weak one. Users with colour-vision deficiency cannot tell leve from clara.
- **How to reproduce:** Live: after rendering, `document.querySelector('#texto mark.m').outerHTML` gives `<mark class="m i3 solido" data-marca="0" tabindex="0" role="button">…`, with no label or description. **Manual:** NVDA + WebView2: Tab to an underline and confirm no intensity is spoken.
- **Fix:** Give each mark a description, for example `aria-describedby` pointing to a hidden span, or `aria-roledescription="subrayado"` plus a visually hidden suffix: `el("span", {class:"solo-lector"}, " (señal intensa)")`. Keep the name as the text. Add a second non-colour cue per level, such as thickness 1 / 2 / 3 px or wavy for leve, and show it in the legend.

### S2. Analysis completion is not announced and focus is dropped to `<body>`
- **WCAG SC:** 4.1.3 Status Messages (AA); 2.4.3 Focus Order (A)
- **Location:** `app.js:59-67` (`pintarAnalisis` hides `#entrada`, which contains the focused button), `app.js:128-145`, `app.js:172-180`; `index.html:55-58`.
- **Description:** Pressing «Analizar» hides `#entrada` while the button still has focus. When the result arrives, `#progreso` is hidden and `#resultado` shown, but nothing is announced and focus is not placed anywhere. The progress text is set before its container is un-hidden (`app.js:140-142`), so the first update may not be announced either.
- **User impact:** Screen-reader users do not learn that the analysis finished. Keyboard users have to Tab from the top of the page again.
- **How to reproduce:** Live: focus `#boton-analizar`, click it, then after completion `document.activeElement` is `BODY`. Verified.
- **Fix:** Keep a permanent, always-rendered polite live region (for example `<p id="anuncio" class="solo-lector" aria-live="polite">` directly in `<main>`). On completion write «Análisis terminado: N fragmentos señalados» there and move focus to `#veredicto` (add `tabindex="-1"`) or to the first toolbar button. Do the same on error, focusing the textarea and pointing to the error (see M5).

### S3. Choosing an underline (or Siguiente/Anterior) gives no feedback to screen readers, and when the results window is open the explanation is in a different window
- **WCAG SC:** 4.1.3 Status Messages (AA); 2.4.3 Focus Order (A)
- **Location:** `app.js:342-358` (`seleccionar` with `desplazar=false` for clicks and Enter, `app.js:1427-1433`); `app.js:597` focuses `#fragmento`, which is `display:none` under `.con-resultados` (`estilo.css:296`).
- **Description:** Enter on an underline rewrites `#fragmento-cuerpo`, but focus stays on the mark and the panel is not a live region. When «Ver resultados» is open, the side column is hidden and the explanation exists only in the other window. Nothing tells the user to switch windows (Alt+Tab).
- **User impact:** A blind user who presses Enter on an underline gets silence. At 200 % (single-column layout, `estilo.css:382-386`) the panel is below the whole chapter, so sighted low-vision users also don't see it change.
- **How to reproduce:** Live: focus `mark[data-marca="0"]`, press Enter. `activeElement` stays the mark and `#fragmento` has no `aria-live`. Verified. With the results tab open, `getComputedStyle(.lateral).display === "none"`. Verified.
- **Fix:** After a keyboard activation, move focus to `#fragmento` (it already has `tabindex="-1"`) and give it a visible focus style (see m3). Alternatively announce «Explicación del fragmento actualizada» in the live region from S2. When `R.abierta` is true, announce «La explicación está en la ventana Resultados (Alt+Tab)», or keep a compact explanation in the main window.

### S4. The results window loses keyboard focus every time the main window republishes state
- **WCAG SC:** 2.4.3 Focus Order (A)
- **Location:** `resultados.js:164-173` (`recibirEstado` → `pintarTodo` rebuilds the list, `resultados.js:76-100`); triggered by `publicarEstado()` from `app.js:214`, `:1234` etc. (each `pintarResultado`, key save, applied alternative).
- **Description:** The whole list and fragment panel are rebuilt with `replaceChildren`, which destroys the focused button.
- **User impact:** Keyboard and screen-reader users working in «Resultados», especially after «Aplicar» in the humanizer, are thrown back to the top of the document.
- **How to reproduce:** Live: in `/resultados`, focus the first list button. In the main tab run `publicarEstado()`. The results tab's `activeElement` becomes `BODY`. Verified.
- **Fix:** Before re-rendering, remember the focused item (`dataset.tipo/id`, or the id of the focused control). Afterwards restore focus to the same item, or to `#fragmento`. Skip the rebuild when `generacion` is unchanged.

### S5. Text-field borders and the editable-text focus ring are below 3:1
- **WCAG SC:** 1.4.11 Non-text Contrast (AA)
- **Location:** `estilo.css:180-183` (`border: 1px solid var(--borde)` on textarea/input/select); `estilo.css:230` (`.texto[contenteditable="true"]:focus { outline: 2px solid var(--borde); }`, which overrides the global `:focus-visible` rule at `:135` by specificity).
- **Description:** Measured `--borde` vs `--superficie` / `--fondo`: claro 1.43 / 1.33, oscuro 1.41 / 1.54, papel 1.48 / 1.37 (alto contraste passes at 19.7). Field backgrounds (`--superficie`) against the page (`--fondo`) are about 1.08:1, so the border is the only cue. The editable chapter text, the place users spend most time, shows a 1.4:1 focus ring.
- **User impact:** Low-vision users cannot find the text boxes (Texto, keys, IA paste) or tell that the chapter text has focus.
- **How to reproduce:** Live contrast script over the CSS variables (values above). DevTools: focus `#texto` and computed `outline-color` equals `--borde`.
- **Fix:** Add a token such as `--borde-campo` with at least 3:1 against `--superficie` (claro ≈ `#8a7f6d`, papel ≈ `#8c7a55`, oscuro ≈ `#7d7466`) and use it for form controls. Delete `estilo.css:230`, or change it to `outline: 3px solid var(--foco)`.

### S6. Tab strip does not reflow at 450 CSS px or less (≈ 200 % zoom of the 900 px minimum window)
- **WCAG SC:** 1.4.10 Reflow (AA)
- **Location:** `estilo.css:152` (`.pestanas { display: flex; }` without `flex-wrap`); `estilo.css:388-393`.
- **Description:** At 450 px the nav measures 457 px and «Configuración» sits partly off-screen with horizontal scrolling. At 320 px both «Alimentar» and «Configuración» overflow (scrollWidth 457).
- **How to reproduce:** Live: viewport 450×300 and 320×640, then compare `document.documentElement.scrollWidth` with `clientWidth`. Verified.
- **Fix:** `.pestanas { flex-wrap: wrap; }` (and `row-gap`). At narrow widths, let `.cabecera` wrap with the tablist on its own row (`flex-basis: 100%`).

---

## Moderate

### M1. Tab widget semantics are incomplete
- **WCAG SC:** 4.1.2 Name, Role, Value (A); 1.3.1 (A)
- **Location:** `index.html:13-19`, panels at `:26`, `:113`, `:120`, `:254`; keyboard handler `app.js:1398-1405`.
- **Description:** Tabs have no `aria-controls`. Panels have no `role="tabpanel"` or `aria-labelledby`. All five tabs have `tabindex=0` (verified live), so Tab walks through every tab instead of entering and leaving the tablist once. Home and End are not supported. Corrector and Juez share one panel, `#vista-analisis`. `role="tablist"` on `<nav>` also removes the navigation landmark (acceptable).
- **How to reproduce:** Live: `[...document.querySelectorAll('[role=tab]')].map(t=>t.tabIndex)` gives `[0,0,0,0,0]`. **Manual:** NVDA should announce "pestaña 2 de 5"; check that panel content is reached with Tab after the tab.
- **Fix:** Roving tabindex (`tabindex="0"` on the selected tab, `-1` on the others, updated in `mostrarVista`). Add `aria-controls` for each tab (`tab-juez` → `vista-analisis`), `role="tabpanel"` with `aria-labelledby` on each panel (update `aria-labelledby` on `#vista-analisis` to the active tab), and Home/End in the keydown handler.

### M2. Single-character shortcuts j / k cannot be turned off or remapped
- **WCAG SC:** 2.1.4 Character Key Shortcuts (A)
- **Location:** `app.js:1436-1441`, `resultados.js:228-232`.
- **Description:** These shortcuts are active on the whole document whenever focus is not in a field. In Juez mode the text is not editable, so they fire anywhere. Speech-input users (Windows Voice Access, Dragon) dictating words that contain j or k can move the selection by accident.
- **Fix:** Make them active only while focus is inside `#texto`, the results list or the fragment panel. Alternatively require a modifier (Alt+J / Alt+K), or add a switch in Configuración to turn them off.

### M3. The margin percentage buttons have a context-free name and toggle semantics
- **WCAG SC:** 2.4.6 Headings and Labels (AA); 4.1.2 (A)
- **Location:** `app.js:300-303`.
- **Description:** The name is just «90 %». The meaning is in `title` (exposed as a description only, never shown to keyboard users). `aria-pressed` makes it a toggle ("pulsado"), though it really means "this one is selected".
- **Fix:** `aria-label="Detector propio: 90 % de IA en este grupo de párrafos"`. Replace `aria-pressed` with `aria-current="true"` on the selected one, or keep `aria-pressed` and add that wording to the label.

### M4. Focus lost when controls disappear or become disabled
- **WCAG SC:** 2.4.3 Focus Order (A)
- **Location:** Cancel in the confirm box `app.js:1415`. «Siguiente →» / «← Anterior» disabling at the ends, `app.js:577-581` and `resultados.js:135-136` (live: in the results window, after the last «Siguiente», `activeElement` is `BODY`. Verified). Book table rebuild after Editar/Guardar/Quitar, `app.js:995-1064`. Salir, `app.js:1302-1313` (all header buttons disabled).
- **Fix:** After Cancel, focus `#boton-analizar`. Do not disable the focused nav button. Use `aria-disabled="true"` with a guard in the handler, or move focus to `#fragmento`. After table rebuilds, focus the row's title cell or the next row's «Editar». After Salir, focus the `#vista-cerrado` heading (`tabindex="-1"`).

### M5. Error and status messages are not linked to their fields
- **WCAG SC:** 3.3.1 Error Identification (A); 1.3.1 (A)
- **Location:** `#error-entrada` (`index.html:52`) vs `#texto-entrada`. «Pega primero…» / «Elige qué IA…» in `#estado-pegar-ia` (`app.js:1155-1159`). `#mensaje-claves` for the key fields. `#sin-clave` explaining the disabled «Completo» radio (`index.html:40-41`). Book-row edit errors (`app.js:1044-1049`).
- **Description:** Messages are visible and announced (`role=alert` / `aria-live`), which is good. But the field has no `aria-invalid` and no `aria-describedby`, so a user who returns to the field later does not hear what is wrong.
- **Fix:** On error, set `aria-invalid="true"` and `aria-describedby` to the message id on the field, and clear both when fixed. Add `aria-describedby="sin-clave"` to the «Completo» radio.

### M6. No way to skip past hundreds of underlines to the verdict or explanation panel
- **WCAG SC:** 2.4.1 Bypass Blocks (A) is met through landmarks (`<header>`, `<main>`, `<aside>`, `<nav>`); this is a recommendation, not a violation
- **Location:** `app.js:335` (every mark `tabindex="0"`), `index.html:81-107`.
- **Description:** In a full book every underline is a tab stop (live: Tab goes text → «90 %» → each mark…). Sighted keyboard users have no shortcut to «Veredicto» / «Fragmento».
- **Fix:** Add a visible-on-focus skip link at the start of `#resultado` ("Ir al veredicto y a la explicación"). Consider one tab stop for the text with arrow-key or j/k navigation between marks (roving tabindex), since «Siguiente sospechoso» already exists.

---

## Minor

### m1. Underlines inside the editable text are `role=button` (**manual**)
- **WCAG SC:** 4.1.2 (A)
- **Location:** `app.js:316` (contenteditable) and `app.js:335` (nested `role=button tabindex=0`).
- **Description:** Mouse editing works (verified: clicking in a mark and typing edits it, `S.sucio=true`). When a mark itself has keyboard focus, Space and Enter select it instead of typing (by design, `app.js:1431-1434`). Buttons nested in an editing host often make screen readers say "botón" on every caret move, or switch NVDA out of focus mode.
- **How to test:** NVDA + Edge/WebView2 and Narrator: caret through a paragraph with marks in Corrector mode and listen for spurious "botón" announcements and focus-mode switches.
- **Fix:** If it is noisy, use `role="mark"` (ARIA 1.3) or no role on marks while the text is editable, and offer selection through «Siguiente sospechoso» or an Alt+Enter shortcut.

### m2. Progress line may repeat every 700 ms (**manual**)
- **WCAG SC:** 4.1.3 (AA), and annoyance
- **Location:** `app.js:162-170` writes `textContent` on every poll even when unchanged; `#progreso-texto` is `aria-live="polite"`. The same applies to `#texto-recalcular` (`app.js:1085`).
- **Fix:** Write only when the string changes (`if (n.textContent !== s) n.textContent = s;`). Announce at most every block or every 10 %.

### m3. Programmatic focus targets have no focus style
- **WCAG SC:** 2.4.7 Focus Visible (AA), as best practice since the targets are not operable
- **Location:** `estilo.css:265` (`.fragmento:focus { outline: none; }`); rasgo cards `tabindex="-1"` (`app.js:1339`, `:1349`).
- **Fix:** `.fragmento:focus-visible, .caja.rasgo:focus { outline: 3px solid var(--foco); outline-offset: 2px; }`.

### m4. Selected underline and focused underline look the same
- **WCAG SC:** 1.4.11 / 2.4.7 (state distinction)
- **Location:** `estilo.css:135` vs `:253`: `--foco` and `--activa` are the same colour in every theme (for example `#7fb0ff` / `#7fb0ff`).
- **Fix:** Draw the selected state differently, such as a thicker bottom border, inset box-shadow or `--activa` in a different hue.

### m5. Smooth scrolling ignores `prefers-reduced-motion`
- **WCAG SC:** 2.3.3 Animation from Interactions (AAA): recommendation only
- **Location:** `app.js:356`, `resultados.js:143` (`behavior: "smooth"`).
- **Fix:** `const suave = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";`.

### m6. Results window: heading levels skip, and the reason text is truncated with only a `title`
- **WCAG SC:** 1.3.1 (A), best practice; 1.4.10/1.4.13, best practice
- **Location:** `resultados.html:12-41` (h1 «Resultados» then h3s); `estilo.css:319` (`.motivo { white-space: nowrap; text-overflow: ellipsis }`) with `title` at `resultados.js:94`.
- **Fix:** Use h2 for the boxes in `resultados.html` (and `nodosResumen` / `nodosPruebas` headings one level up there). Let `.motivo` wrap (`white-space: normal`), or clamp to 2 lines and show the full reason in the fragment panel.

### m7. Smaller items
- `<title>` stays «Detectame» on every tab (2.4.2 passes). Consider «Corrector · Detectame» etc. (`app.js:42-57`).
- In-page index in Rasgos de IA uses `<button class="enlace">` for jumps (`app.js:1358-1366`). `<a href="#rasgo-x">` would expose link semantics. Focus handling there is good.
- `#vista-cerrado` is a live region that starts hidden (`index.html:302`). Announcements from regions revealed and filled in the same tick are unreliable. Move focus to its heading instead (see M4).
- Disabled buttons rely on `opacity: .5` only (`estilo.css:175`). This is allowed for inactive controls, but «Completo» disabled without a key is clearer when the reason (`#sin-clave`) is described (see M5).

---

## Positive observations

- `lang="es"` on both documents, and on the analysed text container (`index.html:2`, `:83`; `resultados.html:2`).
- Text contrast is excellent in all five themes: body text 10.6–21:1, muted text (`--tenue`) at least 5.11:1, and text on every highlight at least 7:1. The underline colours reach at least 3.71:1 against their own highlight. The high-contrast theme passes everything, including borders (19.7:1).
- The theme choice applies before first paint and syncs both windows (`tema.js`). Swatches are `aria-hidden` with text labels, and the radio group has a legend.
- A global `:focus-visible` ring of 3 px with at least 5.3:1 against the background in every theme, and visible focus for the hidden file inputs through `label:has(+ .oculto-visual:focus-visible)` (`estilo.css:135-141`).
- Real `<button>`s throughout, `type="button"` everywhere, labelled table inputs (`aria-label`), `scope="col"` headers, a `solo-lector` «Acciones» header, and an «Incluir <archivo>» checkbox label.
- Drag-and-drop has keyboard and click alternatives («Elegir archivos», «Elegir carpeta»), which meets 2.5.7.
- The «Completo» confirmation moves focus to «Confirmar y analizar». Errors use `role="alert"`. Many status lines use `aria-live="polite"`. The verdict percentage has a hidden «de IA» suffix for screen readers.
- No author text goes through `innerHTML`, so assistive technology receives clean text nodes.
- Underlines are keyboard-reachable and activate with Enter and Space (verified).

## Recommendations

1. Fix C1 first: `zoomable=True` and a text-size setting. Then re-test S6 at 200 % in the real window.
2. Add one shared announcer (`aria-live="polite"`, always in the DOM) in each window. Route completion, selection and "explanation is in the other window" messages through it (S2, S3, m2).
3. Add a focus-restoration helper used by every `vaciar()` of a container that may hold focus (S4, M4).
4. CI: run `@axe-core/playwright` against `/` and `/resultados` with a fixture report containing marks, in all five `data-tema` values. Add a contrast unit test over the CSS tokens (the script used here can be adapted) with thresholds of 4.5 for text tokens and 3 for `--borde-campo`, `--foco` and the `--iN-trazo` tokens.
5. Manual pass with NVDA + the packaged WebView2 window and with Narrator. Check m1, m2, S1 and the tab announcements in M1.
