"""Condiciones de uso, aviso de privacidad, avisos de terceros y su ruta GET /api/legal/{clave}."""

import importlib.metadata as md
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient as _TestClient

from detectame import legal
from detectame.legal import DOCUMENTOS, a_texto_plano, bloques, documento, ruta_documento
from scripts.generar_legal_txt import DESTINO as CONDICIONES_TXT
from scripts.generar_legal_txt import texto_instalador
from tests.test_web import TestClient, app_prueba, deps

RAIZ = Path(__file__).resolve().parent.parent
AVISOS = RAIZ / "THIRD-PARTY-NOTICES.txt"
PLANTILLA = "Borrador de plantilla"


@pytest.fixture
def rutas(tmp_path):
    from detectame.web import Rutas

    return Rutas(datos=tmp_path / "datos", biblioteca=tmp_path / "biblioteca")


@pytest.fixture
def cliente(rutas):
    return TestClient(app_prueba(deps(), rutas))


# --- Conversión de Markdown ---------------------------------------------------------------


def test_bloques_entiende_titulos_listas_citas_y_parrafos():
    md_ = "# Título\n\nUna línea\nque sigue.\n\n## Sección\n\n- uno **dos**\n- [web](https://x.es)\n\n> cita\n> larga"
    assert bloques(md_) == [
        {"tipo": "h1", "texto": "Título"},
        {"tipo": "p", "texto": "Una línea que sigue."},
        {"tipo": "h2", "texto": "Sección"},
        {"tipo": "li", "texto": "uno dos"},
        {"tipo": "li", "texto": "web (https://x.es)"},
        {"tipo": "cita", "texto": "cita larga"},
    ]


def test_bloques_no_deja_pasar_html_como_marcado():
    # El texto se pinta con textContent: aquí solo se comprueba que llega tal cual, sin interpretarse.
    b = bloques("<script>alert(1)</script>")
    assert b == [{"tipo": "p", "texto": "<script>alert(1)</script>"}]


# --- Contenido de los documentos ----------------------------------------------------------


@pytest.mark.parametrize("clave", ["condiciones", "privacidad"])
def test_documentos_son_plantilla_con_huecos_para_el_vendedor(clave):
    texto = ruta_documento(clave).read_text(encoding="utf-8")
    assert PLANTILLA in texto and "abogado" in texto
    for hueco in ("[RELLENAR: nombre y apellidos o razón social]", "[RELLENAR: NIF]",
                  "[RELLENAR: dirección postal completa]", "[RELLENAR: correo de contacto]"):
        assert hueco in texto


def test_condiciones_cubren_lo_que_pide_la_revision():
    t = " ".join(ruta_documento("condiciones").read_text(encoding="utf-8").split())
    for frase in (
        "licencia personal, no exclusiva e intransferible",
        "Da indicios, no pruebas",
        "textos literarios y editoriales",
        "decidir si alguien ha cometido fraude académico",
        "La clave es tuya",
        "https://www.anthropic.com/legal/commercial-terms",
        "https://www.pangram.com/terms-of-service",
        "depende de las tarifas vigentes de Anthropic y de Pangram y de la longitud del texto",
        "14 días naturales",
        "pierdo el derecho de desistimiento",
        "artículo 103 m",
        "garantía legal de conformidad",
        "se limita al precio que pagaste",
        "dolo o culpa grave",
        "fpdf2",
        "se rigen por la ley española",
    ):
        assert frase in t, frase


def test_privacidad_dice_que_se_envia_que_se_guarda_y_como_borrarlo():
    t = " ".join(ruta_documento("privacidad").read_text(encoding="utf-8").split())
    for frase in (
        "No envía nada al vendedor",
        "%APPDATA%\\Detectame",
        "config.env",
        "sin cifrar",
        "análisis completo",
        "Propuestas de reescritura",
        "Tus libros",
        "Estados Unidos",
        "30 días",
        "%APPDATA%\\pywebview",
        "Cómo borrarlo todo",
        "Agencia Española de Protección de Datos",
    ):
        assert frase in t, frase


def test_no_quedan_marcadores_del_diccionario_y_eligen_mpl():
    texto = (RAIZ / "detectame" / "datos" / "LICENCIA-diccionario.txt").read_text(encoding="utf-8")
    assert "__LOCALE" not in texto and "__VERSION__" not in texto
    assert "Mozilla Public License" in texto and "versión 1.1" in texto
    assert "obra derivada" in texto and "Santiago Bosio" in texto and "RLA-ES" in texto


# --- Versión del instalador -----------------------------------------------------------------


def test_condiciones_txt_del_instalador_esta_al_dia():
    """Si falla: .venv\\Scripts\\python -m scripts.generar_legal_txt"""
    crudo = CONDICIONES_TXT.read_bytes()
    assert crudo.startswith(b"\xef\xbb\xbf"), "Inno Setup necesita el BOM para leer bien las tildes"
    assert crudo.decode("utf-8-sig").replace("\r\n", "\n") == texto_instalador()


def test_texto_plano_sin_marcas_de_markdown():
    plano = a_texto_plano(ruta_documento("condiciones").read_text(encoding="utf-8"))
    assert "**" not in plano and "\n#" not in plano
    assert plano.startswith("CONDICIONES DE USO DE DETECTAME")


def test_instalador_muestra_las_condiciones_y_lleva_los_avisos():
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8")
    assert re.search(r"^LicenseFile=\.\.\\docs\\legal\\condiciones\.txt$", iss, re.M)
    assert 'Source: "..\\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"' in iss


def test_spec_empaqueta_textos_legales_y_deja_fpdf_sustituible():
    spec = (RAIZ / "empaquetado" / "detectame.spec").read_text(encoding="utf-8")
    assert 'module_collection_mode={"fpdf": "py"}' in spec
    for nombre in ('"condiciones.md"', '"privacidad.md"', '"THIRD-PARTY-NOTICES.txt"'):
        assert nombre in spec
    assert spec.count('"detectame/textos_legales"') == 3


# --- THIRD-PARTY-NOTICES -------------------------------------------------------------------


def _requisitos_de_ejecucion() -> list[tuple[str, str]]:
    pares = []
    for linea in (RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines():
        nombre, _, version = linea.strip().partition("==")
        if nombre and nombre != "pytest":
            pares.append((nombre, version))
    return pares


def test_avisos_de_terceros_listan_cada_dependencia_con_su_version():
    """Si falla tras cambiar requirements.txt: .venv\\Scripts\\python -m scripts.generar_avisos_terceros"""
    texto = AVISOS.read_text(encoding="utf-8")
    for nombre, version in _requisitos_de_ejecucion():
        nombre_real = md.metadata(nombre)["Name"]
        assert f"- {nombre_real} {version}\n" in texto, f"{nombre} {version}"


def test_avisos_de_terceros_incluyen_lo_que_no_es_de_pip_y_los_textos_completos():
    texto = AVISOS.read_text(encoding="utf-8")
    for trozo in (
        "PyInstaller (solo su cargador, bootloader)",
        "Bootloader Exception",
        "pythonnet",
        "Microsoft WebView2 SDK",
        "WebView2Loader.dll",
        "Fuentes DejaVu",
        "Bitstream Vera",
        "Lista de palabras es_ES.dic.txt",
        "OpenSSL",
        "SQLite",
        "PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2",
        "PARTE 2. fpdf2 (LGPL 3.0): CÓMO SUSTITUIRLO",
        "_internal\\fpdf",
        "https://github.com/py-pdf/fpdf2",
        "GNU LESSER GENERAL PUBLIC LICENSE",
        "GNU GENERAL PUBLIC LICENSE",
        "Version 3, 29 June 2007",
        "Mozilla Public License Version 1.1",
        "Mozilla Public License Version 2.0",
        "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION",
    ):
        assert trozo in texto, trozo


# --- Ruta GET /api/legal/{clave} ------------------------------------------------------------


@pytest.mark.parametrize("clave", ["condiciones", "privacidad"])
def test_ruta_legal_devuelve_bloques_de_texto(cliente, clave):
    r = cliente.get(f"/api/legal/{clave}")
    assert r.status_code == 200
    datos = r.json()
    assert datos["clave"] == clave and datos["titulo"] == DOCUMENTOS[clave][0]
    assert datos["formato"] == "bloques"
    tipos = {b["tipo"] for b in datos["bloques"]}
    assert tipos <= {"h1", "h2", "h3", "p", "li", "cita"}
    assert datos["bloques"][0]["tipo"] == "h1"
    assert any(PLANTILLA in b["texto"] for b in datos["bloques"])
    assert "text/html" not in r.headers["content-type"]


def test_ruta_legal_terceros_devuelve_texto_plano(cliente):
    datos = cliente.get("/api/legal/terceros").json()
    assert datos["formato"] == "texto" and "THIRD-PARTY NOTICES" in datos["texto"]


def test_ruta_legal_desconocida_404(cliente):
    for clave in ("otra", "..%2F..%2Frequirements.txt", "condiciones.md"):
        r = cliente.get(f"/api/legal/{clave}")
        assert r.status_code == 404
        assert "error" in r.json()


def test_ruta_legal_pide_la_contrasena_de_la_sesion(rutas):
    app = app_prueba(deps(), rutas)
    r = _TestClient(app).get("/api/legal/condiciones")
    assert r.status_code == 401


def test_ruta_legal_si_falta_el_archivo_da_un_error_claro(cliente, monkeypatch, tmp_path):
    monkeypatch.setattr(legal, "ruta_documento", lambda clave: tmp_path / "no-existe.md")
    r = cliente.get("/api/legal/privacidad")
    assert r.status_code == 500 and "instalación" in r.json()["error"]


def test_documento_empaquetado_tiene_prioridad(monkeypatch, tmp_path):
    carpeta = tmp_path / "textos_legales"
    carpeta.mkdir()
    (carpeta / "privacidad.md").write_text("# Empaquetada\n\nHola.", encoding="utf-8")
    monkeypatch.setattr(legal, "ruta_paquete", lambda *partes: tmp_path.joinpath(*partes))
    assert documento("privacidad")["bloques"][0] == {"tipo": "h1", "texto": "Empaquetada"}
