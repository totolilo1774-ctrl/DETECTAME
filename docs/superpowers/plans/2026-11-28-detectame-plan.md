# Detectame: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aplicación local (navegador + servidor Python en el ThinkPad del autor) que dice si un texto en español parece escrito con IA, con el veredicto de Pangram, y explica fragmento a fragmento por qué con cifras exactas comparadas con una base propia de literatura humana que el autor alimenta; dos modos de análisis (corrector y juez) y una pestaña para alimentar la base.

**Architecture:** Un paquete Python `detectame/` con módulos pequeños de responsabilidad única: lectura de textos, métricas locales, base de referencia SQLite (el alimentador), comparador que convierte métricas en cifras, cliente Pangram, lector Claude, composición del veredicto y orquestación. FastAPI sirve una página HTML estática con JS sin framework que llama a una API JSON. El PDF del modo juez se genera en el servidor con fpdf2.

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
- Base de referencia: SQLite en `datos/referencia.sqlite`; copias de los libros en `biblioteca/`; ambas carpetas fuera de git. La base no guarda texto de los libros.
- Capas: `clasicos`, `moderna`, `propia` (humanas) y `ia_control` (interna). En `clasicos` y `moderna`, solo libros con año < 2022. Base mínima: 200.000 palabras humanas. Rasgo = indicio solo si su frecuencia supera 3 veces la de la base. Métrica = indicio si su percentil humano es ≤ 5 o ≥ 95.
- Las cifras de las explicaciones las genera el código (`Evidencia.texto`); Claude no puede introducir cifras propias.
- El lanzador es `iniciar.bat` (Windows); el servidor escucha solo en `127.0.0.1:8765`.

## Review Focus

1. **Pangram normaliza el texto** (comillas tipográficas, espacios dobles, saltos de línea): las posiciones de las ventanas apuntan al texto normalizado. Se espera que el subrayado caiga sobre las palabras correctas del original. Test en la Tarea 4.
2. **Citas de Claude con comillas o espacios distintos** del original («» frente a "", espacios no separables, guion largo frente a guion): la cita debe encontrarse igualmente y devolver posiciones del original. Test en la Tarea 9.
3. **Pangram falla a mitad de una novela** (se acaba el saldo en el bloque 5 de 10): el análisis no se cae. Veredicto en respaldo con la nota «Pangram analizó 4 de 10 bloques» y ventanas de los bloques que sí se analizaron. Test en la Tarea 11.
4. **Claude rechaza o corta un bloque** (`refusal`, `max_tokens`, JSON inválido): ese bloque queda sin hallazgos y lo dice; los demás siguen. Test en la Tarea 9.
5. **Base vacía o pequeña** (primer uso, antes de alimentar nada): el análisis funciona igual, sin cifras comparadas y con el aviso «Base de referencia pequeña». Tests en las Tareas 8 y 11.
6. **El mismo libro alimentado dos veces** (otra edición, otro nombre de archivo): no cuenta doble. Test en la Tarea 7.
7. **PDF de libro maquetado** (cabeceras, números de página, palabras partidas con guion a final de línea): el texto extraído no debe contener números de página sueltos ni «pala- bras» partidas. Test en la Tarea 2.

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

### Task 5: Lectura de EPUB

**Files:**
- Modify: `detectame/textos.py` (añadir `.epub` a `leer_archivo`), `requirements.txt` (sin dependencias nuevas: `zipfile` y `html.parser` de la biblioteca estándar)
- Test: `tests/test_textos.py` (fixture `epub_minimo` generado en `tests/conftest.py` con `zipfile`)

**Interfaces:**
- Consumes: `leer_archivo` (Tarea 2).
- Produces: `leer_archivo("x.epub", datos)` devuelve el texto de los capítulos en el orden del `spine` del OPF, con un párrafo por `<p>` separado por línea en blanco, y sin notas al pie, índices ni portadillas (`nav`, `toc`, elementos con `epub:type="footnote"`).

- [ ] **Step 1: Write the failing tests**

```python
def test_epub_respeta_orden_y_parrafos(epub_minimo):  # spine: cap2 antes que cap1
    t = leer_archivo("libro.epub", epub_minimo)
    assert t.index("Segundo capítulo") < t.index("Primer capítulo")
    assert "\n\n" in t and "<p>" not in t

def test_epub_sin_notas_ni_indice(epub_minimo):
    t = leer_archivo("libro.epub", epub_minimo)
    assert "Nota del editor" not in t and "Índice" not in t

def test_epub_corrupto():
    with pytest.raises(ValueError, match="No he podido leer el EPUB"):
        leer_archivo("roto.epub", b"no es un zip")
```

- [ ] **Step 2: Run** `pytest tests/test_textos.py -v -k epub`. Expected: FAIL.
- [ ] **Step 3: Implement** con `zipfile` + `html.parser`. Ruta del OPF desde `META-INF/container.xml`.
- [ ] **Step 4: Run** `pytest tests/test_textos.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: lectura de EPUB`

### Task 6: Métricas y rasgos

**Files:**
- Create: `detectame/rasgos.yaml`, `detectame/metricas.py`
- Test: `tests/test_metricas.py`

**Interfaces:**
- Consumes: `Tramo`, `dividir_en_frases`, `dividir_en_parrafos`, `contar_palabras` (Tarea 2).
- Produces:
  - `@dataclass class Rasgo: id: str; nombre: str; descripcion: str; patrones: list[str]`; `def cargar_rasgos(ruta: Path | None = None) -> list[Rasgo]`.
  - `@dataclass class Coincidencia: rasgo_id: str; tramo: Tramo`; `def buscar_rasgos(texto: str, rasgos: list[Rasgo]) -> list[Coincidencia]`.
  - `METRICAS = ("variacion_frases", "riqueza_lexica", "inicios_repetidos", "longitud_media_frase")`.
  - `@dataclass class MetricasParrafo: tramo: Tramo; palabras: int; valores: dict[str, float]` (claves = `METRICAS`); `def calcular_metricas(texto: str, min_palabras: int = 40) -> list[MetricasParrafo]` (los párrafos con menos de `min_palabras` se agrupan con el siguiente para que la métrica tenga sentido; el tramo resultante abarca ambos).

- [ ] **Step 1: Write the failing tests**

```python
def test_variacion_baja_en_frases_uniformes():
    uniforme = "Esta frase tiene seis palabras exactas. " * 8
    variado = "Corta. Esta otra se alarga bastante más de lo razonable para una frase. Sí. " * 3
    v = lambda t: calcular_metricas(t, min_palabras=1)[0].valores["variacion_frases"]
    assert v(uniforme) < v(variado)

def test_parrafos_cortos_se_agrupan():
    t = "Hola.\n\nAdiós.\n\n" + "Palabra suelta aquí. " * 20
    ms = calcular_metricas(t, min_palabras=40)
    assert len(ms) == 1 and t[ms[0].tramo.inicio:ms[0].tramo.fin].startswith("Hola.")

def test_todas_las_metricas_presentes():
    assert set(calcular_metricas("Una frase. " * 30)[0].valores) == set(METRICAS)

def test_rasgo_no_solo_sino_tambien():
    c = buscar_rasgos("No solo es útil, sino también necesario.", cargar_rasgos())
    assert "no_solo_sino" in {x.rasgo_id for x in c}

def test_rasgos_yaml_tiene_los_basicos():
    ids = {r.id for r in cargar_rasgos()}
    assert {"no_solo_sino", "trio_adjetivos", "cierre_moralizante", "muletillas_conectores",
            "tapiz_y_metaforas_huecas", "inicios_repetidos"} <= ids
```

- [ ] **Step 2: Run** `pytest tests/test_metricas.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** `variacion_frases` = coeficiente de variación de la longitud de frase en palabras; `riqueza_lexica` = MATTR con ventana de 50 palabras (o la longitud del párrafo si es menor); `inicios_repetidos` = proporción de frases cuya primera palabra coincide con la de la anterior; `longitud_media_frase` en palabras. `rasgos.yaml`: los seis ids del test y los que el implementador saque de *Wikipedia:Signs of AI writing* adaptados al español, cada uno con nombre, descripción y patrones regex donde se puedan expresar. Aviso en la cabecera: la ironía, las enumeraciones absurdas y las frases cortas deliberadas no son rasgos.
- [ ] **Step 4: Run** `pytest tests/test_metricas.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: métricas por párrafo y rasgos`

### Task 7: Base de referencia (el alimentador por dentro)

**Files:**
- Create: `detectame/referencia.py`
- Modify: `.gitignore` (añadir `datos/`)
- Test: `tests/test_referencia.py`

**Interfaces:**
- Consumes: `leer_archivo`, `contar_palabras` (Tareas 2 y 5), `calcular_metricas`, `buscar_rasgos`, `cargar_rasgos`, `METRICAS` (Tarea 6).
- Produces:
  - `CAPAS_HUMANAS = ("clasicos", "moderna", "propia")`; `CAPA_CONTROL = "ia_control"`; `ANIO_CORTE = 2022`; `PALABRAS_MINIMAS = 200_000`.
  - `@dataclass class Libro: id: int; autor: str; titulo: str; anio: int; capa: str; ruta: str; palabras: int; huella: str`.
  - `class LibroRechazado(ValueError)`.
  - `class BaseReferencia:` `__init__(self, ruta: Path)` (crea el SQLite si no existe); `alimentar(self, ruta_archivo: Path, autor: str, titulo: str, anio: int, capa: str) -> Libro`; `libros(self) -> list[Libro]`; `quitar(self, libro_id: int) -> None`; `recalcular(self) -> list[str]` (devuelve avisos de archivos que ya no están); `palabras(self, capas: tuple[str, ...] = CAPAS_HUMANAS) -> int`; `percentil(self, metrica: str, valor: float, capa: str | None = None) -> float | None` (porcentaje de párrafos de la capa, o de todas las humanas si `None`, con valor ≤ `valor`; `None` si esa capa no tiene párrafos); `frecuencia(self, rasgo_id: str, capa: str | None = None) -> tuple[int, int] | None` (apariciones, palabras).
  - `@dataclass class Propuesta: archivo: str; autor: str | None; titulo: str | None; anio: int | None; aviso: str | None`; `def proponer_metadatos(nombre_archivo: str, datos: bytes) -> Propuesta` (EPUB: `dc:creator`, `dc:title`, año de `dc:date`; si no, nombre tipo `Autor - Título (Año).ext`; si el año sale de `dc:date` y es ≥ 2022, `aviso = "La fecha del EPUB puede ser la de la edición digital; pon el año de la obra."`).
  - Esquema: tablas `libros`, `parrafos(libro_id, palabras, <una columna por métrica>)`, `rasgos(libro_id, rasgo_id, apariciones)`. **Ninguna columna guarda texto de los libros** salvo autor, título y ruta.

- [ ] **Step 1: Write the failing tests**

```python
def test_rechaza_2022_en_moderna(base, libro_txt):
    with pytest.raises(LibroRechazado, match="anterior a 2022"):
        base.alimentar(libro_txt, "X", "Y", 2022, "moderna")

def test_admite_2023_en_propia(base, libro_txt):
    assert base.alimentar(libro_txt, "Autor", "Mío", 2023, "propia").capa == "propia"

def test_capa_desconocida(base, libro_txt):
    with pytest.raises(LibroRechazado, match="Capa"):
        base.alimentar(libro_txt, "X", "Y", 1900, "otra")

def test_duplicado_no_cuenta_dos_veces(base, libro_txt, tmp_path):
    base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    copia = tmp_path / "copia.txt"; copia.write_bytes(libro_txt.read_bytes())
    with pytest.raises(LibroRechazado, match="ya está en la base"):
        base.alimentar(copia, "Galdós", "Miau", 1888, "clasicos")

def test_no_guarda_texto(base, libro_txt):
    base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    volcado = "\n".join(sqlite3.connect(base.ruta).iterdump())
    assert FRASE_UNICA_DEL_LIBRO not in volcado

def test_percentil_y_capas(base_con_dos_capas):
    p = base_con_dos_capas.percentil("variacion_frases", 0.0)
    assert 0 <= p <= 5
    assert base_con_dos_capas.percentil("variacion_frases", 0.0, capa="propia") is None  # capa vacía

def test_control_no_cuenta_como_humano(base, libro_txt):
    base.alimentar(libro_txt, "Claude", "Control", 2026, "ia_control")
    assert base.palabras() == 0 and base.palabras(("ia_control",)) > 0

def test_propuesta_desde_nombre():
    p = proponer_metadatos("Benito Pérez Galdós - Miau (1888).txt", b"texto")
    assert (p.autor, p.titulo, p.anio, p.aviso) == ("Benito Pérez Galdós", "Miau", 1888, None)

def test_propuesta_epub_con_fecha_de_edicion(epub_con_fecha_2015):
    p = proponer_metadatos("miau.epub", epub_con_fecha_2015)
    assert p.anio == 2015 and "edición digital" not in (p.aviso or "")  # 2015 < 2022: sin aviso
    p2 = proponer_metadatos("miau.epub", epub_con_fecha(2023))
    assert "edición digital" in p2.aviso

def test_quitar_y_recalcular(base, libro_txt):
    l = base.alimentar(libro_txt, "Galdós", "Miau", 1888, "clasicos")
    libro_txt.unlink()
    assert any("Miau" in a for a in base.recalcular())
    base.quitar(l.id); assert base.libros() == []
```

- [ ] **Step 2: Run** `pytest tests/test_referencia.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** con `sqlite3`. `ia_control` admite cualquier año. Huella = SHA-256 del texto extraído normalizado (minúsculas, espacios colapsados). Mensajes en español: «Para la capa "moderna" el libro tiene que ser anterior a 2022.», «Capa desconocida: …», «Ese libro ya está en la base.» Percentiles calculados en SQL (`COUNT … WHERE col <= ?`).
- [ ] **Step 4: Run** `pytest tests/test_referencia.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: base de referencia del alimentador`

### Task 8: Comparador (las cifras de cada motivo)

**Files:**
- Create: `detectame/comparador.py`
- Test: `tests/test_comparador.py`

**Interfaces:**
- Consumes: `BaseReferencia`, `PALABRAS_MINIMAS`, `CAPAS_HUMANAS`, `CAPA_CONTROL` (Tarea 7); `MetricasParrafo`, `Coincidencia`, `Rasgo` (Tarea 6).
- Produces:
  - `@dataclass class Evidencia: tramo: Tramo; tipo: Literal["metrica", "rasgo"]; clave: str; valor: float; percentil: float | None; percentil_por_capa: dict[str, float | None]; frecuencia_texto: float | None; frecuencia_base: float | None; parecido_control: bool | None; texto: str`.
  - `def comparar(metricas: list[MetricasParrafo], coincidencias: list[Coincidencia], rasgos: list[Rasgo], palabras_texto: int, base: BaseReferencia) -> tuple[list[Evidencia], list[str]]` (evidencias y avisos).
  - `UMBRAL_PERCENTIL = 5.0` (una métrica es evidencia si su percentil es ≤ 5 o ≥ 95 en la base humana); `FACTOR_RASGO = 3.0`.

- [ ] **Step 1: Write the failing tests**

```python
def test_base_pequena_avisa_y_no_compara(base_pequena):
    ev, avisos = comparar(metricas_uniformes(), [], cargar_rasgos(), 300, base_pequena)
    assert ev == [] and "Base de referencia pequeña" in avisos[0]

def test_metrica_extrema_da_evidencia_con_cifras(base_grande):
    [e] = [e for e in comparar(metricas_uniformes(), [], cargar_rasgos(), 300, base_grande)[0] if e.tipo == "metrica"]
    assert e.percentil <= 5 and "%" in e.texto and "clásicos" in e.texto

def test_rasgo_habitual_en_la_base_no_es_evidencia(base_donde_no_solo_es_comun):
    c = [Coincidencia("no_solo_sino", Tramo(0, 10, "No solo..."))]
    ev, _ = comparar([], c, cargar_rasgos(), 3000, base_donde_no_solo_es_comun)
    assert ev == []

def test_rasgo_frecuente_es_evidencia(base_donde_no_solo_es_raro):
    c = [Coincidencia("no_solo_sino", Tramo(0, 10, "No solo..."))] * 2
    [e] = comparar([], c, cargar_rasgos(), 300, base_donde_no_solo_es_raro)[0]
    assert e.frecuencia_texto > 3 * e.frecuencia_base and "palabras" in e.texto

def test_capa_vacia_no_aparece_en_el_texto(base_sin_propia):
    [e] = [e for e in comparar(metricas_uniformes(), [], cargar_rasgos(), 300, base_sin_propia)[0] if e.tipo == "metrica"]
    assert "tus libros" not in e.texto
```

- [ ] **Step 2: Run** `pytest tests/test_comparador.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Frecuencias por 10.000 palabras. `parecido_control` = el valor está más cerca de la mediana de `ia_control` que de la mediana humana (`None` si no hay capa de control). `texto` es la frase exacta, generada por código y no por Claude, con este molde: «{nombre de la métrica en español}: {valor legible}. Solo el {p} % de los párrafos humanos de tu base es tan {extremo} (clásicos {pc} %, moderna {pm} %, tus libros {pp} %).» Para rasgos: «"{nombre del rasgo}" aparece {n} veces en {palabras} palabras; en tu base, una vez cada {k} palabras.» Las capas vacías se omiten. Números con formato español (coma decimal, punto de millar).
- [ ] **Step 4: Run** `pytest tests/test_comparador.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: comparador con la base de referencia`

### Task 9: Lector Claude con citas y cifras verificadas

**Files:**
- Create: `detectame/claude_lector.py`
- Test: `tests/test_claude_lector.py`

**Interfaces:**
- Consumes: `Tramo` (Tarea 2), `Rasgo` (Tarea 6), `Evidencia` (Tarea 8).
- Produces:
  - Pydantic: `class Hallazgo(BaseModel): cita: str; rasgos: list[str]; explicacion: str; sugerencia: str | None; intensidad: Literal[1, 2, 3]`; `class LecturaClaude(BaseModel): lectura_global: Literal["probablemente IA", "mixto", "probablemente humano"]; resumen: str; hallazgos: list[Hallazgo]`.
  - `@dataclass class HallazgoVerificado: tramo: Tramo; rasgos: list[str]; opinion_del_modelo: bool; explicacion: str; sugerencia: str | None; intensidad: int; evidencias: list[Evidencia]`; `@dataclass class LecturaVerificada: lectura_global: str; resumen: str; hallazgos: list[HallazgoVerificado]; descartados: int; error: str | None`.
  - `class LecturaFallida(Exception)`; `def leer_con_claude(texto: str, evidencias: list[Evidencia], contexto_pangram: list[dict], modo: Literal["corrector", "juez"], rasgos: list[Rasgo], cliente: anthropic.Anthropic, modelo: str) -> LecturaClaude`.
  - `def verificar(texto: str, lectura: LecturaClaude, ids_rasgos: set[str], evidencias: list[Evidencia]) -> LecturaVerificada`.

- [ ] **Step 1: Write the failing tests**

```python
def test_cita_inexistente_se_descarta():
    l = lectura([hallazgo("esto no está")])
    v = verificar("Otro texto distinto.", l, {"no_solo_sino"}, [])
    assert v.hallazgos == [] and v.descartados == 1

def test_cita_con_comillas_distintas_se_encuentra():
    texto = "Le dijo «no vuelvas» y cerró la puerta."
    [h] = verificar(texto, lectura([hallazgo('dijo "no vuelvas"')]), {"no_solo_sino"}, []).hallazgos
    assert texto[h.tramo.inicio:h.tramo.fin] == "dijo «no vuelvas»"

def test_rasgo_desconocido_marca_opinion():
    [h] = verificar("Hola mundo.", lectura([hallazgo("Hola", rasgos=["inventado"])]), {"no_solo_sino"}, []).hallazgos
    assert h.opinion_del_modelo and h.rasgos == []

def test_evidencias_se_adjuntan_por_solapamiento():
    texto = "Primera frase. Segunda frase."
    ev = evidencia(Tramo(0, 14, "Primera frase."))
    [h] = verificar(texto, lectura([hallazgo("Primera")]), set(), [ev]).hallazgos
    assert h.evidencias == [ev]

def test_cifra_inventada_en_la_explicacion_se_quita():
    texto = "Primera frase."
    ev = evidencia(Tramo(0, 14, texto), texto_cifras="Solo el 2 % ...")
    h0 = hallazgo("Primera", explicacion="Solo el 7 % de los párrafos humanos es así.")
    [h] = verificar(texto, lectura([h0]), set(), [ev]).hallazgos
    assert "7 %" not in h.explicacion

def test_refusal_lanza_lectura_fallida():
    with pytest.raises(LecturaFallida, match="rechaz"):
        leer_con_claude("texto", [], [], "corrector", cargar_rasgos(), cliente_falso(stop_reason="refusal"), "claude-opus-5-5")

def test_peticion_usa_salida_estructurada_y_fallbacks():
    cliente = cliente_falso(stop_reason="end_turn", texto=LECTURA_JSON_VALIDA)
    leer_con_claude("texto", [], [], "juez", cargar_rasgos(), cliente, "claude-opus-5-5")
    kw = cliente.beta.messages.create.call_args.kwargs
    assert kw["output_config"]["format"]["type"] == "json_schema" and kw["fallbacks"] == "default"
    assert "thinking" not in kw and kw["model"] == "claude-opus-5-5"
```

- [ ] **Step 2: Run** `pytest tests/test_claude_lector.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `leer_con_claude`: `client.beta.messages.create(model=modelo, max_tokens=16000, betas=["server-side-fallback-2026-07-01"], fallbacks="default", output_config={"effort": "high", "format": {"type": "json_schema", "schema": <esquema de LecturaClaude con additionalProperties: false>}}, system=..., messages=[...])`. El system prompt va en español e incluye los rasgos (id, nombre, descripción). Le ordena citar literalmente, no inventar cifras, apoyar cada hallazgo en las evidencias dadas cuando las haya y respetar el estilo irónico del autor. En modo corrector, `sugerencia` es una pista de una línea; en modo juez es `null`. El mensaje de usuario lleva el texto, las evidencias (su `texto` y su tramo) y las ventanas de Pangram del bloque. Comprobar `stop_reason` (`refusal` → «Claude ha rechazado analizar este bloque»; `max_tokens` → «respuesta cortada») y validar con `LecturaClaude.model_validate_json`; si falla, `LecturaFallida`.
  - `verificar`: citas buscadas sobre una versión normalizada (comillas tipográficas → rectas, rayas y guiones → `-`, espacios múltiples y no separables → uno) con tabla de posiciones de vuelta al original. Evidencias adjuntas = las que se solapan con el tramo. Cualquier frase de la explicación que contenga una cifra (`\d`) que no figure en el `texto` de una evidencia adjunta se elimina, porque las cifras solo las pone el código.
- [ ] **Step 4: Run** `pytest tests/test_claude_lector.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: lector Claude con citas y cifras verificadas`

### Task 10: Veredicto

**Files:**
- Create: `detectame/veredicto.py`
- Test: `tests/test_veredicto.py`

**Interfaces:**
- Consumes: `ResultadoPangram` (Tarea 3), `LecturaVerificada` (Tarea 9).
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

### Task 11: Orquestación del análisis

**Files:**
- Create: `detectame/analisis.py`
- Test: `tests/test_analisis.py`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: `@dataclass class Presupuesto: palabras: int; bloques: int; usa_pangram: bool; coste_claude_estimado_eur: float`; `def presupuestar(texto: str, ajustes: Ajustes) -> Presupuesto` (tokens ≈ palabras × 1,6; precio de entrada y salida de la tabla de modelos, salida estimada 1.500 tokens por bloque; aviso de que es aproximado); `@dataclass class Informe: modo: str; texto: str; palabras: int; veredicto: Veredicto; ventanas: list[VentanaPangram]; hallazgos: list[HallazgoVerificado]; evidencias: list[Evidencia]; metricas: list[MetricasParrafo]; avisos: list[str]; fecha: str`; `@dataclass class Dependencias: pangram: PangramText | None; claude: anthropic.Anthropic; ajustes: Ajustes; base: BaseReferencia; rasgos: list[Rasgo]`; `def analizar(texto: str, modo: Literal["corrector", "juez"], deps: Dependencias) -> Informe` (lanza `TextoCorto` por debajo de 80 palabras).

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

def test_aviso_de_base_pequena_llega_al_informe():
    inf = analizar(parrafos(n=3, palabras=60), "corrector", deps_falsas(base_vacia=True))
    assert any("Base de referencia pequeña" in a for a in inf.avisos)

def test_evidencias_sin_hallazgo_tambien_se_muestran():
    inf = analizar(parrafos(n=3, palabras=60), "juez", deps_falsas(evidencias_fijas=1, claude_sin_hallazgos=True))
    assert len(inf.evidencias) == 1

def test_sin_pangram_no_llama():
    inf = analizar(parrafos(n=3, palabras=60), "juez", deps_falsas(sin_pangram=True))
    assert inf.veredicto.fuente == "respaldo"
```

- [ ] **Step 2: Run** `pytest tests/test_analisis.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `analizar`. `trocear` → por bloque: Pangram (si hay; al primer `PangramNoDisponible` deja de llamarlo en los siguientes) → `calcular_metricas` + `buscar_rasgos` → `comparar` con la base → Claude con las evidencias y las ventanas del bloque → `verificar` → desplazar todos los tramos (hallazgos, evidencias, ventanas) al texto completo. Los avisos de `comparar` se añaden una sola vez a `Informe.avisos`. El porcentaje global con Pangram es la media de `fraction_ai` ponderada por palabras. La lectura global de Claude es la categoría más frecuente ponderada por palabras.
- [ ] **Step 4: Run** `pytest tests/test_analisis.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: orquestación del análisis por bloques`

### Task 12: Servidor web y página (corrector, juez y alimentar)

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
  - `POST /api/informe.pdf` `{"informe": Informe}` → `application/pdf` (se conecta en la Tarea 13)
  - `GET /api/libros` → lista de `Libro` y palabras por capa
  - `POST /api/proponer` (multipart, varios `archivos`) → lista de `Propuesta` (los formatos no admitidos vuelven con `aviso = "Formato no admitido: …"`)
  - `POST /api/alimentar` (multipart `archivo`, `autor`, `titulo`, `anio`, `capa`) → `Libro` (422 con `{"error"}` si `LibroRechazado`). La página lo llama una vez por archivo de la tabla revisada y muestra el resultado de cada uno. Antes de alimentar, guarda el archivo tal cual en la carpeta local `biblioteca/` (fuera de git), que es la ruta que recuerda la base.
  - `DELETE /api/libros/{id}` → 204 (borra también su copia de `biblioteca/`)
  - `POST /api/recalcular` → `{"avisos": [...]}`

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
def test_alimentar_rechaza_2022(cliente, txt_ejemplo):
    r = cliente.post("/api/alimentar", files={"archivo": ("a.txt", txt_ejemplo)},
                     data={"autor": "X", "titulo": "Y", "anio": "2022", "capa": "moderna"})
    assert r.status_code == 422 and "anterior a 2022" in r.json()["error"]
def test_alimentar_y_listar(cliente, txt_ejemplo):
    cliente.post("/api/alimentar", files={"archivo": ("a.txt", txt_ejemplo)},
                 data={"autor": "Galdós", "titulo": "Miau", "anio": "1888", "capa": "clasicos"})
    assert [l["titulo"] for l in cliente.get("/api/libros").json()["libros"]] == ["Miau"]
def test_subir_docx(cliente, docx_ejemplo):
    assert "Érase" in cliente.post("/api/leer", files={"archivo": ("a.docx", docx_ejemplo)}).json()["texto"]
```

- [ ] **Step 2: Run** `pytest tests/test_web.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Tres pestañas: Corrector, Juez y Alimentar. **Alimentar**: zona para soltar archivos o **una carpeta entera con subcarpetas** (`<input type="file" webkitdirectory multiple>` y arrastrar carpeta), tabla editable con las propuestas de autor/título/año (filas con aviso resaltadas), capa elegida una vez para todo el lote, barra de progreso por archivo, campos autor/título/año/capa (con una línea que explique cada capa y el corte de 2022), tabla de libros con palabras y botón «Quitar», contador de palabras por capa con aviso mientras la base no llegue a 200.000 palabras humanas, y botón «Recalcular». La pantalla de análisis:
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
  Antes de analizar se muestra el presupuesto y se pide confirmar. En el panel del fragmento, **primero las cifras** (`Evidencia.texto`, tal cual) y después la explicación de Claude; las evidencias que no caen en ningún hallazgo también se subrayan y se listan. En modo corrector el texto se puede editar en la página (`contenteditable`); «Reanalizar» manda el texto entero otra vez. En modo juez, debajo del texto: lista de pruebas (cita, rasgos, explicación, puntuación Pangram de la ventana) y un apartado «Indicios no confirmados por Pangram» para los hallazgos que caen en ventanas con puntuación < 0,5. Un hallazgo es «solo Claude» si su ventana Pangram tiene puntuación < 0,5. La intensidad del subrayado es el máximo entre la del hallazgo y la de su ventana (≥ 0,8 → 3, ≥ 0,5 → 2, si no → 1), salvo en los «solo Claude», que van siempre en 1. JS sin dependencias externas; colores con variables CSS y modo oscuro.
- [ ] **Step 4: Run** `pytest tests/test_web.py -v`. Expected: PASS.
- [ ] **Step 5: Manual check** `uvicorn detectame.web:app --host 127.0.0.1 --port 8765` con dependencias falsas (`DETECTAME_FALSO=1`). Abrir la página con Playwright y hacer captura de los dos modos. Expected: subrayados visibles, panel lateral relleno al pulsar un fragmento.
- [ ] **Step 6: Commit** `feat: servidor web y página de los dos modos`

### Task 13: Informe PDF del modo juez

**Files:**
- Create: `detectame/informe_pdf.py`, `detectame/fuentes/DejaVuSans.ttf`, `detectame/fuentes/DejaVuSans-Bold.ttf` (licencia libre; incluir `LICENSE-DejaVu.txt`)
- Modify: `detectame/web.py` (ruta `/api/informe.pdf`)
- Test: `tests/test_informe_pdf.py`

**Interfaces:**
- Consumes: `Informe` (Tarea 11).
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
- [ ] **Step 3: Implement** con fpdf2 y DejaVu (para «», rayas y tildes). Contenido: título, fecha, palabras, veredicto, fuente y avisos; las pruebas con cita, cifras de la base (`Evidencia.texto`), rasgos, explicación y puntuación; el tamaño de la base usada (palabras por capa); los indicios no confirmados; y como nota final: «Ningún detector es infalible. Este informe es un indicio, no una prueba concluyente.»
- [ ] **Step 4: Run** `pytest tests/test_informe_pdf.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: informe PDF del modo juez`

### Task 14: Lanzador para Windows y manual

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
- [ ] **Step 3: Implement.** `iniciar.bat`: si no existe `.venv`, `py -3 -m venv .venv` e instalar `requirements.txt`; si no existe `.env`, copiar `.env.ejemplo`, abrirlo en el Bloc de notas y avisar; después, `.venv\Scripts\python -m detectame`. `README.md` en español para alguien que no programa: cómo conseguir las dos claves, cómo alimentar la base (dónde descargar clásicos legalmente: Biblioteca Virtual Miguel de Cervantes y Project Gutenberg; el corte de 2022; la capa de control con `scripts/generar_textos_ia.py`), el doble clic, qué significa cada modo y qué limitaciones tiene.
- [ ] **Step 4: Run** `pytest -v` (toda la batería). Expected: todo en verde.
- [ ] **Step 5: Commit** `feat: lanzador para Windows y manual`

---

> **Orden de ejecución tras añadir el detector propio:** 1, 2, 5, 6, 7, **15**, 8, **16**, 3, 4, 9, 10, 11, 12, 13, 14. Las tareas 15 y 16 se añadieron después y llevan número alto solo para no renumerar el resto.

### Task 15: Rasgos por grupo de párrafos en la base

**Files:**
- Modify: `detectame/referencia.py`
- Test: `tests/test_referencia.py`

**Interfaces:**
- Consumes: `BaseReferencia` (Tarea 7), `buscar_rasgos`, `calcular_metricas` (Tarea 6).
- Produces: tabla `parrafos_rasgos(parrafo_id, rasgo_id, apariciones)` (solo filas con apariciones > 0, `ON DELETE CASCADE`) rellenada en `alimentar` y `recalcular`. Cada coincidencia se asigna al grupo de párrafos que contiene su inicio. `def filas_entrenamiento(self) -> tuple[list[dict[str, float]], list[int], list[int], list[str]]`: rasgos por grupo (las claves de `METRICAS` más `rasgo:<id>` con la frecuencia por 1.000 palabras), etiquetas (0 humano, 1 `ia_control`), `libro_id` de cada grupo y capa de cada grupo. `def fuentes_control(self) -> set[str]` devuelve los autores distintos de `ia_control`. Una base creada con la Tarea 7 se migra sola al abrirla: crea la tabla y avisa de que conviene pulsar «Recalcular».

- [ ] **Step 1: Write the failing tests**

```python
def test_rasgos_por_parrafo_suman_lo_del_libro(base, libro_con_rasgos):
    l = base.alimentar(libro_con_rasgos, "X", "Y", 1990, "moderna")
    X, y, libros, capas = base.filas_entrenamiento()
    total = sum(f.get("rasgo:no_solo_sino", 0) * 0 + 1 for f in X if f.get("rasgo:no_solo_sino"))
    assert base.frecuencia("no_solo_sino", "moderna")[0] == contar_en_tabla(base, "no_solo_sino")
    assert set(y) == {0} and set(libros) == {l.id} and set(capas) == {"moderna"}

def test_control_etiqueta_uno_y_fuentes(base, libro_txt, otro_txt):
    base.alimentar(libro_txt, "ChatGPT", "c1", 2025, "ia_control")
    base.alimentar(otro_txt, "Gemini", "c2", 2025, "ia_control")
    assert base.fuentes_control() == {"ChatGPT", "Gemini"}
    assert set(base.filas_entrenamiento()[1]) == {1}

def test_migracion_de_base_antigua(tmp_path, base_formato_tarea7):
    b = BaseReferencia(base_formato_tarea7)
    assert "Recalcular" in " ".join(b.avisos_apertura)
```

- [ ] **Step 2: Run** `pytest tests/test_referencia.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** `avisos_apertura: list[str]` es atributo de `BaseReferencia`.
- [ ] **Step 4: Run** `pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: rasgos por grupo de párrafos para entrenar`

### Task 16: Detector propio (clasificador entrenado con la base)

**Files:**
- Create: `detectame/detector.py`
- Modify: `requirements.txt` (`scikit-learn`, `joblib`, versiones fijadas)
- Test: `tests/test_detector.py`

**Interfaces:**
- Consumes: `BaseReferencia.filas_entrenamiento`, `fuentes_control`, `palabras` (Tareas 7 y 15); `MetricasParrafo`, `Coincidencia` (Tarea 6).
- Produces:
  - `PALABRAS_HUMANAS_MIN = 200_000`; `PALABRAS_CONTROL_MIN = 30_000`; `FUENTES_CONTROL_MIN = 3`.
  - `@dataclass class Medicion: aciertos: float; falsos_positivos_humanos: float; falsos_positivos_propios: float | None; aciertos_ia: float; grupos: int; fecha: str; palabras_base: int`.
  - `@dataclass class Contribucion: clave: str; nombre: str; peso: float` (porcentaje del empuje total hacia IA).
  - `@dataclass class Prediccion: tramo: Tramo; probabilidad_ia: float; contribuciones: list[Contribucion]; texto: str`.
  - `def puede_entrenar(base) -> tuple[bool, str]` (el motivo en español cuando no se puede, p. ej. «Faltan 12.000 palabras de IA de control» o «Hacen falta textos de al menos 3 IA distintas; hay 2»).
  - `def entrenar(base, ruta_modelo: Path) -> Medicion` (guarda `modelo.joblib` y `modelo.json` con la medición y el número de palabras de la base).
  - `class Detector:` `cargar(ruta_modelo) -> Detector | None`; `medicion: Medicion`; `necesita_reentreno(base) -> bool` (la base ha crecido > 10 %); `predecir(metricas: list[MetricasParrafo], coincidencias: list[Coincidencia], rasgos: list[Rasgo]) -> list[Prediccion]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_no_entrena_sin_datos(base_pequena):
    ok, motivo = puede_entrenar(base_pequena)
    assert not ok and "palabras" in motivo

def test_exige_tres_fuentes(base_grande_dos_fuentes):
    ok, motivo = puede_entrenar(base_grande_dos_fuentes)
    assert not ok and "3 IA distintas" in motivo

def test_separa_textos_sinteticos_y_mide(base_sintetica, tmp_path):
    # humanos: longitudes de frase muy variables; control: frases uniformes con "cabe destacar"
    m = entrenar(base_sintetica, tmp_path / "modelo.joblib")
    assert m.aciertos > 0.9 and 0 <= m.falsos_positivos_humanos < 0.1
    assert (tmp_path / "modelo.json").exists()

def test_validacion_separa_por_libro(base_sintetica, tmp_path, monkeypatch):
    vistos = espiar_particiones(monkeypatch)
    entrenar(base_sintetica, tmp_path / "m.joblib")
    assert all(not (set(tr) & set(te)) for tr, te in vistos.libros_por_particion)

def test_prediccion_explica_con_porcentajes(detector_entrenado):
    [p] = detector_entrenado.predecir(metricas_uniformes(), [], cargar_rasgos())
    assert p.probabilidad_ia > 0.5 and abs(sum(c.peso for c in p.contribuciones) - 100) < 1e-6 or len(p.contribuciones) <= 3
    assert "% IA" in p.texto and "del peso viene de" in p.texto

def test_reentreno_tras_crecer(detector_entrenado, base_sintetica, libro_extra):
    base_sintetica.alimentar(libro_extra, "X", "Z", 1950, "clasicos")  # +15 %
    assert detector_entrenado.necesita_reentreno(base_sintetica)
```

- [ ] **Step 2: Run** `pytest tests/test_detector.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** `StandardScaler` + `LogisticRegression(class_weight="balanced", max_iter=1000)`. Pesos de muestra por capa: cada capa humana pesa `1 / palabras_de_la_capa`, normalizado para que las tres sumen lo mismo. Las ausentes no cuentan. Validación con `GroupKFold(n_splits=min(5, nº de libros))` agrupando por `libro_id`. El modelo final se entrena con todo. Contribución de cada rasgo = `coef × valor estandarizado`. Solo cuentan las positivas (hacia IA), expresadas como porcentaje de su suma. Se dan las tres mayores. Texto: «{p} % IA. El {w1} % del peso viene de {nombre1}, el {w2} % de {nombre2} y el {w3} % de {nombre3}.» Nombres legibles: los de `rasgos.yaml` y, para las métricas, «la uniformidad de las frases», «la pobreza de vocabulario», «los inicios repetidos» y «la longitud media de frase». Números con formato español.
- [ ] **Step 4: Run** `pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: detector propio entrenado con la base`

### Cambios en tareas posteriores por el detector propio

- **Tarea 10 (Veredicto):** `componer_veredicto(propio: list[Prediccion] | None, pangram: ResultadoPangram | None, lectura: LecturaVerificada, medicion: Medicion | None, nota_parcial=None)`. `Veredicto.fuente` ∈ `{"propio", "pangram", "respaldo"}`. Se añaden `segunda_opinion: float | None` (Pangram cuando la fuente es «propio») y `fiabilidad: str | None`, con la frase de la medición: «Este detector confunde el {fp} % de los párrafos humanos con IA (el {fpp} % de los tuyos).» Discrepancia entre propio y Pangram en extremos opuestos (≥ 0,70 frente a ≤ 0,30). Tests nuevos: el propio manda cuando existe; Pangram es solo segunda opinión; respaldo sin ninguno de los dos.
- **Tarea 11 (Orquestación):** `Dependencias` añade `detector: Detector | None`. Por bloque se calcula `detector.predecir(...)`. Las `Prediccion` se desplazan al texto completo y van en `Informe.predicciones`. El porcentaje global es la media ponderada por palabras.
- **Tarea 12 (Web):** `POST /api/entrenar` → `Medicion` (422 con el motivo de `puede_entrenar`); `GET /api/libros` incluye `puede_entrenar`, `necesita_reentreno` y la última `Medicion`. La pestaña Alimentar tiene el botón «Entrenar» y muestra la medición. En el panel del fragmento, el orden es: la frase de la predicción, las cifras del comparador y la explicación de Claude.
- **Tarea 13 (PDF):** incluye la fiabilidad medida del detector y, si existe, la segunda opinión de Pangram.

### Cambios por libros completos (spec §7.7)

- **Tarea 2 (ya hecha) + Tarea 11:** añadir `def detectar_capitulos(texto: str) -> list[Tramo]` en `textos.py`. Encabezados: líneas aisladas que empiezan por «Capítulo»/«CAPÍTULO» + número o romano, un romano solo, un número con punto solo, o una línea corta en mayúsculas entre líneas en blanco. Si no hay ninguno, un único capítulo. `Informe` añade `capitulos: list[ResumenCapitulo]` (`tramo`, `titulo`, `porcentaje_ia`, `hallazgos: int`) y `nivel: Literal["rapido", "completo"]`. `analizar(..., nivel, progreso: Callable[[int, int], None] | None = None)`. En nivel rápido no se llama a Claude ni a Pangram. En completo los bloques se procesan con `ThreadPoolExecutor(max_workers=4)` y se recomponen en su orden. Tests: un libro sintético de 20 bloques en nivel rápido no llama a Claude; el progreso se notifica 20 veces; el orden de los hallazgos es el del texto aunque los bloques terminen desordenados; los capítulos se detectan en un texto con «Capítulo I» … «Capítulo III».
- **Tarea 12:** `POST /api/analizar` devuelve `{"tarea": id}` al instante. `GET /api/tareas/{id}` → `{"estado": "en_curso"|"hecho"|"error", "hecho": n, "total": m, "informe"?: Informe, "error"?: str}`. Las tareas viven en memoria mientras el servidor está encendido. La página guarda el id en `localStorage` para retomarlo al volver. Selector de nivel. Índice lateral de capítulos con su porcentaje y botones «siguiente/anterior fragmento sospechoso». El texto se pinta por capítulos bajo demanda para que una novela entera no atasque el navegador. Tests: la tarea pasa a `hecho` y devuelve el informe; un error en el análisis da `estado: "error"` con el mensaje en español.
- **Tarea 13:** el PDF de un libro lleva la tabla por capítulos y las pruebas agrupadas por capítulo.

### Task 17: Humanizador con control de calidad (spec §7.8)

> Se ejecuta después de la Tarea 16 y de la 9, antes de la 10.

**Files:**
- Create: `detectame/humanizador.py`, `detectame/voz.py`, `detectame/datos/es_ES.dic.txt` (lista de palabras derivada del diccionario Hunspell es_ES de LibreOffice, licencia LGPL/MPL; incluir el aviso de licencia en `detectame/datos/LICENCIA-diccionario.txt`)
- Test: `tests/test_voz.py`, `tests/test_humanizador.py`

**Interfaces:**
- Consumes: `BaseReferencia` (Tareas 7 y 15), `calcular_metricas`, `buscar_rasgos`, `cargar_rasgos` (Tarea 6), `Detector` (Tarea 16), `Evidencia` (Tarea 8), `leer_archivo`, `dividir_en_parrafos` (Tarea 2) y el cliente Anthropic (patrón de la Tarea 9).
- Produces:
  - `voz.py`: `@dataclass class PerfilVoz: longitudes_frase: list[int]; inicios_frecuentes: list[str]; rasgos_por_10000: dict[str, float]; rasgos_nunca: list[str]; proporcion_dialogo: float; palabras: int`; `def perfil_de_voz(base: BaseReferencia) -> PerfilVoz | None` (capa «propia»; `None` si no hay libros propios); `def muestras_propias(base: BaseReferencia, fragmento: str, n: int = 3) -> list[str]` (párrafos de los archivos de `biblioteca/` de la capa «propia» con mayor coeficiente de Jaccard de vocabulario, sin palabras vacías, frente al fragmento; los párrafos de menos de 40 palabras no cuentan).
  - `humanizador.py`: `@dataclass class Alternativa: texto: str; prob_antes: float | None; prob_despues: float | None; resumen_cifras: str; veredicto_juez: dict[str, bool]`; `@dataclass class ResultadoHumanizar: alternativas: list[Alternativa]; descartadas: dict[str, int]; aviso: str | None` (motivo del descarte → número de alternativas, p. ej. `{"cifras": 1, "sentido": 2, "trampas": 0}`); `def proponer(fragmento: Tramo, texto: str, evidencias: list[Evidencia], deps: Dependencias) -> ResultadoHumanizar`; `def pasa_cifras(...)`, `def pasa_trampas(alternativa: str, original: str, diccionario: set[str]) -> tuple[bool, str]`, `def juzgar_sentido(original: str, alternativa: str, cliente, modelo) -> dict[str, bool]`.
  - Constantes: `MEJORA_MINIMA = 0.15`, `VARIACION_LONGITUD_MAX = 0.40`, `ALTERNATIVAS_PEDIDAS = 4`, `ALTERNATIVAS_MOSTRADAS = 3`.

- [ ] **Step 1: Write the failing tests**

```python
def test_perfil_de_voz_sin_libros_propios(base_sin_propia):
    assert perfil_de_voz(base_sin_propia) is None

def test_muestras_propias_por_vocabulario(base_con_propia_en_biblioteca):
    [m] = muestras_propias(base_con_propia_en_biblioteca, "El jefe llamó a Antonio a su despacho", n=1)
    assert "despacho" in m

def test_trampas_palabra_inventada():
    ok, motivo = pasa_trampas("Era un día esplendoroficante.", "Era un día espléndido.", {"era", "un", "día", "espléndido"})
    assert not ok and "diccionario" in motivo

def test_trampas_respeta_nombres_y_palabras_del_original():
    dic = {"llegó", "tarde"}
    assert pasa_trampas("Antonio llegó tarde.", "Antonio llegó tarde otra vez.", dic)[0]

def test_trampas_homoglifos_y_signos():
    assert not pasa_trampas("Hоla", "Hola", {"hola"})[0]          # 'о' cirílica
    assert not pasa_trampas("¿Vienes", "¿Vienes?", {"vienes"})[0]

def test_filtro_cifras_descarta_si_no_mejora(deps_falsas_detector):
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=["igual de uniforme"], mejora=0.05))
    assert r.alternativas == [] and r.descartadas["cifras"] == 1
    assert r.aviso == "No he encontrado una alternativa que mejore sin traicionar el texto."

def test_filtro_cifras_descarta_si_introduce_rasgo(deps_falsas_detector):
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=["En definitiva, cabe destacar que..."], mejora=0.5))
    assert r.descartadas["cifras"] == 1

def test_filtro_sentido_descarta(deps_falsas_detector):
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=["buena"], mejora=0.5, juez={"significado": False}))
    assert r.descartadas["sentido"] == 1

def test_como_mucho_tres_y_con_cifras(deps_falsas_detector):
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=["a", "b", "c", "d"], mejora=0.5))
    assert len(r.alternativas) == 3 and all("% de IA" in a.resumen_cifras for a in r.alternativas)

def test_juez_es_llamada_independiente(cliente_espia):
    juzgar_sentido("orig", "alt", cliente_espia, "claude-opus-5-5")
    kw = cliente_espia.beta.messages.create.call_args.kwargs
    assert "Humanizar" not in kw["system"] and kw["output_config"]["format"]["type"] == "json_schema"
```

- [ ] **Step 2: Run** `pytest tests/test_voz.py tests/test_humanizador.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Las dos llamadas a Claude siguen el patrón de la Tarea 9: `beta.messages.create` con `fallbacks="default"`, salida estructurada y comprobación de `stop_reason`. El prompt del redactor, en español, da el perfil de voz en cifras y las muestras como modelo de voz, no para copiarlas. Prohíbe los rasgos de la lista, los sinónimos rebuscados y los errores deliberados, y le pide conservar hechos, nombres, registro y humor. El prompt del juez es independiente: no ve el prompt del redactor ni sabe que el objetivo es esquivar un detector. Solo compara original y alternativa. Las llamadas al juez se lanzan en paralelo (`ThreadPoolExecutor(max_workers=4)`). `resumen_cifras`, con formato español: «del {p0} % al {p1} % de IA; frases de entre {a} y {b} palabras → entre {c} y {d}». Sin detector, «sin probabilidad: detector no entrenado» y el criterio de cifras pasa a exigir que deje de ser evidencia en el comparador.
- [ ] **Step 4: Run** `pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: humanizador con filtros de cifras, sentido y trampas`

**Cambios en la Tarea 12 (web) por el humanizador:** `POST /api/humanizar` `{"texto", "inicio", "fin"}` → `ResultadoHumanizar` (solo en modo corrector; 422 en modo juez). En el panel del fragmento, botón «Proponer alternativas» → tarjetas con la alternativa, sus cifras de antes y después y los botones «Aplicar», «Editar y aplicar» y «Descartar». Al aplicar, se reanaliza solo ese bloque y hay un «Deshacer» que mantiene la pila de cambios de la sesión. Tests: 422 en modo juez; aplicar y deshacer devuelven el texto original.

> **Orden de ejecución actualizado:** 1, 2, 5, 6, 7, 15, 8, 16, 3, 4, 9, **17**, 10, 11, 12, 13, 14.

### Task 18: Instalador para Windows (spec §7.9) — sustituye al lanzador `iniciar.bat` de la Tarea 14

> La Tarea 14 queda reducida al `README.md` y a `python -m detectame` para desarrollo. Esta va al final.

**Files:**
- Create: `detectame/rutas.py`, `detectame/static/configuracion.html` (o una sección de `index.html`), `empaquetado/detectame.spec` (PyInstaller), `empaquetado/instalador.iss` (Inno Setup), `empaquetado/icono.ico`, `.github/workflows/windows.yml`, `docs/manual/instalar.md`
- Modify: `detectame/config.py` (leer también `config.env` de la carpeta de datos), `detectame/__main__.py` (sin consola, instancia única, navegador), `detectame/web.py` (`GET/POST /api/configuracion`, `POST /api/salir`)
- Test: `tests/test_rutas.py`, `tests/test_config.py`, `tests/test_web.py`

**Interfaces:**
- Produces: `def carpeta_datos() -> Path` (`%APPDATA%\Detectame` en Windows; `~/.local/share/detectame` en otros sistemas; con `DETECTAME_DATOS` se fuerza una ruta, útil para los tests). `ruta_base()`, `ruta_biblioteca()`, `ruta_modelo()` y `ruta_config()` cuelgan de ella. `cargar_ajustes()` mira primero las variables de entorno, después `.env` del directorio actual y por último `config.env` de la carpeta de datos. `def guardar_claves(anthropic: str | None, pangram: str | None) -> None` escribe `config.env` y nunca devuelve las claves por la API: `GET /api/configuracion` responde `{"anthropic": true/false, "pangram": true/false}`. Sin clave de Anthropic, la aplicación ya no se niega a arrancar: abre la pantalla de configuración. El nivel rápido funciona sin clave (el resto del texto de la restricción global queda así).

- [ ] **Step 1: Write the failing tests**

```python
def test_carpeta_datos_forzada(monkeypatch, tmp_path):
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path))
    assert carpeta_datos() == tmp_path and ruta_base() == tmp_path / "referencia.sqlite"

def test_config_env_de_la_carpeta_de_datos(monkeypatch, tmp_path):
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path)); monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    guardar_claves("a-clave", None)
    assert cargar_ajustes().clave_anthropic == "a-clave"

def test_api_configuracion_no_devuelve_claves(cliente):
    cliente.post("/api/configuracion", json={"anthropic": "secreta"})
    r = cliente.get("/api/configuracion").json()
    assert r == {"anthropic": True, "pangram": False} and "secreta" not in str(r)

def test_salir_apaga(cliente, monkeypatch):
    llamado = []; monkeypatch.setattr("detectame.web._apagar", lambda: llamado.append(1))
    assert cliente.post("/api/salir").status_code == 202 and llamado
```

- [ ] **Step 2: Run** `pytest tests/test_rutas.py tests/test_config.py tests/test_web.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** PyInstaller `--onedir --noconsole`, incluyendo `static/`, `rasgos.yaml`, `datos/` y las fuentes DejaVu, con importaciones ocultas de scikit-learn. Instancia única: si el puerto 8765 ya responde a `GET /api/salud`, solo se abre el navegador. Inno Setup: instalación por usuario (sin pedir administrador), accesos directos, desinstalador que **no** borra `%APPDATA%\Detectame`. El flujo `windows.yml` en `windows-latest` se dispara al etiquetar `v*` o a mano (`workflow_dispatch`). Pasos: Python 3.12, `pip install -r requirements.txt pyinstaller`, `pytest -q`, PyInstaller, `iscc empaquetado\instalador.iss`, y por último subir el `.exe` como artefacto y adjuntarlo a la *release* de la etiqueta. Prueba de humo en el propio runner: lanzar el `.exe` empaquetado con `DETECTAME_DATOS` temporal, esperar a que `/api/salud` responda, `POST /api/salir`, y comprobar que el proceso termina.
- [ ] **Step 4: Run** `pytest -q`. Expected: PASS. Luego lanzar el flujo a mano en GitHub y verificar que el artefacto existe y que la prueba de humo pasa.
- [ ] **Step 5: Commit** `feat: instalador para Windows construido en GitHub Actions`

> **Orden de ejecución actualizado:** 1, 2, 5, 6, 7, 15, 8, 16, 3, 4, 9, 17, 10, 11, 12, 13, 14 (solo manual), **18**.

### Task 19: Comparador solo hacia el lado de la IA (spec §7.5, revisión tras la prueba real)

**Files:** Modify `detectame/comparador.py`, `detectame/referencia.py` (`proponer_metadatos`); Test `tests/test_comparador.py`, `tests/test_referencia.py`.

- `UMBRAL_PERCENTIL = 1.0`. `DIRECCIONES_FIJAS = {"variacion_frases": "bajo", "riqueza_lexica": "bajo", "inicios_repetidos": "alto", "longitud_media_frase": "ambos"}`. `def direccion_ia(base, metrica) -> Literal["bajo","alto","ambos"]`: si `ia_control` tiene ≥ 30.000 palabras de ≥ 3 fuentes, «bajo» si la mediana de control < mediana humana, si no «alto»; en otro caso, la dirección fija. Una métrica es evidencia solo si su percentil cae en el 1 % extremo **del lado de la IA**.
- `proponer_metadatos`: un año < 1400 o posterior al año actual se descarta (`anio=None`) y el aviso dice «Fecha del EPUB no válida; pon el año de la obra.».
- Tests: el extremo alto de riqueza léxica no produce evidencia; el bajo sí; el percentil 3 ya no es evidencia y el 0,5 sí; con una capa de control cuya mediana está por encima, la dirección de esa métrica pasa a «alto»; `dc:date` igual a 0101 da `anio=None` con aviso.
- **Capa nueva «traducida»** (decisión del autor: las traducciones entran marcadas aparte). `CAPAS_HUMANAS` pasa a incluir `"traducida"`, con la misma regla de año < 2022 que «moderna», aplicada al año de la traducción. En los textos del comparador aparece como «traducciones». Hay que actualizar las validaciones, los mensajes y los tests que listan capas.
- Verificación real (sin commit de datos): repetir la prueba de la base con las novelas del Drive y anotar los indicios por cada 1.000 palabras de la novela del autor y del texto de IA. Lo esperado es que caigan en el texto humano y suban en proporción en el de IA.

### Cambios del 29-11-2026 tras la revisión en el navegador

- **Google Drive (decisión del autor):** no se hace una conexión propia con la API de Drive, porque exigiría crear un cliente OAuth en Google Cloud. Los libros de Drive se cargan con «Elegir carpeta» desde la unidad de Google Drive para ordenadores. El manual (`docs/manual/instalar.md`, apartado 6) explica cómo, y avisa de que los Documentos de Google hay que descargarlos antes como `.docx`.
- **Panel del fragmento sin nada señalado:** en lugar de «Pulsa un subrayado…», dice que no hay fragmentos señalados y, si la base es pequeña, que eso aún no significa nada y cómo remediarlo.
- **Fuente del veredicto:** «respaldo» se muestra como «lectura de Claude». Sin veredicto, no se nombra ninguna fuente, ni en la página ni en el PDF.

### Cambios del 29-11-2026 (tarde), pedidos por el autor

- **Ventana propia:** `detectame/__main__.py` abre la aplicación con pywebview (WebView2) en lugar del navegador: ventana al instante con «Abriendo Detectame…», carga la página cuando el servidor responde, y se cierra cuando el servidor se apaga («Salir»); cerrar la ventana apaga el servidor. `DETECTAME_NAVEGADOR=1` fuerza el navegador; `DETECTAME_SIN_NAVEGADOR=1` (prueba de humo) arranca solo el servidor. `pywebview==6.2.1` en `requirements.txt` y `webview` en el spec de PyInstaller.
- **Ficha incompleta:** autor, título y año son opcionales al alimentar. El año desconocido se guarda como 0 (la columna es NOT NULL en bases ya creadas) y se lee como `None`. Un guion sin espacios solo separa autor y título si hay uno solo («Galdós-Miau»); con varios es un título («No-quiero-ir-a-trabajar» → «No quiero ir a trabajar»).
- **Métricas y frases del comparador:** los inicios repetidos ignoran artículos, preposiciones y conjunciones y no se miden con menos de 4 frases; las líneas de diálogo quedan fuera de las métricas de frase; las frases usan recuentos y «de cada 1000» en lugar de dos porcentajes, y el desglose por capas solo aparece con más de una capa. Tras instalar hay que pulsar «Recalcular» y volver a entrenar.

### Cambios del 29-11-2026 (noche): ventana de resultados

- **Página nueva** `/resultados` (`static/resultados.html` y `resultados.js`). Lo que dibujan las dos ventanas (veredicto, resumen, fragmento, humanizador, pruebas, PDF) está en `static/comun.js`, que se carga antes que `app.js`.
- **Sincronía** por `BroadcastChannel("detectame-resultados")`. La principal publica el informe ya preparado, la vista y la selección; la de resultados dice «hola» al cargar y «adiós» al cerrarse, y manda sus clics (elegir fragmento, capítulo, anterior y siguiente). Cada ventana principal lleva un id (`?de=`) para no mezclarse con otra abierta sobre el mismo programa. Si la de resultados no contesta a «¿sigues?» en unos segundos, la principal vuelve a enseñar su columna.
- **Humanizador:** sus botones están en la ventana de resultados, pero el trabajo lo hace la principal (`pedirAlternativas` y `aplicarAlternativa`, con un número de versión del informe para descartar peticiones viejas). Así el texto solo cambia en un sitio y «Deshacer» funciona igual.
- **Ventana nativa:** `ApiVentana` en `__main__.py` (`window.pywebview.api.abrir_resultados(id)`) crea la segunda ventana, de 560 × 860, a la derecha de la principal, o la vuelve a enseñar si ya existe. Al cerrar la principal o pulsar «Salir» se cierra también. En el navegador se usa `window.open`. Pruebas con un `webview` falso en `tests/test_main.py`.

### Cambios del 29-11-2026 (noche): «Recalcular» rápido y textos de IA sin preparar archivos

- **Versión por libro:** tabla `libros_version(libro_id PK → libros ON DELETE CASCADE, version)` con `VERSION_MEDIDA = "<VERSION_METRICAS>/<MIN_PALABRAS_PARRAFO>"`. La escriben `alimentar` y `recalcular` en la misma transacción que las cifras. Un libro sin fila o con otra versión está pendiente (`pendientes()`, `hay_pendientes()`), y `AVISO_METRICAS_ANTIGUAS` sale si y solo si hay alguno. Migración: si la tabla no existía y la marca global `meta.version_metricas` (y `min_palabras`) coincide con la actual, todos los libros quedan al día; si no, todos pendientes.
- **`recalcular(progreso, todo=False, procesos=None)`:** por defecto solo rehace los pendientes; sin pendientes no hace nada. `POST /api/recalcular` responde `{"avisos", "al_dia", "recalculados"}`, y `?todo=1` rehace todos. La página dice «Todo está al día: no hacía falta recalcular.» y ofrece «Recalcular todo de todas formas».
- **Varios procesos:** `medir_archivo(ruta)` (función de módulo en `referencia.py`; devuelve `("ok", MedidaLibro)`, `("leer", motivo)` o `("medir", motivo)`) se reparte en un `ProcessPoolExecutor` «spawn» de `max(1, cpu_count − 1)` procesos. El proceso principal escribe cada libro en su propia transacción y en el orden de la lista, así que la base queda igual, ids incluidos, que midiendo uno a uno (hay un test que lo compara). Si el grupo no arranca o se rompe, sigue uno a uno. `progreso(hechos, total, titulo)`: «Recalculando: 12 de 30 libros (guardado «…»)». `alimentar` usa la misma `medir_texto`.
- **Ejecutable:** `multiprocessing.freeze_support()` es lo primero de `empaquetado/lanzador.py` (y está en el bloque `__main__` de `detectame/__main__.py`): en el .exe cada proceso de trabajo vuelve a arrancar el programa, y así se queda en su tarea, sin servidor ni ventana.
- **Textos de IA:** botón «Añadir textos de IA de ejemplo» (`POST /api/ia/ejemplo`): mete en `ia_control` los `.txt` de `detectame/datos/ia_ejemplo/` (menos `LEEME.txt`), con la IA sacada del nombre («Claude Opus 5.5 - Relatos 1 (2026).txt»), y los copia a la biblioteca; los que ya estaban se cuentan aparte. Caja «Pegar texto de IA» (`POST /api/ia/pegar {texto, ia, titulo}`): pide al menos 150 palabras, guarda «<IA> - <título o "Texto pegado AAAA-MM-DD HH.MM">.txt» y rechaza el repetido con «Ese texto ya está en la base.». `/api/libros` añade `ia_nombres`, `ia_palabras`, `linea_ia` y `pendientes`.

### Cambios del 29-11-2026 (noche): anexo «Rasgos de IA»

- **Datos:** `detectame/datos/anexo_rasgos.yaml` (`aviso`, `rasgos` con los ids de `rasgos.yaml` y `por_que`, `ejemplos`, `en_su_lugar`, `como_se_mide` opcional; `metricas` con las cuatro de `METRICAS`). `tests/test_anexo.py` comprueba que lo cubre todo, que cada ejemplo dispara su rasgo y que la alternativa no.
- **Cargador:** `detectame/anexo.py`, `cargar_anexo()` (con `ruta_paquete`, en caché): une nombre y descripción de `rasgos.yaml` con el anexo y calcula con `buscar_rasgos` dónde resaltar cada ejemplo (`inicio`/`fin` en Python e `inicio_js`/`fin_js` en UTF-16 para el navegador). Los rasgos con patrones sin `como_se_mide` llevan `COMO_SE_MIDE_PATRON` (indicio solo si aparece al menos `FACTOR_RASGO` = 3 veces más que en la base, o si en la base no aparece).
- **Web:** `GET /api/rasgos`; pestaña «Rasgos de IA» (`#vista-rasgos`, `cargarAnexoRasgos()` en `app.js`, que la pide una vez y la construye con nodos): aviso, índice, una tarjeta por rasgo y la sección «Medidas de las frases y del vocabulario». Estilos solo con variables del tema.
- **PDF:** `claves_del_anexo(informe)` reúne los rasgos que cita Claude y las claves de las evidencias (sueltas o de un hallazgo; en un dict sin crudos, los rasgos de las marcas por su nombre). `_pintar_anexo` va tras la nota de límites; si «inicios repetidos» sale como rasgo, no se repite como medida.

### Cambios del 30-11-2026: arreglos de la revisión (puntos 7 y 11-15 de `docs/revision/00-resumen.md`)

- **Tamaño del texto (7):** `zoomable=True` en las tres ventanas de pywebview (Ctrl + rueda). «Tamaño del texto» (90/100/115/130/150 %) en Configuración → Apariencia; `static/tema.js` lo guarda en `localStorage["detectame-tamano"]`, lo pone en la letra de la raíz y lo pasa a la otra ventana con el evento `storage`. `html` va al 100 % y `body` en rem; la cabecera y las pestañas bajan de fila (`flex-wrap`). Comprobado a 150 % y 900 px de ancho: sin desbordes.
- **Bomba zip (11):** `textos.ZipConTope` lee EPUB y DOCX contando bytes reales (200 MB en total, 50 MB por archivo de dentro, 10.000 archivos); `ArchivoDemasiadoGrande` da el mensaje en español. Lo usan `_leer_epub`, `_leer_docx` (vía `comprobar_zip`) y `referencia._desde_epub`. Las peticiones troceadas sin `Content-Length` se rechazan con 411.
- **Cabeceras y contraseña de sesión (12):** todas las respuestas llevan `X-Frame-Options: DENY`, CSP (`default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'`), `nosniff`, `no-referrer`, COOP y CORP. `crear_app(token=…)` crea una contraseña al azar por arranque (`app.state.token`); `/`, `/resultados` y `/api/*` (menos `/api/salud`) piden la cookie `detectame_sesion_<puerto>` (HttpOnly, SameSite=Strict) o la cabecera `X-Detectame-Token`; sin ella, 401. El lanzador abre `/entrar?t=…`, que cambia la contraseña por la cookie y redirige a `/`. La contraseña queda en `<datos>/sesion.json` para que un segundo arranque abra otra ventana, y se borra al salir. El `.env` de la carpeta actual solo se lee en desarrollo (`config.env_de_desarrollo`).
- **Versión única (13):** primera línea de `detectame/__init__.py`. La leen `/api/salud` y `/api/estado` (`version_texto`, visible en Configuración), el pie del PDF, el registro, `instalador.iss` (ISPP lee esa línea si no llega `/DVersion`) y el workflow, que falla si la etiqueta `vX.Y.Z` no coincide. Ya no hay versión a mano en `workflow_dispatch`.
- **Registro (14):** `__main__.configurar_registro` escribe `<datos>/detectame.log` (1 MB, 3 copias) en todos los modos, con las excepciones sin capturar de hilos y avisos, y tacha lo que parezca una clave. `web.py` registra con traza cada fallo no previsto (análisis en segundo plano, leer, PDF, humanizador, reanálisis, alimentar, ejemplos) y un 500 genérico en español para lo demás. Sin consola, stdout y stderr van a `os.devnull`.
- **Palabras (15):** `POST /api/recomponer` (`vista.recomponer`) rehace los porcentajes de capítulos y del libro tras aplicar una reescritura con `contar_palabras` y `veredicto._categoria`; `app.js` ya no cuenta palabras ni tiene umbrales. `/api/reanalizar_bloque` devuelve `aviso` si Claude no pudo releer el tramo.

### Cambios del 30-11-2026: licencias, condiciones y honestidad (puntos 8, 9 y 10 de `docs/revision/00-resumen.md`)

- **Avisos de terceros (8):** `THIRD-PARTY-NOTICES.txt` en la raíz lo escribe `scripts/generar_avisos_terceros.py` con los paquetes de ejecución instalados (requirements.txt sin pytest y sus dependencias: versión, licencia, copyright y archivos LICENSE/NOTICE tal cual), más Python, el cargador de PyInstaller (excepción), OpenSSL, SQLite y demás piezas del intérprete, WebView2, el runtime de Visual C++, DejaVu, el diccionario y los relatos de ejemplo, y los textos completos de `licencias/` (Apache 2.0, MPL 2.0, MPL 1.1, LGPL 3.0 y GPL 3.0; los cuatro primeros salen del LICENSE.html de LibreOffice, la LGPL del propio fpdf2). El workflow lo regenera antes de PyInstaller. `tests/test_legal.py` avisa si falta una dependencia fijada o su versión.
- **fpdf2 sustituible:** `module_collection_mode={"fpdf": "py"}` en `empaquetado/detectame.spec`: fpdf va en `.py` sueltos en `_internal\fpdf`; la parte 2 de los avisos explica cómo cambiarlo y las condiciones lo permiten.
- **Diccionario:** `detectame/datos/LICENCIA-diccionario.txt` reescrito: obra derivada de RLA-ES `es_ES` (afijos expandidos el 29-11-2026), MPL 1.1 elegida, aviso del Anexo A y agradecimientos. Falta la versión exacta de origen («[RELLENAR]»).
- **Condiciones y privacidad (9):** `docs/legal/condiciones.md` y `docs/legal/privacidad.md`, plantillas con «Borrador de plantilla» visible y huecos «[RELLENAR]» para los datos del vendedor. `detectame/legal.py` los convierte en bloques de texto (`h1/h2/h3/p/li/cita`) y `GET /api/legal/{condiciones|privacidad|terceros}` los sirve (404 si la clave no existe, 500 claro si falta el archivo). Configuración → «Condiciones y privacidad» los pinta con nodos (`nodosDocumentoLegal`, sin innerHTML). El spec los empaqueta en `detectame/textos_legales/` (con prioridad sobre `docs/legal/`). Instalador: `LicenseFile=..\docs\legal\condiciones.txt` (lo escribe `scripts/generar_legal_txt.py`, UTF-8 con BOM) y copia `THIRD-PARTY-NOTICES.txt` y «Condiciones de uso.txt» junto al .exe.
- **Honestidad (10):** `veredicto.FIABILIDAD_SIN_MEDIR` cuando no hay detector entrenado (antes `fiabilidad` quedaba en `None`). El PDF pone «Fiabilidad del detector propio. …» en un recuadro dentro del veredicto, siempre (con esa frase si el informe no trae cifra), el aviso de uso `AVISO_USO` bajo la cabecera y `NOTA_USO_RESPONSABLE` tras la nota de límites. La pantalla del Juez lleva el mismo aviso (`#aviso-uso-juez` y `AVISO_USO_JUEZ` en `nodosPruebas`, también en Resultados). El humanizador se llama «Propuestas de reescritura» en la interfaz (botón «Pedir propuestas de reescritura»); `humanizador.py` y `/api/humanizar` no cambian. README: sin «garantiza autoría humana» ni «menos de 1 € por novela».
