"""Comprobaciones de la página que no necesitan navegador: tamaño del texto y piezas compartidas."""

import re
from pathlib import Path

ESTATICOS = Path(__file__).resolve().parent.parent / "detectame" / "static"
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
    assert re.search(r"\.pestanas \{[^}]*flex-wrap: wrap", css)
    assert re.search(r"\.cabecera \{[^}]*flex-wrap: wrap", css)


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
    assert '"Fiabilidad del detector propio. "' in _leer("comun.js")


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
