# Detectame: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aplicación local (navegador + servidor Python en el ThinkPad del autor) que dice si un texto en español parece escrito con IA, con el veredicto de Pangram, y explica fragmento a fragmento por qué, en dos modos: corrector y juez.

**Architecture:** Un paquete Python `detectame/` con módulos pequeños de responsabilidad única: lectura de textos, métricas locales, cliente Pangram, lector Claude, composición del veredicto y orquestación. FastAPI sirve una página HTML estática con JS sin framework que llama a una API JSON. El PDF del modo juez se genera en el servidor con fpdf2.

**Tech Stack:** Python 3.11+, FastAPI + uvicorn, `pangram-sdk==1.2.0`, `anthropic` (1.x), pydantic v2, pypdf, python-docx, PyYAML, python-dotenv, fpdf2, pytest.

**Spec:** `docs/superpowers/specs/2026-11-28-detector-ia-design.md`

## Global Constraints

- Todo texto visible para el usuario, en español de España.
- Modelo Claude por defecto `claude-opus-5-5`, configurable con `DETECTAME_MODELO` en `.env`. Sin parámetro `thinking` (adaptativo por defecto), `output_config.effort = "high"`, salida estructurada con `output_config.format` (json_schema), `betas=["server-side-fallback-2026-07-01"]` y `fallbacks="default"`. Comprobar `stop_reason == "refusal"` antes de leer el contenido.
- Pangram: `PangramText(api_key).predict(texto, model="default")`. Errores: `PangramRequestError`, `ValueError`, `TimeoutError`.
- Claves solo en `.env` (`PANGRAM_API_KEY`, `ANTHROPIC_API_KEY`), nunca en el repositorio; `.env` en `.gitignore`.
- Sin `ANTHROPIC_API_KEY` la aplicación no arranca (mensaje: «Falta la clave de Anthropic en el archivo .env. Sin ella no puedo explicar nada.»). Sin `PANGRAM_API_KEY` arranca en modo respaldo.
- Los textos no se guardan en disco. Solo salen hacia Pangram y Anthropic.
- Umbrales del veredicto: discrepancia si Pangram `fraction_ai >= 0.70` y Claude «probablemente humano», o `fraction_ai <= 0.30` y Claude «probablemente IA».
- Umbral de la prueba de español: ningún bloque del autor por encima de 0,30 de `fraction_ai`; al menos el 80 % de los bloques de IA por encima de 0,70.
- Tamaño de bloque para ambas APIs: 3.000 palabras como máximo, cortando siempre en un final de párrafo (`DETECTAME_PALABRAS_BLOQUE`).
- Texto mínimo analizable: 80 palabras. Por debajo, ningún veredicto: «Texto demasiado corto para juzgarlo con fundamento (mínimo 80 palabras).»
- El lanzador es `iniciar.bat` (Windows); el servidor escucha solo en `127.0.0.1:8765`.

## Review Focus

1. **Pangram normaliza el texto** (comillas tipográficas, espacios dobles, saltos de línea): las posiciones de las ventanas apuntan al texto normalizado. Se espera que el subrayado caiga sobre las palabras correctas del original. Test en la Tarea 4.
2. **Citas de Claude con comillas o espacios distintos** del original («» frente a "", espacios no separables, guion largo frente a guion): la cita debe encontrarse igualmente y devolver posiciones del original. Test en la Tarea 5.
3. **Pangram falla a mitad de una novela** (se acaba el saldo en el bloque 5 de 10): el análisis no se cae. Veredicto en respaldo con la nota «Pangram analizó 4 de 10 bloques» y ventanas de los bloques que sí se analizaron. Test en la Tarea 7.
4. **Claude rechaza o corta un bloque** (`refusal`, `max_tokens`, JSON inválido): ese bloque queda sin hallazgos y lo dice; los demás siguen. Test en la Tarea 5.
5. **PDF de libro maquetado** (cabeceras, números de página, palabras partidas con guion a final de línea): el texto extraído no debe contener números de página sueltos ni «pala- bras» partidas. Test en la Tarea 2.

---

### Task 1: Esqueleto, configuración y claves

**Files:**
- Create: `requirements.txt`, `.gitignore`, `.env.ejemplo`, `detectame/__init__.py`, `detectame/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Ajustes: clave_anthropic: str; clave_pangram: str | None; modelo: str; palabras_bloque: int`; `class SinClaveAnthropic(Exception)`; `def cargar_ajustes(entorno: Mapping[str, str] | None = None) -> Ajustes` (con `None` lee `.env` mediante python-dotenv y `os.environ`).

- [ ] **Step 1: Write the failing tests**

```python
def test_sin_clave_anthropic_lanza_error():
    with pytest.raises(SinClaveAnthropic, match="Falta la clave de Anthropic"):
        cargar_ajustes({"PANGRAM_API_KEY": "p"})

def test_sin_pangram_es_respaldo():
    a = cargar_ajustes({"ANTHROPIC_API_KEY": "a"})
    assert a.clave_pangram is None and a.modelo == "claude-opus-5-5" and a.palabras_bloque == 3000

def test_valores_personalizados():
    a = cargar_ajustes({"ANTHROPIC_API_KEY": "a", "PANGRAM_API_KEY": "p",
                        "DETECTAME_MODELO": "claude-sonnet-5-5", "DETECTAME_PALABRAS_BLOQUE": "1500"})
    assert (a.clave_pangram, a.modelo, a.palabras_bloque) == ("p", "claude-sonnet-5-5", 1500)

def test_clave_vacia_cuenta_como_ausente():
    assert cargar_ajustes({"ANTHROPIC_API_KEY": "a", "PANGRAM_API_KEY": "  "}).clave_pangram is None
```

- [ ] **Step 2: Run** `pytest tests/test_config.py -v`. Expected: FAIL (módulo inexistente).
- [ ] **Step 3: Implement** `cargar_ajustes` en `detectame/config.py`. `requirements.txt` con las dependencias del Tech Stack, versiones fijadas a las que instale `pip` hoy. `.gitignore` con `.env`, `__pycache__/`, `.venv/`, `corpus/`. `.env.ejemplo` con las cuatro variables comentadas en español.
- [ ] **Step 4: Run** `pytest tests/test_config.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: configuración y carga de claves`

### Task 2: Lectura de textos, frases y bloques

**Files:**
- Create: `detectame/textos.py`
- Test: `tests/test_textos.py`, `tests/datos/maquetado.pdf` (PDF pequeño de 2 páginas con cabecera, número de página y una palabra partida; generarlo en el test con fpdf2 si no se quiere versionar binarios)

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Tramo: inicio: int; fin: int; texto: str` (posiciones en caracteres del texto completo, `fin` exclusivo); `def leer_archivo(nombre: str, datos: bytes) -> str` (`.txt`, `.md`, `.docx`, `.pdf`; otra extensión → `ValueError("Formato no admitido: …")`); `def contar_palabras(texto: str) -> int`; `def dividir_en_frases(texto: str) -> list[Tramo]`; `def dividir_en_parrafos(texto: str) -> list[Tramo]`; `def trocear(texto: str, max_palabras: int) -> list[Tramo]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_frases_respetan_abreviaturas_y_dialogo():
    t = "Llegó el Sr. Gómez. —¿Y ahora qué? —dijo. Nadie contestó..."
    assert [f.texto for f in dividir_en_frases(t)] == ["Llegó el Sr. Gómez.", "—¿Y ahora qué? —dijo.", "Nadie contestó..."]

def test_tramos_apuntan_al_original():
    t = "Uno dos.\n\nTres cuatro."
    for tr in dividir_en_frases(t) + dividir_en_parrafos(t):
        assert t[tr.inicio:tr.fin] == tr.texto

def test_trocear_corta_en_parrafo_y_no_supera_maximo():
    t = "\n\n".join(["palabra " * 40] * 10)
    bloques = trocear(t, max_palabras=100)
    assert all(contar_palabras(b.texto) <= 100 for b in bloques)
    assert all(b.texto.endswith("palabra") for b in bloques)
    assert "".join(t[b.inicio:b.fin] for b in bloques).replace("\n", "") == t.replace("\n", "")

def test_parrafo_gigante_se_corta_por_frases():
    t = "Frase corta aquí. " * 300
    assert all(contar_palabras(b.texto) <= 100 for b in trocear(t, 100))

def test_pdf_maquetado_sin_numeros_ni_guiones(pdf_maquetado):
    texto = leer_archivo("libro.pdf", pdf_maquetado)
    assert "pala- bra" not in texto and "palabra" in texto
    assert not re.search(r"^\s*\d+\s*$", texto, re.M)
    assert texto.count("NO QUIERO IR A TRABAJAR") <= 1  # cabecera repetida eliminada

def test_formato_no_admitido():
    with pytest.raises(ValueError, match="Formato no admitido"):
        leer_archivo("x.odt", b"")
```

- [ ] **Step 2: Run** `pytest tests/test_textos.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** en `detectame/textos.py`. Frases: expresión regular que corta tras `.`, `?`, `!` o `…` seguidos de espacio y mayúscula, raya o signo de apertura, con lista de abreviaturas (`Sr.`, `Sra.`, `Dr.`, `D.`, `Dña.`, `etc.`, `pág.`, `núm.`). El inciso del narrador (`—dijo.`) se queda en la frase del diálogo. PDF con pypdf: une las palabras partidas (`-\n` + minúscula), quita las líneas que solo tienen un número y las líneas que se repiten en más del 30 % de las páginas (cabeceras), y reconstruye los párrafos uniendo líneas que no terminan en punto.
- [ ] **Step 4: Run** `pytest tests/test_textos.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: lectura de archivos, frases y bloques`

### Task 3: Prueba de fuego del español (decide si se sigue)

**Files:**
- Create: `detectame/pangram_cliente.py` (solo `analizar_con_pangram` en esta tarea), `scripts/prueba_espanol.py`, `scripts/generar_textos_ia.py`
- Test: `tests/test_prueba_espanol.py`

**Interfaces:**
- Consumes: `leer_archivo`, `trocear` (Tarea 2), `cargar_ajustes` (Tarea 1).
- Produces: `@dataclass class VentanaPangram: inicio: int; fin: int; puntuacion: float; etiqueta: str; confianza: str`; `@dataclass class ResultadoPangram: fraccion_ia: float; fraccion_asistida: float; fraccion_humana: float; prediccion: str; ventanas: list[VentanaPangram]; texto_devuelto: str`; `class PangramNoDisponible(Exception)`; `def analizar_con_pangram(texto: str, cliente: PangramText) -> ResultadoPangram` (convierte cualquier error del SDK en `PangramNoDisponible` con su mensaje); `def evaluar_umbral(humanos: list[float], ia: list[float]) -> tuple[bool, str]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_umbral_pasa():
    ok, _ = evaluar_umbral(humanos=[0.05, 0.30], ia=[0.9, 0.8, 0.75, 0.71, 0.2])
    assert ok  # 4 de 5 = 80 %

def test_umbral_falla_por_falso_positivo():
    ok, motivo = evaluar_umbral(humanos=[0.05, 0.31], ia=[0.9] * 5)
    assert not ok and "0,31" in motivo

def test_error_del_sdk_se_convierte(monkeypatch):
    cliente = Mock(predict=Mock(side_effect=PangramRequestError("sin saldo")))
    with pytest.raises(PangramNoDisponible, match="sin saldo"):
        analizar_con_pangram("hola " * 100, cliente)

def test_respuesta_se_mapea():
    cliente = Mock(predict=Mock(return_value=RESPUESTA_EJEMPLO))  # dict con la forma de PredictionResult
    r = analizar_con_pangram("x", cliente)
    assert r.fraccion_ia == RESPUESTA_EJEMPLO["fraction_ai"] and len(r.ventanas) == len(RESPUESTA_EJEMPLO["windows"])
```

- [ ] **Step 2: Run** `pytest tests/test_prueba_espanol.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `analizar_con_pangram` y `evaluar_umbral`. `scripts/generar_textos_ia.py` pide a Claude 10 textos de unas 800 palabras en español de España, en registro narrativo humorístico parecido al del autor (oficina, desgana laboral, humor absurdo), sin copiar su texto, y los guarda en `corpus/ia/*.txt`. `scripts/prueba_espanol.py --pdf <ruta> --bloques 10` lee la novela, la trocea en bloques de 800 palabras, toma 10 repartidos por todo el libro, envía esos y los de `corpus/ia/` a Pangram, imprime una tabla y el resultado de `evaluar_umbral`, y sale con código 1 si no pasa.
- [ ] **Step 4: Run** `pytest tests/test_prueba_espanol.py -v`. Expected: PASS.
- [ ] **Step 5: Run the real check** (requires the keys) `python scripts/generar_textos_ia.py && python scripts/prueba_espanol.py --pdf corpus/humano/No-quiero-ir-a-trabajar-v1.pdf`. Expected: «PASA». **Si sale «NO PASA», parar y llevar la tabla al autor antes de seguir con la Tarea 4.**
- [ ] **Step 6: Commit** `feat: cliente Pangram y prueba de fuego del español` (sin el corpus, que está ignorado)

### Task 4: Recolocar las ventanas de Pangram sobre el original

**Files:**
- Modify: `detectame/pangram_cliente.py`
- Test: `tests/test_pangram_cliente.py`

**Interfaces:**
- Produces: `def recolocar(original: str, devuelto: str, ventanas: list[VentanaPangram]) -> list[VentanaPangram]` (mismas ventanas, con `inicio`/`fin` referidos a `original`); `analizar_con_pangram` la aplica antes de devolver.

- [ ] **Step 1: Write the failing tests**

```python
def test_normalizacion_de_comillas_y_espacios():
    original = "Dijo «basta»  y se fue.\n\nNadie lo vio."
    devuelto = 'Dijo "basta" y se fue.\nNadie lo vio.'
    v = VentanaPangram(inicio=devuelto.index("Nadie"), fin=len(devuelto), puntuacion=0.9, etiqueta="AI-Generated", confianza="High")
    [r] = recolocar(original, devuelto, [v])
    assert original[r.inicio:r.fin] == "Nadie lo vio."

def test_identico_no_cambia():
    v = VentanaPangram(0, 4, 0.1, "Human Written", "High")
    assert recolocar("Hola", "Hola", [v]) == [v]
```

- [ ] **Step 2: Run** `pytest tests/test_pangram_cliente.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `recolocar` con `difflib.SequenceMatcher(None, devuelto, original, autojunk=False)`: construye una tabla de posición en el texto devuelto → posición en el original a partir de los bloques coincidentes y lleva cada extremo al carácter coincidente más cercano.
- [ ] **Step 4: Run** `pytest tests/test_pangram_cliente.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: recolocar ventanas de Pangram sobre el texto original`

### Task 5: Métricas, rasgos y lector Claude con citas verificadas

**Files:**
- Create: `detectame/rasgos.yaml`, `detectame/metricas.py`, `detectame/claude_lector.py`
- Test: `tests/test_metricas.py`, `tests/test_claude_lector.py`

**Interfaces:**
- Consumes: `Tramo`, `dividir_en_frases`, `dividir_en_parrafos` (Tarea 2).
- Produces:
  - `@dataclass class Rasgo: id: str; nombre: str; descripcion: str; patrones: list[str]` (regex, pueden estar vacíos si el rasgo solo lo detecta Claude); `def cargar_rasgos(ruta: Path | None = None) -> list[Rasgo]`.
  - `@dataclass class Coincidencia: rasgo_id: str; tramo: Tramo`; `def buscar_rasgos(texto: str, rasgos: list[Rasgo]) -> list[Coincidencia]`.
  - `@dataclass class MetricasParrafo: tramo: Tramo; variacion_frases: float; riqueza_lexica: float; inicios_repetidos: int`; `def calcular_metricas(texto: str) -> list[MetricasParrafo]`.
  - Pydantic: `class Hallazgo(BaseModel): cita: str; rasgos: list[str]; explicacion: str; sugerencia: str | None; intensidad: Literal[1, 2, 3]`; `class LecturaClaude(BaseModel): lectura_global: Literal["probablemente IA", "mixto", "probablemente humano"]; resumen: str; hallazgos: list[Hallazgo]`.
  - `@dataclass class HallazgoVerificado: tramo: Tramo; rasgos: list[str]; opinion_del_modelo: bool; explicacion: str; sugerencia: str | None; intensidad: int`; `@dataclass class LecturaVerificada: lectura_global: str; resumen: str; hallazgos: list[HallazgoVerificado]; descartados: int; error: str | None`.
  - `def leer_con_claude(texto: str, contexto: dict, modo: Literal["corrector", "juez"], cliente: anthropic.Anthropic, modelo: str) -> LecturaClaude` (lanza `LecturaFallida(motivo)` si hay `refusal`, `max_tokens` o JSON que no valida).
  - `def verificar(texto: str, lectura: LecturaClaude, ids_rasgos: set[str]) -> LecturaVerificada`.

- [ ] **Step 1: Write the failing tests**

```python
# test_metricas.py
def test_variacion_baja_en_frases_uniformes():
    uniforme = "Esta frase tiene seis palabras exactas. " * 8
    variado = "Corta. Esta otra se alarga bastante más de lo razonable para una frase. Sí. " * 3
    assert calcular_metricas(uniforme)[0].variacion_frases < calcular_metricas(variado)[0].variacion_frases

def test_rasgo_no_solo_sino_tambien():
    c = buscar_rasgos("No solo es útil, sino también necesario.", cargar_rasgos())
    assert "no_solo_sino" in {x.rasgo_id for x in c}

def test_rasgos_yaml_tiene_los_basicos():
    ids = {r.id for r in cargar_rasgos()}
    assert {"no_solo_sino", "trio_adjetivos", "cierre_moralizante", "muletillas_conectores",
            "tapiz_y_metaforas_huecas", "inicios_repetidos"} <= ids

# test_claude_lector.py
def test_cita_inexistente_se_descarta():
    l = LecturaClaude(lectura_global="mixto", resumen="", hallazgos=[Hallazgo(cita="esto no está", rasgos=["no_solo_sino"], explicacion="", sugerencia=None, intensidad=2)])
    v = verificar("Otro texto distinto.", l, {"no_solo_sino"})
    assert v.hallazgos == [] and v.descartados == 1

def test_cita_con_comillas_distintas_se_encuentra():
    texto = "Le dijo «no vuelvas» y cerró la puerta."
    l = LecturaClaude(lectura_global="mixto", resumen="", hallazgos=[Hallazgo(cita='dijo "no vuelvas"', rasgos=["no_solo_sino"], explicacion="", sugerencia=None, intensidad=1)])
    [h] = verificar(texto, l, {"no_solo_sino"}).hallazgos
    assert texto[h.tramo.inicio:h.tramo.fin] == "dijo «no vuelvas»"

def test_rasgo_desconocido_marca_opinion():
    l = LecturaClaude(lectura_global="mixto", resumen="", hallazgos=[Hallazgo(cita="Hola", rasgos=["inventado"], explicacion="", sugerencia=None, intensidad=1)])
    [h] = verificar("Hola mundo.", l, {"no_solo_sino"}).hallazgos
    assert h.opinion_del_modelo and h.rasgos == []

def test_refusal_lanza_lectura_fallida():
    cliente = cliente_falso(stop_reason="refusal")
    with pytest.raises(LecturaFallida, match="rechaz"):
        leer_con_claude("texto", {}, "corrector", cliente, "claude-opus-5-5")

def test_peticion_usa_salida_estructurada_y_fallbacks():
    cliente = cliente_falso(stop_reason="end_turn", texto=LECTURA_JSON_VALIDA)
    leer_con_claude("texto", {}, "juez", cliente, "claude-opus-5-5")
    kw = cliente.beta.messages.create.call_args.kwargs
    assert kw["output_config"]["format"]["type"] == "json_schema" and kw["fallbacks"] == "default"
    assert "thinking" not in kw and kw["model"] == "claude-opus-5-5"
```

- [ ] **Step 2: Run** `pytest tests/test_metricas.py tests/test_claude_lector.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `rasgos.yaml`: al menos los seis ids del test, más los que el implementador saque de *Wikipedia:Signs of AI writing* adaptados al español. Cada uno con nombre y descripción en español y patrones regex donde se puedan expresar. Aviso en cabecera: la ironía, las enumeraciones absurdas y las frases cortas deliberadas no son rasgos.
  - Métricas: `variacion_frases` = coeficiente de variación de la longitud de frase en palabras; `riqueza_lexica` = MATTR con ventana de 50 palabras; `inicios_repetidos` = frases del párrafo cuya primera palabra coincide con la de la anterior.
  - `leer_con_claude`: `client.beta.messages.create(model=modelo, max_tokens=16000, betas=["server-side-fallback-2026-07-01"], fallbacks="default", output_config={"effort": "high", "format": {"type": "json_schema", "schema": LecturaClaude.model_json_schema() ajustado a additionalProperties=false}}, system=..., messages=[...])`. El system prompt va en español e incluye la lista de rasgos (id, nombre, descripción), la orden de citar literalmente y la advertencia sobre el estilo irónico del autor. En modo corrector, `sugerencia` es una pista de una línea, nunca un párrafo reescrito; en modo juez es `null`. El mensaje de usuario lleva el texto, las métricas por párrafo y, si existen, las ventanas de Pangram del bloque (`contexto`). Validar el JSON con `LecturaClaude.model_validate_json`.
  - `verificar`: compara sobre una versión normalizada (comillas tipográficas → rectas, rayas y guiones → `-`, espacios múltiples y no separables → uno) con una tabla de posiciones de vuelta al original.
- [ ] **Step 4: Run** `pytest tests/test_metricas.py tests/test_claude_lector.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: métricas, rasgos y lector Claude con verificación de citas`

### Task 6: Veredicto

**Files:**
- Create: `detectame/veredicto.py`
- Test: `tests/test_veredicto.py`

**Interfaces:**
- Consumes: `ResultadoPangram` (Tarea 3), `LecturaVerificada` (Tarea 5).
- Produces: `@dataclass class Veredicto: fuente: Literal["pangram", "respaldo"]; porcentaje_ia: float | None; categoria: str; aviso: str | None; discrepancia: str | None; lectura_claude: str`; `def componer_veredicto(pangram: ResultadoPangram | None, lectura: LecturaVerificada, nota_parcial: str | None = None) -> Veredicto`.

- [ ] **Step 1: Write the failing tests**

```python
def test_con_pangram_manda_pangram():
    v = componer_veredicto(pangram(0.82), lectura("probablemente IA"))
    assert v.fuente == "pangram" and v.porcentaje_ia == 0.82 and v.discrepancia is None

def test_discrepancia_en_extremos():
    assert componer_veredicto(pangram(0.70), lectura("probablemente humano")).discrepancia
    assert componer_veredicto(pangram(0.30), lectura("probablemente IA")).discrepancia
    assert componer_veredicto(pangram(0.69), lectura("probablemente humano")).discrepancia is None

def test_respaldo_sin_porcentaje_y_con_aviso():
    v = componer_veredicto(None, lectura("mixto"))
    assert v.fuente == "respaldo" and v.porcentaje_ia is None and v.categoria == "mixto"
    assert "fiabilidad" in v.aviso

def test_nota_parcial_va_en_el_aviso():
    v = componer_veredicto(None, lectura("mixto"), nota_parcial="Pangram analizó 4 de 10 bloques")
    assert "4 de 10" in v.aviso
```

- [ ] **Step 2: Run** `pytest tests/test_veredicto.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Categoría con Pangram: `prediction_short` traducido («AI» → «probablemente IA», «Human» → «probablemente humano», «Mixed» → «mixto»). Aviso de respaldo: «Sin Pangram: veredicto orientativo de Claude y métricas. La fiabilidad es claramente menor.»
- [ ] **Step 4: Run** `pytest tests/test_veredicto.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: composición del veredicto`

### Task 7: Orquestación del análisis

**Files:**
- Create: `detectame/analisis.py`
- Test: `tests/test_analisis.py`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: `@dataclass class Presupuesto: palabras: int; bloques: int; usa_pangram: bool; coste_claude_estimado_eur: float`; `def presupuestar(texto: str, ajustes: Ajustes) -> Presupuesto` (tokens ≈ palabras × 1,6; precio de entrada y salida de la tabla de modelos, salida estimada 1.500 tokens por bloque; aviso de que es aproximado); `@dataclass class Informe: modo: str; texto: str; palabras: int; veredicto: Veredicto; ventanas: list[VentanaPangram]; hallazgos: list[HallazgoVerificado]; metricas: list[MetricasParrafo]; avisos: list[str]; fecha: str`; `@dataclass class Dependencias: pangram: PangramText | None; claude: anthropic.Anthropic; ajustes: Ajustes`; `def analizar(texto: str, modo: Literal["corrector", "juez"], deps: Dependencias) -> Informe` (lanza `TextoCorto` por debajo de 80 palabras).

- [ ] **Step 1: Write the failing tests**

```python
def test_texto_corto():
    with pytest.raises(TextoCorto, match="mínimo 80 palabras"):
        analizar("Hola.", "corrector", deps_falsas())

def test_bloques_y_posiciones_globales():
    texto = parrafos(n=6, palabras=60)  # 360 palabras
    inf = analizar(texto, "corrector", deps_falsas(palabras_bloque=100))
    assert all(texto[h.tramo.inicio:h.tramo.fin] for h in inf.hallazgos)
    assert all(texto[v.inicio:v.fin] for v in inf.ventanas)

def test_pangram_falla_a_mitad():
    deps = deps_falsas(palabras_bloque=100, pangram_falla_desde_bloque=2)
    inf = analizar(parrafos(n=6, palabras=60), "juez", deps)
    assert inf.veredicto.fuente == "respaldo" and "analizó 1 de" in inf.veredicto.aviso
    assert inf.ventanas  # las del bloque que sí se analizó

def test_claude_falla_en_un_bloque():
    inf = analizar(parrafos(n=6, palabras=60), "corrector", deps_falsas(palabras_bloque=100, claude_falla_en_bloque=1))
    assert any("bloque 2" in a for a in inf.avisos)

def test_porcentaje_global_ponderado_por_palabras():
    deps = deps_falsas(palabras_bloque=100, fracciones=[1.0, 0.0])  # bloques de 100 y 50 palabras
    assert analizar(parrafos(n=3, palabras=50), "juez", deps).veredicto.porcentaje_ia == pytest.approx(100 / 150)

def test_sin_pangram_no_llama():
    inf = analizar(parrafos(n=3, palabras=60), "juez", deps_falsas(sin_pangram=True))
    assert inf.veredicto.fuente == "respaldo"
```

- [ ] **Step 2: Run** `pytest tests/test_analisis.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `analizar`. `trocear` → por bloque: Pangram (si hay; al primer `PangramNoDisponible` deja de llamarlo en los siguientes) → métricas → Claude con el contexto del bloque → `verificar` → desplazar los tramos al texto completo. El porcentaje global con Pangram es la media de `fraction_ai` ponderada por palabras. La lectura global de Claude es la categoría más frecuente ponderada por palabras.
- [ ] **Step 4: Run** `pytest tests/test_analisis.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: orquestación del análisis por bloques`

### Task 8: Servidor web y página (modo corrector y modo juez)

**Files:**
- Create: `detectame/web.py`, `detectame/static/index.html`, `detectame/static/app.js`, `detectame/static/estilo.css`
- Test: `tests/test_web.py`

**Interfaces:**
- Consumes: `analizar`, `presupuestar`, `leer_archivo`, `cargar_ajustes`.
- Produces: `def crear_app(deps: Dependencias) -> FastAPI` con:
  - `GET /` → `index.html`
  - `POST /api/leer` (multipart `archivo`) → `{"texto": str}`
  - `POST /api/presupuesto` `{"texto"}` → `Presupuesto` en JSON
  - `POST /api/analizar` `{"texto", "modo"}` → `Informe` en JSON (422 con `{"error": mensaje}` para `TextoCorto` o modo inválido)
  - `POST /api/informe.pdf` `{"informe": Informe}` → `application/pdf` (se conecta en la Tarea 9)

- [ ] **Step 1: Write the failing tests** (FastAPI `TestClient`, dependencias falsas)

```python
def test_portada(cliente): assert "Detectame" in cliente.get("/").text
def test_analizar_devuelve_informe(cliente):
    r = cliente.post("/api/analizar", json={"texto": parrafos(3, 60), "modo": "corrector"})
    assert r.status_code == 200 and {"veredicto", "hallazgos", "ventanas"} <= r.json().keys()
def test_texto_corto_422(cliente):
    r = cliente.post("/api/analizar", json={"texto": "Hola", "modo": "juez"})
    assert r.status_code == 422 and "80 palabras" in r.json()["error"]
def test_modo_invalido_422(cliente):
    assert cliente.post("/api/analizar", json={"texto": parrafos(3, 60), "modo": "otro"}).status_code == 422
def test_subir_docx(cliente, docx_ejemplo):
    assert "Érase" in cliente.post("/api/leer", files={"archivo": ("a.docx", docx_ejemplo)}).json()["texto"]
```

- [ ] **Step 2: Run** `pytest tests/test_web.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** La página, en una sola pantalla:
  ```
  [ Detectame ]                    ( Corrector | Juez )
  ┌ Texto (pegar o subir archivo) ──────────────┐  ┌ Veredicto ───────────┐
  │ ...texto con subrayado en 3 intensidades... │  │ 82 % IA · Pangram    │
  │ (los «solo Claude», con trazo discontinuo)  │  │ aviso / discrepancia │
  └─────────────────────────────────────────────┘  ├ Fragmento ───────────┤
  «1.240 palabras · 1 bloque · ~0,04 € de Claude»   │ rasgos · por qué ·   │
  [Analizar]  [Reanalizar]  [Exportar PDF (juez)]    │ pista (corrector)    │
                                                     └──────────────────────┘
  ```
  Antes de analizar se muestra el presupuesto y se pide confirmar. En modo corrector el texto se puede editar en la página (`contenteditable`); «Reanalizar» manda el texto entero otra vez. En modo juez, debajo del texto: lista de pruebas (cita, rasgos, explicación, puntuación Pangram de la ventana) y un apartado «Indicios no confirmados por Pangram» para los hallazgos que caen en ventanas con puntuación < 0,5. Un hallazgo es «solo Claude» si su ventana Pangram tiene puntuación < 0,5. La intensidad del subrayado es el máximo entre la del hallazgo y la de su ventana (≥ 0,8 → 3, ≥ 0,5 → 2, si no → 1), salvo en los «solo Claude», que van siempre en 1. JS sin dependencias externas; colores con variables CSS y modo oscuro.
- [ ] **Step 4: Run** `pytest tests/test_web.py -v`. Expected: PASS.
- [ ] **Step 5: Manual check** `uvicorn detectame.web:app --host 127.0.0.1 --port 8765` con dependencias falsas (`DETECTAME_FALSO=1`). Abrir la página con Playwright y hacer captura de los dos modos. Expected: subrayados visibles, panel lateral relleno al pulsar un fragmento.
- [ ] **Step 6: Commit** `feat: servidor web y página de los dos modos`

### Task 9: Informe PDF del modo juez

**Files:**
- Create: `detectame/informe_pdf.py`, `detectame/fuentes/DejaVuSans.ttf`, `detectame/fuentes/DejaVuSans-Bold.ttf` (licencia libre; incluir `LICENSE-DejaVu.txt`)
- Modify: `detectame/web.py` (ruta `/api/informe.pdf`)
- Test: `tests/test_informe_pdf.py`

**Interfaces:**
- Consumes: `Informe` (Tarea 7).
- Produces: `def generar_pdf(informe: Informe) -> bytes`.

- [ ] **Step 1: Write the failing tests**

```python
def test_pdf_contiene_lo_esencial():
    texto = extraer_texto_pdf(generar_pdf(informe_ejemplo(porcentaje=0.82, fuente="pangram")))
    for trozo in ("82 %", "Pangram", "«", "Pruebas", "ningún detector es infalible"):
        assert trozo in texto

def test_pdf_respaldo_lleva_aviso():
    texto = extraer_texto_pdf(generar_pdf(informe_ejemplo(porcentaje=None, fuente="respaldo")))
    assert "fiabilidad es claramente menor" in texto

def test_ruta_pdf(cliente):
    r = cliente.post("/api/informe.pdf", json={"informe": informe_ejemplo_json()})
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
```

- [ ] **Step 2: Run** `pytest tests/test_informe_pdf.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** con fpdf2 y DejaVu (para «», rayas y tildes). Contenido: título, fecha, palabras, veredicto, fuente y avisos; las pruebas con cita, rasgos, explicación y puntuación; los indicios no confirmados; y como nota final: «Ningún detector es infalible. Este informe es un indicio, no una prueba concluyente.»
- [ ] **Step 4: Run** `pytest tests/test_informe_pdf.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: informe PDF del modo juez`

### Task 10: Lanzador para Windows y manual

**Files:**
- Create: `iniciar.bat`, `README.md`, `detectame/__main__.py`
- Test: `tests/test_main.py`

**Interfaces:**
- Consumes: `crear_app`, `cargar_ajustes`.
- Produces: `python -m detectame` arranca uvicorn en `127.0.0.1:8765` y abre el navegador. Si falta la clave de Anthropic, imprime el mensaje de `SinClaveAnthropic` y sale con código 1.

- [ ] **Step 1: Write the failing test**

```python
def test_sin_clave_sale_con_mensaje(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path); monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e: main()
    assert e.value.code == 1 and "Falta la clave de Anthropic" in capsys.readouterr().out
```

- [ ] **Step 2: Run** `pytest tests/test_main.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** `iniciar.bat`: si no existe `.venv`, `py -3 -m venv .venv` e instalar `requirements.txt`; si no existe `.env`, copiar `.env.ejemplo`, abrirlo en el Bloc de notas y avisar; después, `.venv\Scripts\python -m detectame`. `README.md` en español para alguien que no programa: cómo conseguir las dos claves, el doble clic, qué significa cada modo y qué limitaciones tiene.
- [ ] **Step 4: Run** `pytest -v` (toda la batería). Expected: todo en verde.
- [ ] **Step 5: Commit** `feat: lanzador para Windows y manual`
