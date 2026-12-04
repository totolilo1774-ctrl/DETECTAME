# Security audit: Detectame

- **Scope:** branch `construccion`, HEAD `4e8b9d1`. Read-only review of `detectame/`, `empaquetado/`, `.github/workflows/windows.yml`, `requirements.txt`. `corpus/` was not read.
- **Threat model:** the product will be sold to writers. Untrusted inputs: (1) any web page open in the user's normal browser while Detectame is running; (2) manuscripts and files that other people send to the user, which matters most in "juez" mode; (3) other processes or users on the same PC; (4) the build and distribution chain.
- **Dynamic checks:** run against a throwaway instance (`DETECTAME_DATOS`=temp dir, port 8796, cwd outside the repo). The instance was stopped with `/api/salir` and the temp data deleted afterwards. The app on 8765 and `%APPDATA%\Detectame` were not touched.

## Summary

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 6 |
| Low | 7 |
| Info | 3 |

No remotely exploitable data breach was found. The web-facing defences (Host allowlist, Origin and Sec-Fetch-Site check on writes, loopback bind, no `innerHTML`) hold up. The real risks are elsewhere:
- crafted input files (a decompression bomb, confirmed);
- prompt injection steering the verdict;
- clickjacking;
- release integrity: an unsigned installer from a CI pipeline with a broad write token.

---

## Medium

### M1. Decompression bomb in EPUB/DOCX parsing kills the app (confirmed)
- **Location:** `detectame/textos.py:154-206` (`z.read(...)` at 162, 173, 197 with no size cap), `textos.py:56-60` (python-docx loads parts whole). Reached from `web.py:446-455` (`/api/leer`), `web.py:660-690` (`/api/alimentar`), `web.py:657-658` (`/api/proponer`) and `referencia.py:143,329` (recalculation).
- **Description:** the 100 MB limit (`LIMITE_ARCHIVO`) applies to the compressed upload. Nothing limits the decompressed size of each zip member. The text limit (`LIMITE_CARACTERES`, 5 M chars) is checked only after the whole book has been inflated, decoded and HTML-parsed.
- **Proof:** a 204 KB EPUB with one 200 MB chapter, POSTed to `/api/leer` on the throwaway instance, raised server memory from 199 MB to 600 MB. The request ended with 413 only after the full parse. The ratio is about 1000:1, so a 2-5 MB file reaches several GB and the 100 MB cap allows about 100 GB. The result is an out-of-memory crash of the whole app, including any analysis in progress.
- **Scenario:** a contest entrant or client sends the "juez" user a booby-trapped `.epub`. Each time the user opens it, Detectame dies. If it was fed into the base, every "Recalcular" crashes it again.
- **Fix:** check `ZipInfo.file_size` and the total uncompressed size before reading, and read members in a stream with a hard cap:
  ```python
  MAX_MIEMBRO = 50 * 1024 * 1024; MAX_TOTAL = 200 * 1024 * 1024
  infos = z.infolist()
  if sum(i.file_size for i in infos) > MAX_TOTAL or any(i.file_size > MAX_MIEMBRO for i in infos):
      raise ValueError("El EPUB descomprimido es demasiado grande.")
  def leer_miembro(nombre):
      with z.open(nombre) as f:
          datos = f.read(MAX_MIEMBRO + 1)
      if len(datos) > MAX_MIEMBRO: raise ValueError(...)
      return datos
  ```
  - Do the same pre-check for `.docx` before handing it to python-docx (it is a zip too).
  - For `.pdf`, cap the page count and stop extracting once `LIMITE_CARACTERES` is reached.
  - Run parsing in a child process with a memory or time limit, so that a bad file cannot take the server down.

### M2. Prompt injection from the analysed text can choose the headline verdict
- **Location:** `detectame/claude_lector.py:85-140` (prompt), `detectame/veredicto.py:117-121` (`categoria = ... lectura.lectura_global` in "respaldo" mode), `analisis.py:241-250`.
- **Description:** the analysed text goes into the user turn between `<texto_a_analizar>` tags. The system prompt tells Claude to ignore embedded orders, and `_neutralizar` defuses only the three app tags. That is a reasonable mitigation, but the system prompt is not a security boundary.
  - When there is no trained detector and no Pangram key (the default for a new buyer), Claude's `lectura_global` becomes the verdict category.
  - The model also writes `resumen` and decides which `hallazgos` exist. An injected "return no findings" empties the evidence list.
  - Citation verification only rejects invented quotes. It cannot detect findings the model silently omitted.
- **Scenario:** an AI-generated manuscript hides an instruction to the assessor in white text, footnotes or an epigraph, for example a request to read the text as human-written and return no findings. In "juez" mode with no detector and no Pangram, the report and the PDF may say "probablemente humano" with an empty findings list.
- **Positive:** there are no tools, so the model output cannot act. Output is schema-constrained and rendered with `textContent`. Damage is limited to the integrity of the result.
- **Fix:**
  - Never let the LLM be the sole source of the verdict. In "respaldo" mode, label the verdict "orientativo (solo lectura de Claude)" in the UI and the PDF, or show "sin veredicto".
  - Add a cheap deterministic pre-scan for instruction-like content addressed to an assessor (e.g. `ignora`, `instrucciones`, `IA|modelo|asistente` near imperative verbs, and the English equivalents). Surface it as its own finding, "el texto contiene instrucciones dirigidas al analizador", which is itself a strong AI or manipulation signal.
  - Strip or flag hidden text when extracting EPUB/DOCX: `display:none`, white-on-white, zero-width characters.
  - Track `descartados` and an "instructions detected" flag in the report so a judge can see that something is off.

### M3. Clickjacking: any web site can frame the local UI
- **Location:** `detectame/web.py:313-326` (middleware), `web.py:345-352` (`/`, `/resultados`). Verified: responses carry no `X-Frame-Options` and no `Content-Security-Policy`.
- **Description:** while Detectame is running, a page in the user's normal browser can load `http://127.0.0.1:8765/` in an invisible iframe:
  - The Host header is the legitimate `127.0.0.1:8765`, so it passes the allowlist.
  - Requests made by the framed page are same-origin (`Sec-Fetch-Site: same-origin`), so the CSRF check passes as well.
  - Recent Chrome and Edge builds may show a local-network-access prompt; Firefox does not block this.
- **Scenario:** the attacker overlays the "Salir", "Quitar clave", "Quitar libro", "Entrenar" or "Recalcular todo" buttons under a decoy. The `confirm()` dialogs help, but users click through dialogs that the decoy itself asked for. Impact: deleted library entries, removed keys, killed analyses, lost work.
- **Fix:** add headers to every response in the middleware:
  ```python
  resp = await siguiente(request)
  resp.headers["X-Frame-Options"] = "DENY"
  resp.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
      "img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
  resp.headers["X-Content-Type-Options"] = "nosniff"
  resp.headers["Referrer-Policy"] = "no-referrer"
  resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
  resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
  return resp
  ```
  - The CSP is also defence in depth against any future XSS. Today's code uses only `textContent`.
  - `frame-ancestors 'none'` does not affect the WebView2 window, which loads the page as a top-level document.

### M4. No per-session secret: any local process or other Windows user has full API control
- **Location:** `detectame/web.py:313-326`, `web.py:406-436` (`POST /api/configuracion`), `web.py:438-441` (`/api/salir`), `__main__.py:48-58, 342-346`.
- **Description:** the Origin check stops browsers but not non-browser clients, which send no Origin header. Verified on the throwaway instance: `curl -X POST /api/configuracion -d '{"pangram":"zz-test"}'` without Origin was accepted and written to `config.env`. Three cases follow:
  - **Shared PC, RDS or terminal server:** 127.0.0.1 is shared by every logged-on user. Another user can list the library (`GET /api/libros`), delete books, swap the Anthropic key for their own, or shut the app down. A swapped key silently routes the victim's manuscripts to the attacker's API account.
  - **Port squatting:** `_salud_activa` trusts any server on 8765 that answers `{"ok": true}`. A process that starts first can serve a look-alike page, and the window opens it, so the user pastes the API key into it.
  - The request body has no streaming limit when the client sends no `Content-Length` (chunked); see L5.
- **Fix:**
  - Generate `secrets.token_urlsafe(32)` at startup and require it on every `/api/*` request in a header (`X-Detectame-Token`). Hand it to the page without exposing it to other users: put it in the URL fragment passed to `ventana.load_url(url + "#t=...")` or `webbrowser.open`, or return it from a `js_api` method. Fragments are not sent to the server and other users cannot read them.
  - For port squatting, have `/api/salud` return an HMAC of a nonce using a secret stored in `%APPDATA%` (user-ACL'd), and refuse to open the window otherwise. Alternatively, choose a random free port per launch and write it to a lock file in `%APPDATA%`.

### M5. Build and release pipeline: broad write token, mutable action tags, unhashed dependencies
- **Location:** `.github/workflows/windows.yml:14-15` (`permissions: contents: write` for the whole job), `:23, :27, :133, :141` (actions pinned to moving tags, including third-party `softprops/action-gh-release@v2`), `:35` (`pip install -r requirements.txt pyinstaller`: no `--require-hashes`, PyInstaller unpinned), `:28` (CI uses Python 3.12 while local uses 3.13), `:45-49` (`${{ inputs.version }}` interpolated into a PowerShell script).
- **Description:** every step, including installing about 60 PyPI packages and running the tests, runs with a token that can push to the repo and edit releases.
  - **Scenario 1:** a compromised or re-pointed action tag replaces `Detectame-Instalador-*.exe` in the release with a trojaned one. This is the same pattern as the 2025 `tj-actions/changed-files` incident.
  - **Scenario 2:** a malicious PyInstaller release or transitive dependency gets the token, or plants code in the shipped binary.
  - **Scenario 3:** `inputs.version` is injectable into the shell. Only users with dispatch rights can use it, but it is an easy fix.
- **Fix:**
  - Set `permissions: contents: read` at the top level. Move "attach to release" into a separate job with `needs:` and `contents: write`, which only downloads the artifact.
  - Pin every action to a full commit SHA (`actions/checkout@<sha> # v4.x`) and let Dependabot bump them.
  - Generate a hashed lock (`uv pip compile --generate-hashes`) and install with `--require-hashes`. Pin `pyinstaller==X.Y.Z`. Match the Python version to 3.13.
  - Pass the input through `env:` (`VERSION_IN: ${{ inputs.version }}`), read `$env:VERSION_IN` in the script, and validate it against `^\d+\.\d+\.\d+(-[\w.]+)?$`.
  - Add `actions/attest-build-provenance` for the installer.

### M6. Unsigned installer and executable with no published checksums
- **Location:** `empaquetado/instalador.iss` (no `SignTool=`), `empaquetado/detectame.spec` (no signing), workflow `:139-143`.
- **Description:** buyers download an unsigned `.exe`.
  - SmartScreen and Defender warn, which teaches customers to click through.
  - Nothing lets a customer, or the seller, tell the genuine installer from a modified copy re-hosted elsewhere, for example on a cracked-software site bundling malware.
  - PyInstaller bootloaders without a signature are a frequent antivirus false positive, which turns into support costs.
- **Fix:**
  - Sign `Detectame.exe`, the uninstaller and the setup with an Authenticode certificate. Azure Trusted Signing is cheap, works for individuals and has a GitHub Action. In Inno Setup, use `SignTool=` plus `SignedUninstaller=yes`.
  - Timestamp the signatures.
  - Publish SHA-256 sums and the build provenance attestation on the release page.

---

## Low

### L1. A `.env` in the working directory overrides the data folder, which leads to pickle loading
- **Location:** `detectame/config.py:57` and `web.py:841` (read `Path.cwd() / ".env"`); `detectame/detector.py:248` (`joblib.load`, which is pickle, on `<datos>/modelo.joblib`).
- **Scenario:** the packaged app runs with its working directory in a folder the attacker controls, for example a zip extracted to Downloads with `Detectame.exe` launched from a shell there, or a crafted `.lnk`. That folder holds a `.env` with `DETECTAME_DATOS=.\x` and a malicious `x\modelo.joblib`. Unpickling it executes code. The same `.env` could also set `ANTHROPIC_API_KEY` to the attacker's key and silently route texts to the attacker's account.
- **Fix:**
  - Read `./.env` only in development (`not getattr(sys, "frozen", False)`).
  - Never load a pickle from a path that configuration can redirect. At least keep `modelo.joblib` under the fixed `%APPDATA%\Detectame`, and store an HMAC of the file, made with a per-install secret, beside it to verify before `joblib.load`.
  - Better still, save the model parameters as JSON or `skops` instead of pickle.

### L2. API keys stored in plaintext; no ACL hardening on Windows
- **Location:** `detectame/config.py:105-107` (`write_text`; `chmod 600` only on non-Windows).
- **Description:** `%APPDATA%\Detectame\config.env` holds the keys in clear text. The default ACL limits it to the user, so this is acceptable for a desktop app, but:
  - `%APPDATA%` is *Roaming*: in domain environments it is copied to profile servers.
  - Backup tools, and support requests where users zip "la carpeta de datos", will carry the key along.
- **Fix:** encrypt with DPAPI (`win32crypt.CryptProtectData`, or `keyring`, which uses Windows Credential Manager). Failing that, move `config.env` to `%LOCALAPPDATA%` (non-roaming) and warn in the manual never to send it.

### L3. Reports are generated from whatever JSON the client sends, so PDFs can be forged
- **Location:** `detectame/web.py:515-546`, `informe_pdf.py:143-186`.
- **Description:** `/api/informe.pdf` renders any well-formed `informe` dict. The page builds that dict, but anyone can POST an edited one and get an official-looking "Detectame · Informe" with any verdict and percentage. This matters if "juez" reports are ever shown to third parties (publishers, contests) as evidence.
- **Fix:**
  - Generate the PDF from the server-side task (`/api/tareas/{id}/informe.pdf`) instead of client data.
  - Add an analysis ID and a hash of the text plus the verdict to the PDF footer, and state that the report is not tamper-proof.
  - Validation is otherwise solid: lists capped at 5000, text capped at 5 M chars, no links or images, fixed filename.

### L4. Finished analyses are kept in memory forever
- **Location:** `detectame/web.py:502-503` (`estado.tareas[...]` never pruned).
- **Description:** each finished task keeps the full report, including the full text (up to 5 M chars), until the app restarts. Analysing several whole books in one session grows memory without bound.
- **Fix:** evict tasks older than N minutes, or keep only the last few, and drop `informe` once it has been fetched.

### L5. Request size limit relies on `Content-Length`
- **Location:** `detectame/web.py:323-325`.
- **Description:** chunked requests skip the 101 MB check. Upload endpoints are protected by `_leer_limitado`, but JSON endpoints (`/api/analizar`, `/api/informe.pdf`, `/api/humanizar`, ...) are parsed fully by pydantic before `_comprobar_texto` runs. Browsers are blocked by the Origin check, so only local processes can exploit this (see M4).
- **Fix:** reject non-safe requests that have no `Content-Length` (`411`), or wrap `request.stream()` with a byte counter.

### L6. No update channel
- **Location:** design (no auto-update).
- **Description:** when a fix ships (for M1, say, or a CVE in pypdf, fpdf2 or WebView2 interop), installed copies stay vulnerable indefinitely and the seller cannot notify buyers.
- **Fix:** minimum: a signed `latest.json` (version plus SHA-256) on GitHub Releases, checked on start, with a banner linking to the download. Never download and run automatically without signature verification.

### L7. The uninstaller leaves the keys and library behind silently
- **Location:** `empaquetado/instalador.iss:3`.
- **Description:** this is intentional, but a buyer who uninstalls still has the API keys and every copied manuscript in `%APPDATA%\Detectame`.
- **Fix:** add an optional "Borrar también mis datos y claves" checkbox to the uninstaller (`[UninstallDelete]` or `CurUninstallStepChanged` with a prompt). Document the folder in the manual.

---

## Info

- **I1. Dependencies:** `uvx pip-audit -r <uv pip freeze of .venv>` checked 64 packages: **no known vulnerabilities**. `requests` is used directly (`pangram_cliente.py:8`) but is only a transitive pin; add it to `requirements.txt`. Split test-only `pytest` into a dev requirements file so it is not installed into the build environment.
- **I2. Prompt and cost bounds:**
  - `MAX_TOKENS=16000`, `HILOS=4`, a 5 M-char cap and a budget preview before running are reasonable.
  - There is no server-side ceiling on blocks per analysis. Consider a hard cap, or a cost confirmation enforced on the server rather than only in the UI.
  - Exception text (`str(e)`) is returned to the page (`web.py:485-487, 583-585`). The Anthropic SDK does not echo keys, but prefer generic messages plus a log entry.
- **I3. pywebview surface:**
  - `js_api` exposes only `abrir_resultados(de)`, which URL-quotes its argument (`__main__.py:136-168`). Private methods are underscored.
  - `OPEN_EXTERNAL_LINKS_IN_BROWSER=True` keeps foreign pages out of the window that has the bridge.
  - Keep it that way: never `load_url` a non-loopback URL in a window created with `js_api`.

## Positive observations

- **Bind and Host allowlist:** the server binds 127.0.0.1 only. The middleware enforces a strict Host allowlist, which defeats DNS rebinding. Verified: `Host: evil.example` gets 403.
- **CSRF:** state-changing requests with a foreign or `null` Origin, or `Sec-Fetch-Site: cross-site/same-site`, are rejected. Verified for both cases. No GET endpoint has side effects. No CORS headers are sent, so cross-origin pages cannot read any API response.
- **Upload filenames:** `nombre_seguro` (`web.py:103-129`) strips path components and Windows-reserved names and creates files with `xb`. Deletion checks `is_relative_to(biblioteca)` (`web.py:783-785`). No path traversal was found.
- **XSS:**
  - The UI never uses `innerHTML` or `eval`; all model and book text goes through `textContent`.
  - The PDF download uses a `blob:` URL with a fixed name.
  - `BroadcastChannel` is same-origin only.
- **Parsers:** YAML is loaded with `safe_load`. XML uses stdlib expat, whose bundled 2.6+ includes billion-laughs protection, and python-docx disables entity resolution.
- **Claude calls:** no tools; strict JSON schema; every quote verified against the source; numbers filtered from model prose; explicit delimiters, with tag neutralisation for the app's own tags.
- **Secrets handling:**
  - `GET /api/configuracion` returns only booleans, never key values.
  - Uvicorn access logs are suppressed (`log_config=None` with the root logger at WARNING), so request bodies do not reach `detectame.log`.
  - `.env` is gitignored, and no keys appear in git history.
  - PyInstaller `datas` bundle no secrets.
- **Docs disabled:** `docs_url`, `redoc_url` and `openapi_url` are disabled.

## Recommended order of work

1. M1 (zip-bomb caps): small change, confirmed crash.
2. M3 (security headers): about 10 lines in the middleware.
3. M5 + M6 (CI least privilege, SHA pins, hashed lock, code signing) before the first paid release.
4. M2 (verdict labelling and an injection pre-scan), because it touches the product's core promise.
5. M4 (per-launch token), then the Low items.
