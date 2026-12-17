"""Comprobaciones de la página que no necesitan navegador: tamaño del texto, piezas compartidas,
accesibilidad básica y las pruebas de JavaScript (tests/js, con el ejecutor de Node si está instalado)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
ESTATICOS = RAIZ / "detectame" / "static"
TAMANOS = ["90", "100", "115", "130", "150"]


def _leer(nombre: str) -> str:
    return (ESTATICOS / nombre).read_text(encoding="utf-8")


def test_configuracion_ofrece_el_tamano_del_texto():
    html = _leer("index.html")
    assert "Tamaño del texto" in html
    assert re.findall(r'name="tamano" value="(\d+)"', html) == TAMANOS


def test_tema_js_aplica_y_comparte_el_tamano():
    js = _leer("tema.js")
    assert '"detectame-tamano"' in js
    for t in TAMANOS:
        assert f'"{t}"' in js
    assert "fontSize" in js and 'e.key === CLAVE_TAMANO' in js


def test_las_dos_paginas_cargan_tema_js_en_la_cabecera():
    for nombre in ("index.html", "resultados.html"):
        cabeza = _leer(nombre).split("</head>", 1)[0]
        assert '<script src="/static/tema.js"></script>' in cabeza


def test_el_css_escala_con_la_letra_de_la_raiz():
    css = _leer("estilo.css")
    assert "html { font-size: 100%; }" in css
    assert not re.search(r"font(-size)?:\s*[^;]*\d+px", css), "los tamaños de letra van en rem o em"
    # La barra lateral se queda en los iconos con poco sitio o con la letra al 130 % o al 150 %.
    assert re.search(r"\.barra-lateral \{[^}]*position: fixed", css)
    assert ':root[data-tamano="150"]' in css and ':root[data-tamano="130"]' in css
    assert 'setAttribute("data-tamano", tamano)' in _leer("tema.js")


def test_sin_estilos_ni_scripts_en_linea_por_la_csp():
    for nombre in ("index.html", "resultados.html"):
        html = _leer(nombre)
        assert " style=" not in html and "<style" not in html
        assert not re.search(r"<script(?![^>]*\bsrc=)", html)
        assert not re.search(r"\son[a-z]+=", html)


def test_la_version_aparece_en_configuracion():
    assert 'id="version-app"' in _leer("index.html")


# --- Nombres y avisos que ve el autor -----------------------------------------------------

AVISO_USO_JUEZ = "Para uso literario y editorial. No es una prueba concluyente ni sirve para decidir sanciones académicas."


def test_el_humanizador_se_llama_propuestas_de_reescritura():
    comun = _leer("comun.js")
    assert 'const TITULO_REESCRITURA = "Propuestas de reescritura";' in comun
    assert 'const BOTON_REESCRITURA = "Pedir propuestas de reescritura";' in comun
    assert "las propuestas de reescritura necesitan a Claude" in comun
    assert "Proponer alternativas" not in comun
    # Por dentro sigue siendo el humanizador: la ruta no cambia.
    assert '"/api/humanizar"' in _leer("app.js")
    textos_visibles = re.findall(r'"([^"]*)"', comun) + re.findall(r">([^<]+)<", _leer("index.html"))
    assert not [t for t in textos_visibles if "humaniz" in t.lower() and not t.startswith(("humanizador", "/api/"))]


def test_configuracion_habla_de_propuestas_de_reescritura():
    html = _leer("index.html")
    assert "las propuestas de reescritura" in html
    assert "humanizador" not in html


def test_el_juez_lleva_el_aviso_de_uso_en_las_dos_ventanas():
    html = _leer("index.html")
    assert f'<p id="aviso-uso-juez" class="aviso aviso-uso" hidden>{AVISO_USO_JUEZ}</p>' in html
    assert '$("#aviso-uso-juez").hidden = vista !== "juez";' in _leer("app.js")
    comun = _leer("comun.js")
    assert f'const AVISO_USO_JUEZ = "{AVISO_USO_JUEZ}";' in comun
    assert 'el("p", { class: "aviso aviso-uso" }, AVISO_USO_JUEZ)' in comun  # nodosPruebas, también en Resultados


def test_veredicto_en_pantalla_rotula_la_fiabilidad():
    assert '"Fiabilidad de tu detector. "' in _leer("comun.js")


def test_configuracion_tiene_condiciones_y_privacidad():
    html = _leer("index.html")
    assert '<h3 id="titulo-legal">Condiciones y privacidad</h3>' in html
    assert re.findall(r'data-legal="([a-z]+)"', html) == ["condiciones", "privacidad", "terceros"]
    assert 'id="documento-legal"' in html


def test_los_documentos_legales_se_pintan_sin_innerhtml():
    js = _leer("app.js")
    inicio = js.index("function nodosDocumentoLegal")
    trozo = js[inicio:js.index("async function guardarClavesFormulario")]
    assert "innerHTML" not in trozo and "insertAdjacentHTML" not in trozo
    assert "/api/legal/${encodeURIComponent(clave)}" in trozo
    for codigo in (js, _leer("comun.js")):
        assert not re.search(r"\.innerHTML\s*=", codigo)


# --- Pruebas de JavaScript (detectame/static/nucleo.js) -------------------------------------


@pytest.mark.skipif(shutil.which("node") is None, reason="Node no está instalado: no se pueden pasar las pruebas de tests/js")
def test_las_pruebas_de_javascript_pasan():
    r = subprocess.run(
        ["node", "--test", "tests/js"], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=180,
    )
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert re.search(r"\bpass [1-9]\d*", r.stdout) and re.search(r"\bfail 0\b", r.stdout), r.stdout[-2000:]


def test_las_dos_paginas_cargan_nucleo_antes_que_comun():
    for nombre in ("index.html", "resultados.html"):
        html = _leer(nombre)
        assert html.index('<script src="/static/nucleo.js"></script>') < html.index('<script src="/static/comun.js"></script>')
    # Una sola variable global: no choca con lo que definen comun.js, app.js y resultados.js.
    assert "raiz.Nucleo = modulo" in _leer("nucleo.js")


# --- Accesibilidad ----------------------------------------------------------------------------


def test_las_dos_paginas_tienen_region_de_avisos():
    for nombre in ("index.html", "resultados.html"):
        assert '<p id="anuncio" class="solo-lector" role="status" aria-live="polite"></p>' in _leer(nombre)


def test_pestanas_con_semantica_completa():
    html = _leer("index.html")
    pestanas = re.findall(r'<button type="button" role="tab" id="tab-(\w+)"[^>]*>', html)
    assert pestanas == ["corrector", "juez", "rasgos", "alimentar", "configuracion"]
    for etiqueta in re.findall(r'<button type="button" role="tab"[^>]*>', html):
        assert "aria-controls=" in etiqueta and "tabindex=" in etiqueta
    assert html.count('role="tabpanel"') == 4
    assert 'role="tablist" aria-label="Secciones" aria-orientation="vertical"' in html
    # Lo que ve el autor: Biblioteca (antes Alimentar) y Ajustes (antes Configuración).
    etiquetas = re.findall(r'<span class="etiqueta-nav">([^<]+)</span>', html)
    assert etiquetas == ["Corrector", "Juez", "Rasgos de IA", "Biblioteca", "Ajustes", "Salir"]
    assert ">Alimentar<" not in html and ">Configuración<" not in html
    for svg in re.findall(r'<svg class="icono"[^>]*>', html):
        assert 'aria-hidden="true"' in svg and 'focusable="false"' in svg
    app = _leer("app.js")
    assert "Home: 0, End: n - 1" in app and "ArrowDown: siguiente" in app and "ArrowUp: anterior" in app and "b.tabIndex = elegida ? 0 : -1" in app


def test_los_atajos_de_una_letra_se_pueden_quitar():
    assert 'id="atajos-jk"' in _leer("index.html")
    comun = _leer("comun.js")
    assert 'CLAVE_ATAJOS = "detectame-atajos"' in comun
    for js in ("app.js", "resultados.js"):
        codigo = _leer(js)
        assert "pasoDeTecla(e)" in codigo and 'e.key === "j"' not in codigo


def test_los_subrayados_no_meten_nada_en_el_texto_del_autor():
    """El nombre accesible va en aria-label: un <span> oculto dentro de #texto acabaría en el texto
    que se lee de la pantalla al editar (innerText)."""
    app = _leer("app.js")
    inicio = app.index("function segmentos(")
    trozo = app[inicio:app.index("function avisarFragmento(")]
    assert '"aria-label": Nucleo.nombreSubrayado(m, trozo)' in trozo
    assert "solo-lector" not in trozo


def _colores(css: str, selector: str) -> dict[str, str]:
    inicio = css.index(selector)
    bloque = css[inicio:css.index("}", inicio)]
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", bloque))


def _contraste(a: str, b: str) -> float:
    def luminancia(h: str) -> float:
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    x, y = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


@pytest.mark.parametrize("selector", [
    ":root {", ":root:not([data-tema]) {", ':root[data-tema="oscuro"] {', ':root[data-tema="papel"] {', ':root[data-tema="contraste"] {',
])
def test_bordes_de_campos_y_foco_con_contraste_suficiente(selector):
    """WCAG 1.4.11: los bordes de los campos y el anillo de foco, al menos 3:1 frente al fondo."""
    t = _colores(_leer("estilo.css"), selector)
    for fondo in ("superficie", "fondo"):
        assert _contraste(t["borde-campo"], t[fondo]) >= 3, (selector, fondo)
        assert _contraste(t["foco"], t[fondo]) >= 3, (selector, fondo)


def test_los_campos_y_el_texto_editable_usan_colores_visibles():
    css = _leer("estilo.css")
    assert re.search(r"textarea, input\[type=\"text\"\][^{]*\{[^}]*border: 1px solid var\(--borde-campo\)", css)
    assert '.texto[contenteditable="true"]:focus { outline: 3px solid var(--foco)' in css
    assert ".fragmento:focus { outline: none; }" not in css
    assert "prefers-reduced-motion: reduce" in css
    # Leve y clara no se distinguen solo por el color.
    assert "mark.m.i1.solido { text-decoration-style: wavy; }" in css

# --- Campos nuevos del servidor -------------------------------------------------------------


def test_avisos_del_detector_y_partes_sin_leer_en_las_dos_ventanas():
    html = _leer("index.html")
    assert '<p id="aviso-detector" class="aviso aviso-detector" hidden></p>' in html
    assert html.index('id="aviso-detector"') > html.index('<h4 id="titulo-detector">Tu detector</h4>')
    for nombre in ("index.html", "resultados.html"):
        assert 'id="fallidos" class="caja aviso-fallidos" aria-labelledby="titulo-fallidos" hidden' in _leer(nombre)
    app = _leer("app.js")
    assert "d.aviso_detector" in app and "nodosFallidos(inf, irAPosicion)" in app and 'case "posicion"' in app
    assert 'tipo: "posicion"' in _leer("resultados.js")
    assert "inf.bloques_fallidos" in _leer("comun.js")


def test_reanalizar_manda_los_hallazgos_previos_y_atiende_el_fallo_de_claude():
    app = _leer("app.js")
    trozo = app[app.index('api("/api/reanalizar_bloque"'):app.index("function deshacerCambio")]
    assert "hallazgos_previos: corte.previos" in trozo and "re.claude_fallo" in trozo and "re.aviso" in trozo


def test_la_pagina_no_lee_campos_que_el_servidor_ya_no_manda():
    """`metricas` y `tramo.texto` (de predicciones, capítulos y evidencias) ya no llegan en el informe."""
    for nombre in ("app.js", "comun.js", "resultados.js", "nucleo.js"):
        codigo = _leer(nombre)
        lecturas = [l for l in codigo.splitlines() if re.search(r"tramo\.texto|\.metricas\b", l)]
        # Solo valen: el anexo de rasgos (/api/rasgos trae sus propias `metricas`) y la línea que lo
        # actualiza si existe, sin suponer que está.
        assert all("a.metricas" in l or '"texto" in c.tramo' in l for l in lecturas), (nombre, lecturas)

TEMAS_CSS = [":root {", ":root:not([data-tema]) {", ':root[data-tema="oscuro"] {', ':root[data-tema="papel"] {', ':root[data-tema="contraste"] {']


@pytest.mark.parametrize("selector", TEMAS_CSS)
def test_los_colores_de_cada_tema_cumplen_aa(selector):
    """WCAG 1.4.3 (texto, 4,5:1) y 1.4.11 (trazos y bordes, 3:1) con las fichas de color de cada tema."""
    t = _colores(_leer("estilo.css"), selector)
    texto_sobre = {
        "fondo": ["texto", "tenue", "acento", "lapiz", "error", "cifras"],
        "superficie": ["texto", "tenue", "acento", "lapiz", "error", "cifras",
                       "capa-clasicos", "capa-moderna", "capa-propia", "capa-traducida", "capa-ia"],
        "acento": ["acento-texto"],
        "acento-suave": ["acento", "texto"],
        "aviso-fondo": ["texto", "error"],
        "discrepancia-fondo": ["texto"],
        "i1-fondo": ["texto"],
        "i3-fondo": ["texto"],
    }
    for fondo, colores in texto_sobre.items():
        for color in colores:
            assert _contraste(t[color], t[fondo]) >= 4.5, (selector, color, fondo, round(_contraste(t[color], t[fondo]), 2))
    # Trazos del lápiz y de la cifra, y la raya de los avisos: al menos 3:1 frente a la hoja.
    for trazo in ("i1-trazo", "i2-trazo", "i3-trazo", "aviso-borde", "activa"):
        assert _contraste(t[trazo], t["superficie"]) >= 3, (selector, trazo)


def test_la_paleta_marron_esta_retirada():
    css = _leer("estilo.css").lower()
    for viejo in ("#7a3b12", "#e0a372", "#f7f4ee", "#191714", "#8a4b16"):
        assert viejo not in css, viejo
    assert '"sitka text"' in css and '"segoe ui variable' in css
    assert "text-transform: uppercase" not in css, "sin versalitas forzadas"


def test_cada_tema_tiene_sus_trazos_de_lapiz():
    css = _leer("estilo.css")
    for tema in ("claro", "oscuro", "papel", "contraste"):
        for n in ("2", "3"):
            ruta = f"/static/trazos/{tema}-{n}.svg"
            assert ruta in css
            assert (ESTATICOS / "trazos" / f"{tema}-{n}.svg").read_text(encoding="utf-8").startswith("<svg")
    # La intensidad no depende del color: leve ondulada, clara un trazo, intensa dos.
    assert "mark.m.i2.solido { background: var(--trazo-2)" in css
    assert "mark.m.i3.solido { background: var(--trazo-3)" in css
    assert "@media (forced-colors: active)" in css


def test_la_bienvenida_tiene_tres_pasos_y_se_puede_volver_a_ver():
    html = _leer("index.html")
    inicio = html.index('<section id="bienvenida"')
    trozo = html[inicio:html.index("</section>", inicio)]
    assert "hidden" in trozo.split(">", 1)[0]
    assert trozo.count("<li>") == 3 and "<ol" in trozo
    assert 'id="cerrar-bienvenida"' in trozo
    assert 'id="ver-bienvenida"' in html
    app = _leer("app.js")
    assert "Nucleo.debeVerBienvenida(" in app
    assert 'mostrarVista("configuracion", false)' not in app, "ya no se abre en las claves"


def test_el_tipometro_se_dibuja_sin_innerhtml_y_respeta_el_movimiento():
    comun = _leer("comun.js")
    inicio = comun.index("function nodosTipometro(")
    trozo = comun[inicio:comun.index("/** Aviso de las partes del texto")]
    assert '"aria-hidden": "true"' in trozo and "innerHTML" not in trozo
    assert 'style.setProperty("--valor"' in trozo
    css = _leer("estilo.css")
    assert "@keyframes aguja" in css and ".aguja.anima" in css
    assert "S.animarAguja = true;" in _leer("app.js")
    assert "P.animar" in _leer("resultados.js")


def test_un_solo_boton_principal_por_pantalla():
    html = _leer("index.html")
    vistas = re.split(r'<section id="vista-', html)[1:]
    for v in vistas:
        nombre = v.split('"', 1)[0]
        principales = re.findall(r'class="boton(?: grande)?"', v)
        # Análisis: «Analizar» en la entrada y «Reanalizar» en el resultado, que nunca se ven juntos;
        # Biblioteca: «Elegir archivos» cede el sitio a «Añadir a la biblioteca» cuando hay lote (estilo.css).
        maximo = {"analisis": 3, "alimentar": 2}.get(nombre, 1)
        assert len(principales) <= maximo, (nombre, principales)


def test_el_icono_existe_y_se_enlaza_en_las_dos_paginas():
    assert (ESTATICOS / "icono.svg").read_text(encoding="utf-8").startswith("<svg")
    for nombre in ("index.html", "resultados.html"):
        assert '<link rel="icon" href="/static/icono.svg" type="image/svg+xml">' in _leer(nombre)


def test_la_confirmacion_del_coste_se_ve_al_reanalizar():
    """«Reanalizar» en nivel completo: #confirmar vive en #entrada, que está oculta con los resultados."""
    app = _leer("app.js")
    trozo = app[app.index("async function prepararAnalisis"):app.index("async function lanzar")]
    assert trozo.index("colocarConfirmacion();") < trozo.index('$("#confirmar").hidden = false')
    colocar = app[app.index("function colocarConfirmacion"):app.index("async function prepararAnalisis")]
    assert 'visible($("#entrada"))' in colocar and "barra-herramientas" in colocar


def test_en_el_navegador_los_resultados_no_se_abren_solos():
    app = _leer("app.js")
    sondeo = app[app.index("function sondear"):app.index("// --- Resultado")]
    assert "Nucleo.trasTerminar(" in sondeo and "invitarAResultados(true)" in sondeo
    assert "(!R.abierta || enVentanaPropia())" not in sondeo
    assert 'id="aviso-resultados"' in _leer("index.html") and "«Ver resultados»" in _leer("index.html")


def test_en_el_rapido_la_tabla_de_capitulos_no_cuenta_hallazgos():
    assert 'inf.nivel === "rapido" ? "—" : String(c.hallazgos)' in _leer("comun.js")


# --- Arreglos urgentes de la revisión 3 (rama pagina-urgente) -----------------------------


def test_ningun_error_interno_llega_tal_cual_al_autor():
    """Los mensajes de error pasan por `textoDeError` (nucleo.js decide si son del servidor o de la página);
    un «Cannot read properties of null…» se cambia por uno en español que dice qué hacer."""
    for nombre in ("app.js", "resultados.js"):
        codigo = _leer(nombre)
        assert not re.search(r"\b(e|err)\.message\b", codigo), nombre
    app = _leer("app.js")
    funcion = app[app.index("function mostrarError("):app.index("function limpiarError(")]
    assert "textoDeError(fallo)" in funcion
    comun = _leer("comun.js")
    assert "function textoDeError(e)" in comun and "console.error(" in comun
    assert "error.paraAutor = true" in comun  # los del servidor sí se enseñan tal cual


def test_sin_veredicto_se_explica_arriba_con_botones():
    comun = _leer("comun.js")
    assert "Nucleo.motivoSinVeredicto(inf, extra.estado || {})" in comun
    assert "nodosSinVeredicto(sinVeredicto, extra.acciones)" in comun
    app = _leer("app.js")
    for accion in ("biblioteca:", "completo:", "ajustes:", "reanalizar:"):
        assert accion in app[app.index("const ACCIONES_SIN_VEREDICTO"):]
    assert "acciones: ACCIONES_SIN_VEREDICTO" in app
    # La frase del lápiz rojo vive en un solo sitio, detrás de la comprobación de que sí hay cifra.
    assert "lápiz rojo" not in comun and "lápiz rojo" not in app


def test_el_progreso_no_promete_que_se_pueda_cerrar():
    for nombre in ("app.js", "nucleo.js", "comun.js"):
        assert "Puedes cerrar la pestaña" not in _leer(nombre)
    assert "Nucleo.textoProgreso(t.hecho, t.total)" in _leer("app.js")


def test_un_analisis_perdido_al_reabrir_se_dice():
    app = _leer("app.js")
    assert "if (e.estado === 404) avisarAnalisisPerdido(); else mostrarError(e);" in app
    assert '<p id="aviso-entrada" class="aviso" role="status" hidden></p>' in _leer("index.html")


def test_la_pagina_avisa_a_la_ventana_antes_de_cerrar():
    app = _leer("app.js")
    assert "pv.aviso_al_cerrar(valor)" in app and "setInterval(avisarCierre, 1000)" in app
    assert 'window.addEventListener("beforeunload", preguntarAlSalirDeLaPagina)' in app


def test_el_borrador_se_guarda_sin_claves():
    app = _leer("app.js")
    funcion = app[app.index("function guardarBorrador()"):app.index("function recuperarBorrador()")]
    assert '$("#texto-entrada").value' in funcion and "nivelElegido()" in funcion
    assert "clave-" not in funcion and "anthropic" not in funcion.lower()
    assert "recuperarBorrador();" in app


def test_elegir_capitulo_lleva_al_capitulo_y_no_arriba():
    app = _leer("app.js")
    funcion = app[app.index("function irACapitulo("):app.index("function pintarResumen(")]
    assert "scrollTo({ top: 0 })" not in funcion
    assert 'cabecera.scrollIntoView({ block: "start"' in funcion and "cabecera.focus(" in funcion
    assert 'id="cabecera-capitulo" class="cabecera-capitulo" tabindex="-1"' in _leer("index.html")


def test_los_pdf_salen_con_nombre_util():
    comun = _leer("comun.js")
    assert "informe-detectame.pdf" not in comun and "informe-para-el-autor.pdf" not in comun
    assert "Nucleo.nombrePdf({ titulo, texto: inf.texto, para })" in comun
    assert "S.nombreArchivo.juez" in _leer("app.js") and "P.titulo" in _leer("resultados.js")


@pytest.mark.parametrize("jerga", [
    "Indicios / 1000", "capa de IA", "Palabras por capa", "autor o capa", ">Capa<", "Detector propio", "detector propio",
    "Qué clase de libros", "cifras sin hallazgo", "Cifras fuera de lo normal sin hallazgo",
])
def test_sin_jerga_visible_en_la_pagina(jerga):
    for nombre in ("index.html", "comun.js", "app.js", "resultados.html"):
        codigo = _leer(nombre)
        # Solo cuenta lo que ve el autor: fuera comentarios y la comparación que traduce la fuente que manda Python.
        codigo = re.sub(r"/\*.*?\*/|^\s*//.*$|<!--.*?-->", "", codigo, flags=re.S | re.M)
        codigo = codigo.replace('t === "detector propio"', "")
        assert jerga not in codigo, (nombre, jerga)
