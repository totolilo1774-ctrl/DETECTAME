import io
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient as _TestClient

from detectame import web
from detectame.analisis import Dependencias
from detectame.config import Ajustes
from detectame.demo import ClaudeDemo, PangramDemo
from detectame.detector import Medicion
from detectame.metricas import cargar_rasgos
from detectame.web import Rutas, crear_app, nombre_seguro
from tests.conftest import texto_de_prueba
from tests.test_analisis import DetectorFalso, parrafos

HOSTS_PRUEBA = {"testserver"}  # el Host por defecto de TestClient
LOCAL = "http://127.0.0.1:8765"
AJUSTES = Ajustes(clave_anthropic="x", clave_pangram=None, modelo="claude-opus-5-5", palabras_bloque=3000)


def TestClient(app, base_url: str = "http://testserver", **opciones) -> _TestClient:
    """Cliente de pruebas que, como la ventana de Detectame, lleva la contraseña de la sesión."""
    cliente = _TestClient(app, base_url=base_url, **opciones)
    cliente.headers[web.CABECERA_TOKEN] = app.state.token
    return cliente


def deps(**cambios):
    datos = dict(pangram=None, claude=ClaudeDemo(), ajustes=AJUSTES, base=None, rasgos=cargar_rasgos(), detector=None)
    datos.update(cambios)
    return Dependencias(**datos)


def app_prueba(d, rutas, **opciones):
    return crear_app(d, rutas, hosts=HOSTS_PRUEBA, **opciones)


@pytest.fixture
def rutas(tmp_path):
    return Rutas(datos=tmp_path / "datos", biblioteca=tmp_path / "biblioteca")


@pytest.fixture
def cliente(rutas):
    return TestClient(app_prueba(deps(), rutas))


@pytest.fixture
def txt_ejemplo() -> bytes:
    return texto_de_prueba(1).encode("utf-8")


@pytest.fixture
def docx_ejemplo() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph("Érase una vez un pueblo pequeño.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def esperar(cliente, tarea, limite=10.0):
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        r = cliente.get(f"/api/tareas/{tarea}")
        assert r.status_code == 200
        estado = r.json()
        if estado["estado"] != "en_curso":
            return estado
        time.sleep(0.02)
    raise AssertionError("la tarea no ha terminado a tiempo")


def analizar(cliente, **cuerpo):
    datos = {"texto": parrafos(3, 60), "modo": "corrector", "nivel": "completo"}
    datos.update(cuerpo)
    return cliente.post("/api/analizar", json=datos)


# --- Portada y estáticos ----------------------------------------------------------------

def test_portada(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "Detectame" in r.text
    assert cliente.get("/static/app.js").status_code == 200
    assert cliente.get("/static/estilo.css").status_code == 200


def test_ventana_de_resultados(cliente):
    r = cliente.get("/resultados")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "<title>Detectame · Resultados</title>" in r.text
    # Las dos páginas comparten comun.js, que va antes que el código de cada una.
    assert r.text.index("/static/comun.js") < r.text.index("/static/resultados.js")
    portada = cliente.get("/").text
    assert portada.index("/static/comun.js") < portada.index("/static/app.js")
    assert 'id="boton-ver-resultados"' in portada and ">Ver resultados<" in portada
    for archivo in ("comun.js", "resultados.js"):
        assert cliente.get(f"/static/{archivo}").status_code == 200
    # La consulta con el id de la ventana principal no cambia nada en el servidor.
    assert cliente.get("/resultados?de=abc123").status_code == 200


def test_paginas_sin_innerhtml_y_mismo_canal():
    estaticos = Path(web.ESTATICOS)
    codigo = {n: (estaticos / n).read_text(encoding="utf-8") for n in ("comun.js", "app.js", "resultados.js")}
    for nombre, texto in codigo.items():
        sin_comentarios = "\n".join(linea for linea in texto.splitlines() if not linea.lstrip().startswith(("*", "/*", "//")))
        assert "innerHTML" not in sin_comentarios, nombre
    # El canal solo se nombra en comun.js; las dos ventanas lo usan por la misma constante.
    assert "NOMBRE_CANAL = " in codigo["comun.js"]
    assert "new BroadcastChannel(NOMBRE_CANAL)" in codigo["app.js"]
    assert "new BroadcastChannel(NOMBRE_CANAL)" in codigo["resultados.js"]
    # Lo compartido no se vuelve a definir en las páginas (con scripts clásicos sería un error de sintaxis).
    compartidas = set(re.findall(r"^(?:async )?function (\w+)|^const (\w+)", codigo["comun.js"], re.M))
    nombres = {a or b for a, b in compartidas}
    for pagina in ("app.js", "resultados.js"):
        propias = {a or b for a, b in re.findall(r"^(?:async )?function (\w+)|^const (\w+)", codigo[pagina], re.M)}
        assert not (nombres & propias), (pagina, nombres & propias)


def test_estado(cliente):
    e = cliente.get("/api/estado").json()
    import detectame

    assert e == {"demo": False, "claude": True, "pangram": False, "detector": False,
                 "version": detectame.__version__, "version_texto": f"Detectame {detectame.__version__}",
                 "sin_conexion": False, "variedad": "es", "variedad_texto": "España"}


def test_escucha_solo_en_local():
    assert web.HOST == "127.0.0.1"


# --- Leer y presupuesto ------------------------------------------------------------------

def test_subir_docx(cliente, docx_ejemplo):
    assert "Érase" in cliente.post("/api/leer", files={"archivo": ("a.docx", docx_ejemplo)}).json()["texto"]


def test_leer_formato_no_admitido(cliente):
    r = cliente.post("/api/leer", files={"archivo": ("a.mobi", b"xx")})
    assert r.status_code == 422 and "Formato no admitido" in r.json()["error"]


def test_presupuesto(cliente):
    p = cliente.post("/api/presupuesto", json={"texto": parrafos(3, 60), "nivel": "completo"}).json()
    assert p["palabras"] == 180 and p["bloques"] == 1 and "€ de Claude" in p["resumen"]
    r = cliente.post("/api/presupuesto", json={"texto": parrafos(3, 60), "nivel": "rapido"}).json()
    assert r["coste_claude_estimado_eur"] == 0 and r["resumen"].endswith("gratis")


# --- Análisis en segundo plano ---------------------------------------------------------

def test_analizar_devuelve_tarea_e_informe(cliente):
    r = analizar(cliente)
    assert r.status_code == 200 and set(r.json()) == {"tarea"}
    estado = esperar(cliente, r.json()["tarea"])
    assert estado["estado"] == "hecho" and estado["hecho"] == estado["total"] == 1
    inf = estado["informe"]
    assert {"veredicto", "hallazgos", "ventanas", "marcas", "grupos", "capitulos"} <= inf.keys()
    assert inf["hallazgos"] and inf["marcas"][0]["explicacion"]


def test_rapido_sin_detector_da_sin_veredicto(cliente):
    estado = esperar(cliente, analizar(cliente, nivel="rapido").json()["tarea"])
    v = estado["informe"]["veredicto"]
    assert v["categoria"] == "sin veredicto" and v["sin_veredicto_texto"]


def test_rapido_con_detector(rutas):
    cliente = TestClient(app_prueba(deps(detector=DetectorFalso(0.9)), rutas))
    inf = esperar(cliente, analizar(cliente, nivel="rapido").json()["tarea"])["informe"]
    assert inf["veredicto"]["porcentaje_texto"] == "90 %" and inf["grupos"]


def test_texto_corto_422(cliente):
    r = analizar(cliente, texto="Hola", modo="juez")
    assert r.status_code == 422 and "80 palabras" in r.json()["error"]


def test_modo_invalido_422(cliente):
    r = analizar(cliente, modo="otro")
    assert r.status_code == 422 and "modo" in r.json()["error"].lower()


def test_nivel_invalido_422(cliente):
    r = analizar(cliente, nivel="medio")
    assert r.status_code == 422 and "nivel" in r.json()["error"].lower()


def test_cuerpo_mal_formado_422_en_espanol(cliente):
    r = cliente.post("/api/analizar", json={"modo": "juez"})
    assert r.status_code == 422 and "error" in r.json()


def test_completo_sin_clave_422_y_rapido_funciona(rutas):
    cliente = TestClient(app_prueba(deps(claude=None), rutas))
    r = analizar(cliente)
    assert r.status_code == 422 and r.json()["error"].startswith("Falta la clave de Anthropic")
    assert esperar(cliente, analizar(cliente, nivel="rapido").json()["tarea"])["estado"] == "hecho"
    assert cliente.get("/api/estado").json()["claude"] is False


def test_error_del_analisis_en_espanol(rutas, monkeypatch):
    def romper(*_, **__):
        raise RuntimeError("se ha roto el cable")

    monkeypatch.setattr(web, "vista_informe", romper)
    cliente = TestClient(app_prueba(deps(), rutas))
    estado = esperar(cliente, analizar(cliente).json()["tarea"])
    assert estado["estado"] == "error" and "informe" not in estado
    assert estado["error"] == "No se ha podido terminar el análisis: se ha roto el cable"


def test_un_fallo_raro_de_claude_no_tira_el_analisis(rutas):
    def romper(**_):
        raise RuntimeError("se ha roto el cable")

    claude = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=romper)))
    cliente = TestClient(app_prueba(deps(claude=claude), rutas))
    estado = esperar(cliente, analizar(cliente).json()["tarea"])
    assert estado["estado"] == "hecho"
    avisos = estado["informe"]["avisos"]
    assert any("no lo ha podido leer Claude: error interno del programa" in a for a in avisos)
    assert not any("se ha roto el cable" in a for a in avisos)


def test_tarea_desconocida_404(cliente):
    r = cliente.get("/api/tareas/no-existe")
    assert r.status_code == 404 and "análisis" in r.json()["error"]


def test_libro_entero_con_pangram_y_capitulos(rutas):
    texto = "\n\n".join(f"Capítulo {i}\n\n{parrafos(3, 60, primero=10 * i)}" for i in range(1, 4))
    ajustes = Ajustes("x", "p", "claude-opus-5-5", 200)
    cliente = TestClient(app_prueba(deps(pangram=PangramDemo(), ajustes=ajustes, detector=DetectorFalso(0.7)), rutas))
    estado = esperar(cliente, analizar(cliente, texto=texto, modo="juez").json()["tarea"])
    inf = estado["informe"]
    assert estado["total"] > 1 and [c["titulo"] for c in inf["capitulos"]] == ["Capítulo 1", "Capítulo 2", "Capítulo 3"]
    assert inf["veredicto"]["segunda_opinion_texto"].startswith("Pangram:")


def test_ruta_pdf(rutas, txt_ejemplo):
    from pypdf import PdfReader

    cliente = TestClient(app_prueba(deps(pangram=PangramDemo(), detector=DetectorFalso(0.84)), rutas))
    alimentar(cliente, txt_ejemplo)
    estado = esperar(cliente, analizar(cliente, modo="juez").json()["tarea"])
    inf = estado["informe"]
    r = cliente.post("/api/informe.pdf", json={"informe": inf})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert 'filename="informe-detectame.pdf"' in r.headers.get("content-disposition", "")
    assert r.content.startswith(b"%PDF")
    texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "84 %" in texto
    assert "ningún detector es infalible" in texto
    assert "clásicos" in texto


def test_ruta_pdf_cuerpo_invalido_422(cliente):
    for cuerpo in ({}, {"informe": {}}, {"informe": "no-es-diccionario"}, {"informe": []}):
        r = cliente.post("/api/informe.pdf", json=cuerpo)
        assert r.status_code == 422 and "error" in r.json()


def test_ruta_pdf_texto_demasiado_largo_413(cliente, monkeypatch):
    monkeypatch.setattr(web, "LIMITE_CARACTERES", 100)
    inf = {
        "texto": "a" * 150,
        "veredicto": {"fuente": "respaldo", "porcentaje_ia": None, "categoria": "mixto"},
    }
    r = cliente.post("/api/informe.pdf", json={"informe": inf})
    assert r.status_code == 413 and "demasiado largo" in r.json()["error"]


def test_ruta_pdf_texto_ausente_o_no_str_422(cliente):
    veredicto = {"fuente": "respaldo", "porcentaje_ia": None, "categoria": "mixto"}
    for inf in ({"veredicto": veredicto}, {"texto": None, "veredicto": veredicto}, {"texto": 123, "veredicto": veredicto}):
        r = cliente.post("/api/informe.pdf", json={"informe": inf})
        assert r.status_code == 422 and "texto" in r.json()["error"].lower()


def test_ruta_pdf_tipos_invalidos_422_sin_detalles_internos(cliente):
    base = {
        "texto": "Un texto breve de prueba.",
        "veredicto": {"fuente": "pangram", "porcentaje_ia": 0.5, "categoria": "mixto"},
    }
    casos = [
        {"texto": "x", "veredicto": 123},
        {**base, "veredicto": {"fuente": "pangram", "porcentaje_ia": "ochenta"}},
        {**base, "veredicto": {"fuente": "pangram", "porcentaje_ia": True}},
        {**base, "veredicto": {"fuente": "propio", "pangram_bloques": "42"}},
        {**base, "avisos": "aviso suelto"},
        {**base, "marcas": [123]},
        {**base, "marcas": [{"inicio": "mal"}]},
        {**base, "capitulos": ["cap1"]},
    ]
    for inf in casos:
        r = cliente.post("/api/informe.pdf", json={"informe": inf})
        assert r.status_code == 422
        mensaje = r.json()["error"]
        for prohibido in ("AttributeError", "TypeError", "has no attribute", "Traceback", "object"):
            assert prohibido not in mensaje


def test_ruta_pdf_usa_foto_fija_de_base_del_analisis(rutas, txt_ejemplo):
    from pypdf import PdfReader
    from detectame.formato import num

    cliente = TestClient(app_prueba(deps(pangram=PangramDemo(), detector=DetectorFalso(0.84)), rutas))
    alimentar(cliente, txt_ejemplo, nombre="uno.txt", titulo="Uno")
    palabras_iniciales = cliente.get("/api/libros").json()["palabras_por_capa"]["clasicos"]

    estado = esperar(cliente, analizar(cliente, modo="juez").json()["tarea"])
    inf = estado["informe"]
    assert inf["palabras_por_capa"]["clasicos"] == palabras_iniciales

    # Alimentar otro libro después del análisis: la base actual cambia, pero el informe conserva la foto fija
    alimentar(cliente, texto_de_prueba(2).encode("utf-8"), nombre="dos.txt", titulo="Dos")
    palabras_despues = cliente.get("/api/libros").json()["palabras_por_capa"]["clasicos"]
    assert palabras_despues > palabras_iniciales

    r = cliente.post("/api/informe.pdf", json={"informe": inf})
    assert r.status_code == 200
    texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "Base de referencia utilizada" in texto
    assert "Base de referencia actual (al exportar)" not in texto
    assert num(palabras_iniciales) in texto
    assert num(palabras_despues) not in texto


def test_ruta_pdf_sin_palabras_por_capa_titula_base_actual(rutas, txt_ejemplo):
    from pypdf import PdfReader
    from detectame.formato import num

    cliente = TestClient(app_prueba(deps(), rutas))
    alimentar(cliente, txt_ejemplo)
    palabras_actuales = cliente.get("/api/libros").json()["palabras_por_capa"]["clasicos"]
    inf = {
        "texto": "Un texto breve de prueba.",
        "veredicto": {"fuente": "pangram", "porcentaje_ia": 0.5, "categoria": "mixto"},
    }
    r = cliente.post("/api/informe.pdf", json={"informe": inf})
    assert r.status_code == 200
    texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "Base de referencia actual (al exportar)" in texto
    assert num(palabras_actuales) in texto


def test_ruta_pdf_fallo_inesperado_devuelve_500(cliente, monkeypatch):
    def explotar(*args, **kwargs):
        raise RuntimeError("fallo interno de fpdf")

    monkeypatch.setattr(web, "generar_pdf", explotar)
    inf = {
        "texto": "Un texto breve de prueba.",
        "veredicto": {"fuente": "pangram", "porcentaje_ia": 0.5, "categoria": "mixto"},
    }
    r = cliente.post("/api/informe.pdf", json={"informe": inf})
    assert r.status_code == 500
    assert "PDF" in r.json()["error"]
    assert "RuntimeError" not in r.json()["error"] and "fpdf" not in r.json()["error"]


def test_ruta_pdf_tope_de_marcas_devuelve_422(cliente):
    from detectame.informe_pdf import MAX_MARCAS_PDF

    inf = {
        "texto": "Un texto breve.",
        "veredicto": {"fuente": "pangram", "porcentaje_ia": 0.5, "categoria": "mixto"},
        "marcas": [{"inicio": 0, "fin": 2} for _ in range(MAX_MARCAS_PDF + 1)],
    }
    r = cliente.post("/api/informe.pdf", json={"informe": inf})
    assert r.status_code == 422 and "máximo" in r.json()["error"]


# --- Alimentar -------------------------------------------------------------------------

def alimentar(cliente, contenido, nombre="a.txt", **campos):
    datos = {"autor": "Galdós", "titulo": "Miau", "anio": "1888", "capa": "clasicos"}
    datos.update(campos)
    return cliente.post("/api/alimentar", files={"archivo": (nombre, contenido)}, data=datos)


def test_alimentar_rechaza_2022(cliente, txt_ejemplo, rutas):
    r = alimentar(cliente, txt_ejemplo, anio="2022", capa="moderna")
    assert r.status_code == 422 and "anterior a 2022" in r.json()["error"]
    assert not any(rutas.biblioteca.iterdir())  # la copia rechazada no se queda


def test_alimentar_y_listar(cliente, txt_ejemplo, rutas):
    r = alimentar(cliente, txt_ejemplo)
    assert r.status_code == 200 and r.json()["titulo"] == "Miau"
    assert (rutas.biblioteca / "a.txt").read_bytes() == txt_ejemplo
    datos = cliente.get("/api/libros").json()
    assert [lb["titulo"] for lb in datos["libros"]] == ["Miau"]
    assert datos["libros"][0]["capa_texto"] == "clásicos"
    assert datos["palabras_por_capa"]["clasicos"] > 0 and "200.000" in datos["aviso_base"]
    assert datos["puede_entrenar"] is False and datos["motivo_entrenar"].startswith("Faltan")
    assert datos["necesita_reentreno"] is False and datos["medicion"] is None


def test_alimentar_ficha_incompleta(cliente, txt_ejemplo):
    r = alimentar(cliente, txt_ejemplo, nombre="Mi novela.txt", autor=" ", titulo="  ", anio="", capa="moderna")
    assert r.status_code == 200
    lb = r.json()
    assert (lb["autor"], lb["titulo"], lb["anio"], lb["anio_texto"]) == ("Autor desconocido", "Mi novela", None, "—")


def test_alimentar_anio_no_numerico_queda_en_blanco(cliente, txt_ejemplo):
    r = alimentar(cliente, txt_ejemplo, anio="mil")
    assert r.status_code == 200 and r.json()["anio"] is None


@pytest.mark.parametrize("nombre", ["../../malo.txt", "..\\..\\malo.txt", "/etc/malo.txt", "carpeta/sub/malo.txt"])
def test_alimentar_nombre_sin_rutas(cliente, txt_ejemplo, rutas, nombre):
    assert alimentar(cliente, txt_ejemplo, nombre=nombre).status_code == 200
    assert [p.name for p in rutas.biblioteca.iterdir()] == ["malo.txt"]
    assert not (rutas.biblioteca.parent / "malo.txt").exists()


def test_alimentar_no_pisa_archivos(cliente, rutas):
    alimentar(cliente, texto_de_prueba(1).encode(), nombre="libro.txt")
    alimentar(cliente, texto_de_prueba(2).encode(), nombre="libro.txt", titulo="Otro")
    assert sorted(p.name for p in rutas.biblioteca.iterdir()) == ["libro (2).txt", "libro.txt"]


def test_nombre_seguro(tmp_path):
    assert nombre_seguro("..", tmp_path).name == "libro"
    assert nombre_seguro('a<b>:c?.epub', tmp_path).name == "a_b__c_.epub"
    assert nombre_seguro(".oculto.txt", tmp_path).name == "oculto.txt"
    assert nombre_seguro("x.txt", tmp_path).parent == tmp_path


def test_quitar_borra_la_copia(cliente, txt_ejemplo, rutas):
    libro = alimentar(cliente, txt_ejemplo).json()
    assert cliente.delete(f"/api/libros/{libro['id']}").status_code == 204
    assert cliente.get("/api/libros").json()["libros"] == []
    assert not (rutas.biblioteca / "a.txt").exists()
    r = cliente.delete(f"/api/libros/{libro['id']}")
    assert r.status_code == 404 and "error" in r.json()


def test_proponer(cliente, txt_ejemplo):
    r = cliente.post("/api/proponer", files=[
        ("archivos", ("Clásicos/Galdós - Miau (1888).txt", txt_ejemplo)),
        ("archivos", ("x.mobi", b"xx")),
    ])
    a, b = r.json()
    assert (a["autor"], a["titulo"], a["anio"], a["aviso"]) == ("Galdós", "Miau", 1888, None)
    assert b["aviso"].startswith("Formato no admitido")


def test_recalcular(cliente, txt_ejemplo):
    alimentar(cliente, txt_ejemplo)
    # Recién alimentado, el libro ya está medido con la versión actual: no hay nada que hacer.
    assert cliente.post("/api/recalcular").json() == {"avisos": [], "al_dia": True, "recalculados": 0}
    assert cliente.post("/api/recalcular?todo=1").json() == {"avisos": [], "al_dia": False, "recalculados": 1}


def test_recalcular_solo_rehace_los_pendientes(cliente, rutas, txt_ejemplo):
    import sqlite3

    alimentar(cliente, txt_ejemplo)
    alimentar(cliente, texto_de_prueba(5).encode("utf-8"), nombre="Otro - Libro (1990).txt")
    con = sqlite3.connect(rutas.base)
    with con:
        con.execute("UPDATE libros_version SET version = 'vieja' WHERE libro_id = 1")
    con.close()
    d = cliente.get("/api/libros").json()
    assert d["pendientes"] == 1 and any("versión anterior" in a for a in d["avisos_apertura"])
    assert cliente.post("/api/recalcular").json() == {"avisos": [], "al_dia": False, "recalculados": 1}
    d = cliente.get("/api/libros").json()
    assert d["pendientes"] == 0 and d["avisos_apertura"] == []


def test_entrenar_sin_datos_422(cliente):
    r = cliente.post("/api/entrenar")
    assert r.status_code == 422 and r.json()["error"].startswith("Faltan")


def test_entrenar_devuelve_medicion_y_recarga(cliente, rutas, monkeypatch):
    medicion = Medicion(0.9, 0.03, None, 0.85, 10, "2026-11-28T10:00:00", 300_000)
    llamadas = []

    def entrenar_falso(base, ruta):
        llamadas.append(Path(ruta))
        return medicion

    monkeypatch.setattr(web, "puede_entrenar", lambda base: (True, ""))
    monkeypatch.setattr(web, "entrenar", entrenar_falso)
    monkeypatch.setattr(web.Detector, "abrir", classmethod(lambda cls, ruta: (DetectorFalso(0.5), None)))
    r = cliente.post("/api/entrenar")
    assert r.status_code == 200 and r.json()["resumen"]["aciertos"] == "90 %"
    assert llamadas == [rutas.modelo]
    datos = cliente.get("/api/libros").json()
    assert datos["medicion"]["resumen"]["falsos_positivos_humanos"] == "3 %"
    assert r.json()["fecha_texto"] == "28 de noviembre de 2026, 10:00"
    assert cliente.get("/api/estado").json()["detector"] is True


# --- Arranque desde el entorno ---------------------------------------------------------

def test_app_sin_clave_arranca(tmp_path):
    cliente = TestClient(base_url=LOCAL, app=web.app_desde_entorno({"DETECTAME_DATOS": str(tmp_path / "d")}))
    assert cliente.get("/").status_code == 200
    r = analizar(cliente)
    assert r.status_code == 422 and "Falta la clave de Anthropic" in r.json()["error"]
    assert (tmp_path / "d" / "referencia.sqlite").exists()


def test_app_demo(tmp_path):
    cliente = TestClient(base_url=LOCAL, app=web.app_desde_entorno({"DETECTAME_DATOS": str(tmp_path / "d"), "DETECTAME_FALSO": "1"}))
    assert cliente.get("/api/estado").json()["demo"] is True
    estado = esperar(cliente, analizar(cliente, modo="juez").json()["tarea"])
    assert estado["estado"] == "hecho" and estado["informe"]["hallazgos"]


def test_rutas_por_defecto(tmp_path, monkeypatch):
    from detectame.rutas import carpeta_datos, ruta_biblioteca

    monkeypatch.chdir(tmp_path)
    r = Rutas.desde_entorno({})
    assert (r.datos, r.biblioteca) == (carpeta_datos({}), ruta_biblioteca({}))
    r = Rutas.desde_entorno({"DETECTAME_DATOS": str(tmp_path / "x")})
    assert (r.datos, r.biblioteca) == (tmp_path / "x", tmp_path / "x" / "biblioteca")
    assert r.base == tmp_path / "x" / "referencia.sqlite" and r.modelo == tmp_path / "x" / "modelo.joblib"
    assert r.config == tmp_path / "x" / "config.env"


def test_salud(cliente):
    import detectame

    r = cliente.get("/api/salud")
    assert r.status_code == 200 and r.json() == {"ok": True, "version": detectame.__version__}
    assert cliente.get("/api/estado").json()["version_texto"] == f"Detectame {detectame.__version__}"


def test_api_configuracion_no_devuelve_claves(cliente):
    r_post = cliente.post("/api/configuracion", json={"anthropic": "secreta"})
    assert r_post.status_code == 200 and r_post.json() == {"anthropic": True, "pangram": False}
    assert "secreta" not in r_post.text
    r = cliente.get("/api/configuracion").json()
    assert r == {"anthropic": True, "pangram": False} and "secreta" not in str(r)


def test_api_configuracion_guarda_y_borra_sin_reiniciar(rutas):
    cliente = TestClient(app_prueba(deps(claude=None, pangram=None), rutas))
    assert cliente.get("/api/configuracion").json() == {"anthropic": False, "pangram": False}
    assert cliente.get("/api/estado").json()["claude"] is False

    r = cliente.post("/api/configuracion", json={"anthropic": "sk-prueba", "pangram": "pg-prueba"})
    assert r.status_code == 200 and r.json() == {"anthropic": True, "pangram": True}
    assert "sk-prueba" not in r.text and "pg-prueba" not in r.text
    assert cliente.get("/api/estado").json()["claude"] is True
    assert cliente.get("/api/estado").json()["pangram"] is True
    assert rutas.config.exists()

    # Borrar solo Anthropic mantiene Pangram y bloquea análisis completo sin reiniciar
    r_borra = cliente.post("/api/configuracion", json={"anthropic": ""})
    assert r_borra.status_code == 200 and r_borra.json() == {"anthropic": False, "pangram": True}
    assert cliente.get("/api/estado").json()["claude"] is False
    assert cliente.get("/api/estado").json()["pangram"] is True
    assert analizar(cliente).status_code == 422

    # Borrar Pangram
    r_borra2 = cliente.post("/api/configuracion", json={"pangram": "  "})
    assert r_borra2.status_code == 200 and r_borra2.json() == {"anthropic": False, "pangram": False}
    assert cliente.get("/api/estado").json()["pangram"] is False


def test_salir_apaga(cliente, monkeypatch):
    llamado = []
    monkeypatch.setattr("detectame.web._apagar", lambda: llamado.append(1))
    r = cliente.post("/api/salir")
    assert r.status_code == 202 and r.json() == {"estado": "apagando"} and llamado


def test_app_sin_clave_conserva_otros_valores_de_config_env(tmp_path, monkeypatch):
    from detectame.config import guardar_claves

    datos = tmp_path / "datos"
    guardar_claves(None, "pg-guardada", ruta=datos / "config.env")
    monkeypatch.setenv("DETECTAME_DATOS", str(datos))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PANGRAM_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    app = web.app_desde_entorno()
    cliente = TestClient(base_url=LOCAL, app=app)
    assert cliente.get("/api/estado").json()["claude"] is False
    assert cliente.get("/api/estado").json()["pangram"] is True
    assert cliente.get("/api/configuracion").json() == {"anthropic": False, "pangram": True}


def test_estado_avisa_de_claves_externas_sin_romper_configuracion(tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    monkeypatch.setenv("DETECTAME_DATOS", str(datos))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-entorno")
    monkeypatch.delenv("PANGRAM_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)

    cliente = TestClient(base_url=LOCAL, app=web.app_desde_entorno())
    estado = cliente.get("/api/estado").json()
    assert estado["claude"] is True
    assert estado["claves_externas"] == {"anthropic": True, "pangram": False}
    assert "sk-entorno" not in str(estado)
    assert cliente.get("/api/configuracion").json() == {"anthropic": True, "pangram": False}


# --- Seguridad: solo la página local -----------------------------------------------------

MALO = {"Origin": "https://malo.example"}


def test_host_ajeno_403(rutas):
    cliente = TestClient(crear_app(deps(), rutas), base_url=LOCAL)  # hosts por defecto
    assert cliente.get("/api/libros").status_code == 200
    assert cliente.get("/api/libros", headers={"Host": "localhost:8765"}).status_code == 200
    for host in ("atacante.example:8765", "127.0.0.1:9999", "testserver"):
        r = cliente.get("/api/libros", headers={"Host": host})
        assert r.status_code == 403 and "este ordenador" in r.json()["error"]


def test_hosts_siguen_el_puerto(rutas):
    cliente = TestClient(crear_app(deps(), rutas, puerto=9000), base_url="http://localhost:9000")
    assert cliente.get("/api/estado").status_code == 200
    assert cliente.get("/api/estado", headers={"Host": "localhost:8765"}).status_code == 403


@pytest.mark.parametrize("peticion", [
    lambda c, h: c.post("/api/alimentar", files={"archivo": ("x.txt", texto_de_prueba(1).encode())},
                        data={"autor": "A", "titulo": "T", "anio": "1900", "capa": "clasicos"}, headers=h),
    lambda c, h: c.post("/api/recalcular", headers=h),
    lambda c, h: c.post("/api/entrenar", headers=h),
    lambda c, h: c.post("/api/analizar", json={"texto": parrafos(3, 60), "modo": "juez"}, headers=h),
    lambda c, h: c.post("/api/analizar", content=b'{"texto": "x", "modo": "juez"}', headers=h),
    lambda c, h: c.delete("/api/libros/1", headers=h),
], ids=["alimentar-multipart", "recalcular", "entrenar", "analizar-json", "analizar-sin-tipo", "quitar"])
@pytest.mark.parametrize("cabeceras", [MALO, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}], ids=["origen", "null", "fetch-site"])
def test_origen_ajeno_403(cliente, rutas, peticion, cabeceras):
    r = peticion(cliente, cabeceras)
    assert r.status_code == 403 and "este ordenador" in r.json()["error"]
    assert not any(rutas.biblioteca.iterdir())


def test_mismo_origen_y_lecturas_pasan(cliente):
    assert cliente.post("/api/recalcular", headers={"Origin": "http://testserver"}).status_code == 200
    assert cliente.post("/api/recalcular", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200
    assert cliente.get("/api/estado", headers=MALO).status_code == 200  # sin CORS, el navegador no deja leerla


# --- Seguridad: cabeceras y contraseña de la sesión ---------------------------------------

def test_cabeceras_contra_el_clickjacking(cliente):
    for ruta in ("/", "/resultados", "/api/estado", "/static/app.js", "/no-existe"):
        r = cliente.get(ruta)
        assert r.headers["X-Frame-Options"] == "DENY", ruta
        csp = r.headers["Content-Security-Policy"]
        for directiva in ("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'none'"):
            assert directiva in csp, (ruta, directiva)
        assert r.headers["X-Content-Type-Options"] == "nosniff"
    # También en los rechazos del filtro (otro Host, sin contraseña).
    assert cliente.get("/api/estado", headers={"Host": "malo.example"}).headers["X-Frame-Options"] == "DENY"


def test_sin_contrasena_no_se_atiende_nada(rutas):
    app = app_prueba(deps(), rutas)
    sin = _TestClient(app)
    for metodo, ruta in (("get", "/api/estado"), ("get", "/api/libros"), ("get", "/api/configuracion"),
                         ("post", "/api/salir"), ("post", "/api/recalcular"), ("get", "/api/rasgos"),
                         ("delete", "/api/libros/1"), ("get", "/api/tareas/x")):
        r = getattr(sin, metodo)(ruta)
        assert r.status_code == 401, ruta
        assert "icono" in r.json()["error"]
    r = sin.post("/api/configuracion", json={"anthropic": "sk-intruso"})
    assert r.status_code == 401 and not rutas.config.exists()
    r = sin.get("/api/estado", headers={web.CABECERA_TOKEN: "otra"})
    assert r.status_code == 401
    assert sin.get("/api/salud").status_code == 200  # el lanzador lo consulta sin contraseña
    r = sin.get("/")
    assert r.status_code == 401 and "icono" in r.text and "app.js" not in r.text


def test_entrar_con_la_contrasena_deja_una_cookie_de_la_sesion(rutas):
    app = app_prueba(deps(), rutas, token="secreto-de-prueba")
    navegador = _TestClient(app, follow_redirects=False)
    assert navegador.get("/entrar?t=equivocada").status_code == 401
    r = navegador.get("/entrar?t=secreto-de-prueba")
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=strict" in cookie.lower()
    assert "secreto-de-prueba" in cookie
    # Con la cookie (la que guarda el navegador o la ventana), la página y la API funcionan.
    assert navegador.get("/").status_code == 200
    assert navegador.get("/resultados").status_code == 200
    assert navegador.get("/api/estado").status_code == 200
    assert navegador.post("/api/recalcular").status_code == 200


def test_cada_arranque_tiene_su_propia_contrasena(rutas):
    a, b = app_prueba(deps(), rutas), app_prueba(deps(), rutas)
    assert a.state.token and b.state.token and a.state.token != b.state.token
    assert len(a.state.token) >= 32


def test_peticion_troceada_sin_longitud_se_rechaza(cliente):
    def trozos():
        yield b'{"texto": "'
        yield b"a" * 1000
        yield b'", "modo": "juez"}'

    r = cliente.post("/api/analizar", content=trozos(), headers={"Content-Type": "application/json"})
    assert r.status_code == 411 and "tamaño" in r.json()["error"]


# --- Límites de tamaño ---------------------------------------------------------------------

def test_archivo_demasiado_grande_413(cliente, rutas, monkeypatch):
    monkeypatch.setattr(web, "LIMITE_ARCHIVO", 1000)
    grande = texto_de_prueba(1).encode()
    assert len(grande) > 1000
    r = cliente.post("/api/leer", files={"archivo": ("a.txt", grande)})
    assert r.status_code == 413 and "demasiado grande" in r.json()["error"]
    r = alimentar(cliente, grande)
    assert r.status_code == 413 and "demasiado grande" in r.json()["error"]
    assert not any(rutas.biblioteca.iterdir())
    r = cliente.post("/api/proponer", files=[("archivos", ("a.epub", grande))])
    assert r.status_code == 413


def test_peticion_demasiado_grande_413_por_content_length(cliente, monkeypatch):
    monkeypatch.setattr(web, "LIMITE_PETICION", 500)
    r = cliente.post("/api/analizar", json={"texto": parrafos(3, 60), "modo": "juez"})
    assert r.status_code == 413 and "demasiado grande" in r.json()["error"]


def test_texto_demasiado_largo_413(cliente, monkeypatch):
    monkeypatch.setattr(web, "LIMITE_CARACTERES", 500)
    for ruta in ("/api/analizar", "/api/presupuesto"):
        r = cliente.post(ruta, json={"texto": parrafos(3, 60), "modo": "juez"})
        assert r.status_code == 413 and "demasiado largo" in r.json()["error"]
    r = cliente.post("/api/leer", files={"archivo": ("a.txt", parrafos(3, 60).encode())})
    assert r.status_code == 413 and "demasiado largo" in r.json()["error"]


def test_limites_reales():
    assert web.LIMITE_ARCHIVO == 100 * 1024 * 1024 and web.LIMITE_CARACTERES == 5_000_000


# --- Nombres de archivo para Windows -------------------------------------------------------

@pytest.mark.parametrize("nombre, esperado", [
    ("CON.txt", "_CON.txt"), ("CON .txt", "_CON.txt"), ("nul", "_nul"), ("com1.epub", "_com1.epub"), ("LPT9", "_LPT9"),
    ("aux.tar.gz", "_aux.tar.gz"), ("libro. ", "libro"), ("libro .txt", "libro.txt"), ("consola.txt", "consola.txt"),
])
def test_nombre_seguro_windows(tmp_path, nombre, esperado):
    assert nombre_seguro(nombre, tmp_path).name == esperado


def test_nombre_seguro_largo(tmp_path):
    for nombre in ("a" * 400 + ".txt", "ñ" * 300 + ".epub"):
        primero = nombre_seguro(nombre, tmp_path)
        segundo = nombre_seguro(nombre, tmp_path)
        for ruta in (primero, segundo):
            assert len(ruta.name.encode("utf-8")) <= 255 and ruta.suffix == Path(nombre).suffix
            assert len(str(ruta.resolve())) <= web.MAX_RUTA_WINDOWS
        assert primero != segundo and segundo.name.endswith(f" (2){Path(nombre).suffix}")


def test_nombre_seguro_reserva_el_archivo(tmp_path):
    ruta = nombre_seguro("x.txt", tmp_path)
    assert ruta.exists() and nombre_seguro("x.txt", tmp_path).name == "x (2).txt"


# --- Humanizador y reanálisis de bloque (spec §7.8) ----------------------------------------

def test_humanizar_modo_juez_422(cliente):
    texto = parrafos(3, 60)
    r = cliente.post("/api/humanizar", json={"texto": texto, "inicio": 0, "fin": 50, "modo": "juez"})
    assert r.status_code == 422 and "corrector" in r.json()["error"].lower()


def test_humanizar_sin_clave_422(rutas):
    cliente = TestClient(app_prueba(deps(claude=None), rutas))
    texto = parrafos(3, 60)
    r = cliente.post("/api/humanizar", json={"texto": texto, "inicio": 0, "fin": 50, "modo": "corrector"})
    assert r.status_code == 422 and "Falta la clave de Anthropic" in r.json()["error"]


def test_humanizar_rango_invalido_422(cliente):
    texto = "Hola mundo.   \n\nAdiós mundo."
    ini_esp = texto.index("   ")
    for ini, fin in ((-1, 10), (10, 10), (20, 10), (0, len(texto) + 5), (ini_esp, ini_esp + 3)):
        r = cliente.post("/api/humanizar", json={"texto": texto, "inicio": ini, "fin": fin, "modo": "corrector"})
        assert r.status_code == 422


def test_humanizar_corrector_devuelve_alternativas(rutas):
    from detectame.demo import DetectorDemo

    cliente = TestClient(app_prueba(deps(detector=DetectorDemo()), rutas))
    frag = (
        "El viento soplaba fuerte por la calle estrecha del pueblo viejo. "
        "La lluvia mojaba todos los cristales cerrados de la casa grande. "
        "El agua bajaba deprisa por la acera vacía hacia el borde oscuro."
    )
    texto = f"Antes había calma en la plaza.\n\n{frag}\n\nLuego salió el sol."
    ini = texto.index(frag)
    r = cliente.post("/api/humanizar", json={"texto": texto, "inicio": ini, "fin": ini + len(frag), "modo": "corrector"})
    assert r.status_code == 200
    datos = r.json()
    assert "alternativas" in datos and "descartadas" in datos
    assert len(datos["alternativas"]) >= 1
    assert "% de IA" in datos["alternativas"][0]["resumen_cifras"]


def test_reanalizar_bloque_funciona_con_parrafo_corto(rutas):
    from detectame.demo import DetectorDemo

    cliente = TestClient(app_prueba(deps(detector=DetectorDemo()), rutas))
    bloque = "Llegó tarde. Nadie dijo una palabra mientras dejaba el abrigo mojado sobre la silla rota de madera."
    r = cliente.post("/api/reanalizar_bloque", json={"texto": bloque, "modo": "corrector", "nivel": "rapido"})
    assert r.status_code == 200
    datos = r.json()
    assert "marcas" in datos and "grupos" in datos
    assert len(datos["grupos"]) == 1


def test_humanizar_texto_demasiado_largo_413(cliente, monkeypatch):
    monkeypatch.setattr(web, "LIMITE_CARACTERES", 100)
    texto = parrafos(2, 40)
    r = cliente.post("/api/humanizar", json={"texto": texto, "inicio": 0, "fin": 20, "modo": "corrector"})
    assert r.status_code == 413 and "demasiado largo" in r.json()["error"]
    r2 = cliente.post("/api/reanalizar_bloque", json={"texto": texto, "modo": "corrector", "nivel": "rapido"})
    assert r2.status_code == 413 and "demasiado largo" in r2.json()["error"]


def test_reanalizar_bloque_completo_y_modo_invalido(rutas):
    from detectame.demo import DetectorDemo

    cliente = TestClient(app_prueba(deps(detector=DetectorDemo()), rutas))
    bloque = (
        "En definitiva, el pueblo permanecía tranquilo aquella mañana de otoño. "
        "Nadie dijo una palabra mientras dejaba el abrigo mojado sobre la silla rota."
    )
    r = cliente.post("/api/reanalizar_bloque", json={"texto": bloque, "modo": "corrector", "nivel": "completo"})
    assert r.status_code == 200
    datos = r.json()
    assert datos["hallazgos"] and datos["marcas"] and datos["grupos"]

    r_malo = cliente.post("/api/reanalizar_bloque", json={"texto": bloque, "modo": "otro", "nivel": "rapido"})
    assert r_malo.status_code == 422 and "modo" in r_malo.json()["error"].lower()



@pytest.mark.parametrize(("anio", "esperado"), [("c. 1888", 1888), ("²", None), ("año 1950", 1950), ("12345", None)])
def test_alimentar_anio_escrito_a_mano(cliente, txt_ejemplo, anio, esperado):
    r = alimentar(cliente, txt_ejemplo, anio=anio)
    assert r.status_code == 200 and r.json()["anio"] == esperado


def test_apariencia_temas(cliente):
    js = cliente.get("/static/tema.js")
    assert js.status_code == 200 and "detectame-tema" in js.text
    pagina = cliente.get("/").text
    assert '<script src="/static/tema.js"></script>' in pagina.split("</head>")[0]
    for valor in ("sistema", "claro", "oscuro", "papel", "contraste"):
        assert f'name="tema" value="{valor}"' in pagina
    assert '<script src="/static/tema.js"></script>' in cliente.get("/resultados").text.split("</head>")[0]
    css = cliente.get("/static/estilo.css").text
    for valor in ("oscuro", "papel", "contraste"):
        assert f':root[data-tema="{valor}"]' in css


def test_progreso_del_recalculo(cliente, txt_ejemplo, monkeypatch):
    from detectame.referencia import BaseReferencia

    assert cliente.get("/api/recalcular").json() == {"en_curso": False}
    alimentar(cliente, txt_ejemplo)
    vistos = []
    original = BaseReferencia.recalcular

    def espiar(self, progreso=None, todo=False):
        def envuelto(n, total, titulo):
            progreso(n, total, titulo)
            vistos.append(cliente.get("/api/recalcular").json())
        return original(self, envuelto, todo=todo)

    monkeypatch.setattr(BaseReferencia, "recalcular", espiar)
    assert cliente.post("/api/recalcular?todo=1").status_code == 200
    assert vistos == [
        {"en_curso": True, "hecho": 0, "total": 1, "titulo": ""},
        {"en_curso": True, "hecho": 1, "total": 1, "titulo": "Miau"},
    ]
    assert cliente.get("/api/recalcular").json() == {"en_curso": False}


def test_recalcular_dos_a_la_vez_se_rechaza(cliente, monkeypatch):
    from detectame.referencia import BaseReferencia

    respuestas = []
    monkeypatch.setattr(
        BaseReferencia, "recalcular", lambda self, progreso=None, todo=False: respuestas.append(cliente.post("/api/recalcular")) or []
    )
    assert cliente.post("/api/recalcular?todo=1").status_code == 200
    assert respuestas[0].status_code == 409 and "Ya se está recalculando" in respuestas[0].json()["error"]


def test_editar_ficha_de_un_libro(cliente, txt_ejemplo):
    lb = alimentar(cliente, txt_ejemplo, autor="", titulo="", anio="", capa="ia_control").json()
    assert lb["autor"] == "Autor desconocido"
    r = cliente.patch(f"/api/libros/{lb['id']}", json={"autor": " ChatGPT ", "titulo": "Relatos", "anio": "2025"})
    assert r.status_code == 200 and (r.json()["autor"], r.json()["titulo"], r.json()["anio"]) == ("ChatGPT", "Relatos", 2025)
    assert cliente.get("/api/libros").json()["libros"][0]["autor"] == "ChatGPT"
    assert cliente.patch("/api/libros/999", json={"autor": "x"}).status_code == 422


# --- Textos de IA: ejemplos y pegar ---------------------------------------------------------

def test_ia_ejemplo_anade_los_textos_y_la_segunda_vez_ya_estaban(cliente, rutas):
    r = cliente.post("/api/ia/ejemplo")
    assert r.status_code == 200
    d = r.json()
    assert len(d["anadidos"]) == 6 and d["ya_estaban"] == [] and d["errores"] == []
    libros = cliente.get("/api/libros").json()["libros"]
    assert {lb["capa"] for lb in libros} == {"ia_control"}
    assert {lb["autor"] for lb in libros} == {"Claude Haiku 5.5", "Claude Opus 5.5", "Claude Sonnet 5.5"}
    assert all(lb["anio"] == 2026 for lb in libros)
    copias = sorted(p.name for p in rutas.biblioteca.iterdir())
    assert len(copias) == 6 and "LEEME.txt" not in copias and all(c.startswith("Claude ") for c in copias)
    d2 = cliente.post("/api/ia/ejemplo").json()
    assert d2["anadidos"] == [] and len(d2["ya_estaban"]) == 6 and d2["errores"] == []
    assert len(list(rutas.biblioteca.iterdir())) == 6  # no deja copias sueltas


def test_ia_ejemplo_usa_la_carpeta_del_paquete():
    from detectame.rutas import ruta_paquete

    assert web.CARPETA_IA_EJEMPLO == ruta_paquete("datos", "ia_ejemplo")
    assert len([p for p in web.CARPETA_IA_EJEMPLO.glob("*.txt") if p.name != "LEEME.txt"]) == 6


def test_ia_ejemplo_sin_carpeta_da_un_mensaje(cliente, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "CARPETA_IA_EJEMPLO", tmp_path / "no_hay")
    r = cliente.post("/api/ia/ejemplo")
    assert r.status_code == 500 and "textos de ejemplo" in r.json()["error"]


def _texto_ia(palabras: int, semilla: int = 3) -> str:
    texto = texto_de_prueba(semilla, parrafos=40)
    return " ".join(texto.split(" ")[:palabras])


def test_pegar_texto_de_ia(cliente, rutas):
    r = cliente.post("/api/ia/pegar", json={"texto": _texto_ia(200), "ia": " ChatGPT ", "titulo": "Un relato: el mar"})
    assert r.status_code == 200, r.text
    lb = r.json()
    assert (lb["autor"], lb["titulo"], lb["capa"]) == ("ChatGPT", "Un relato: el mar", "ia_control")
    copias = [p.name for p in rutas.biblioteca.iterdir()]
    assert copias == ["ChatGPT - Un relato_ el mar.txt"]  # el «:» no vale en un nombre de Windows
    dup = cliente.post("/api/ia/pegar", json={"texto": _texto_ia(200), "ia": "Gemini"})
    assert dup.status_code == 422 and dup.json()["error"] == "Ese texto ya está en la base."
    assert len(list(rutas.biblioteca.iterdir())) == 1


def test_pegar_sin_titulo_pone_la_fecha(cliente, rutas):
    r = cliente.post("/api/ia/pegar", json={"texto": _texto_ia(160), "ia": "Llama / Meta AI"})
    assert r.status_code == 200
    assert re.fullmatch(r"Texto pegado \d{4}-\d{2}-\d{2} \d{2}\.\d{2}", r.json()["titulo"])
    (copia,) = rutas.biblioteca.iterdir()
    assert copia.name.startswith("Llama _ Meta AI - Texto pegado ") and copia.suffix == ".txt"


@pytest.mark.parametrize("cuerpo, fragmento", [
    ({"texto": "   ", "ia": "ChatGPT"}, "Pega primero"),
    ({"texto": "hola " * 400, "ia": "  "}, "Elige qué IA"),
    ({"texto": "Una frase corta de prueba. " * 20, "ia": "ChatGPT"}, "al menos 150"),
])
def test_pegar_rechaza_con_mensaje_claro(cliente, rutas, cuerpo, fragmento):
    r = cliente.post("/api/ia/pegar", json=cuerpo)
    assert r.status_code == 422 and fragmento in r.json()["error"]
    assert list(rutas.biblioteca.iterdir()) == []


def test_linea_de_la_capa_de_ia(cliente):
    d = cliente.get("/api/libros").json()
    assert d["linea_ia"] == ("Todavía no tienes textos de IA en tu biblioteca; "
                             "para entrenar hacen falta 3 IA y 30.000 palabras.")
    from detectame.formato import num
    from detectame.textos import contar_palabras

    textos = [(_texto_ia(200), "ChatGPT"), (_texto_ia(300, semilla=4), "chatgpt"), (_texto_ia(250, semilla=5), "Claude")]
    for texto, ia in textos:
        assert cliente.post("/api/ia/pegar", json={"texto": texto, "ia": ia}).status_code == 200
    total = sum(contar_palabras(t) for t, _ in textos)
    d = cliente.get("/api/libros").json()
    assert d["ia_nombres"] == ["ChatGPT", "Claude"] and d["ia_palabras"] == total
    assert d["linea_ia"] == (f"En tu biblioteca tienes textos de 2 IA (ChatGPT, Claude) y {num(total)} palabras; "
                             "para entrenar hacen falta 3 IA y 30.000 palabras.")


def test_pagina_trae_las_cajas_de_ia(cliente):
    pagina = cliente.get("/").text
    for trozo in ("Añadir textos de IA de ejemplo", "Pegar texto de IA", "Qué IA lo escribió", "Recalcular todo de todas formas",
                  'id="linea-ia"', "Llama / Meta AI", "DeepSeek"):
        assert trozo in pagina
    js = cliente.get("/static/app.js").text
    assert "Todo está al día: no hacía falta recalcular." in js and "/api/ia/pegar" in js and "/api/ia/ejemplo" in js


def test_recomponer_devuelve_las_cifras_del_servidor(cliente):
    from tests.test_vista import LIBRO, _datos_libro

    capitulos, grupos = _datos_libro()
    v = {"fuente": "propio", "porcentaje_ia": 0.9, "categoria": "probablemente IA", "fuente_texto": "detector propio"}
    r = cliente.post("/api/recomponer", json={"texto": LIBRO, "capitulos": capitulos, "grupos": grupos, "veredicto": v})
    assert r.status_code == 200
    assert r.json()["veredicto"]["porcentaje_texto"] == "59 %"
    malo = dict(grupos[0], fin=len(LIBRO) + 5)
    r = cliente.post("/api/recomponer", json={"texto": LIBRO, "capitulos": capitulos, "grupos": [malo], "veredicto": v})
    assert r.status_code == 422


def test_la_pagina_no_cuenta_palabras_ni_decide_categorias():
    """Las cifras tras una reescritura las rehace el servidor (/api/recomponer): en la página no quedan
    recuentos de palabras con barra-w o barra-S ni los umbrales de las categorías."""
    js = (Path(web.ESTATICOS) / "app.js").read_text(encoding="utf-8")
    assert "/api/recomponer" in js
    assert not re.search(r"match\(/\\[wS]\+/g", js)
    assert ">= 70" not in js and "<= 30" not in js and "pctEspanol" not in js


# --- Arranque ligero, fallos de Claude, trabajos que no se pisan y memoria --------------------

class ClaudeRoto:
    """Forma de `anthropic.Anthropic` que siempre falla."""

    def __init__(self, error=None):
        self.error = error or ConnectionError("sin red")
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        raise self.error


def test_arranque_no_importa_los_sdk_ni_scikit_learn(tmp_path):
    import subprocess
    import sys

    codigo = (
        "import sys; from detectame.web import app_desde_entorno; "
        f"app = app_desde_entorno({{'DETECTAME_DATOS': r'{tmp_path / 'd'}', "
        "'ANTHROPIC_API_KEY': 'sk-prueba', 'PANGRAM_API_KEY': 'pg-prueba'}); "
        "e = app.state.detectame; "
        "print(e.deps.claude is not None, e.deps.pangram is not None, "
        "[m for m in ('anthropic', 'pangram', 'sklearn', 'scipy', 'joblib') if m in sys.modules])"
    )
    raiz = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=300, cwd=raiz)
    assert r.stdout.strip() == "True True []", r.stderr[-2000:]


def test_cliente_diferido_se_crea_al_usarlo():
    creados = []

    def fabrica():
        creados.append(1)
        return SimpleNamespace(beta="real")

    c = web.ClienteDiferido(fabrica)
    assert creados == []
    assert c.beta == "real" and c.beta == "real" and creados == [1]


def test_detector_ilegible_se_avisa_en_alimentar(tmp_path):
    datos = tmp_path / "d"
    datos.mkdir()
    (datos / "modelo.joblib").write_bytes(b"no es un modelo")
    cliente = TestClient(base_url=LOCAL, app=web.app_desde_entorno({"DETECTAME_DATOS": str(datos)}))
    libros = cliente.get("/api/libros").json()
    assert libros["aviso_detector"].startswith("Hay que volver a entrenar el detector: ")
    assert libros["medicion"] is None and cliente.get("/api/estado").json()["detector"] is False


def test_sin_problemas_no_hay_aviso_de_detector(cliente):
    assert cliente.get("/api/libros").json()["aviso_detector"] is None


def test_entrenar_mientras_se_recalcula_409(cliente, monkeypatch):
    from detectame.referencia import BaseReferencia

    monkeypatch.setattr(web, "puede_entrenar", lambda base: (True, ""))
    respuestas = []
    monkeypatch.setattr(
        BaseReferencia, "recalcular",
        lambda self, progreso=None, todo=False: respuestas.append(cliente.post("/api/entrenar")) or [],
    )
    assert cliente.post("/api/recalcular?todo=1").status_code == 200
    assert respuestas[0].status_code == 409
    assert respuestas[0].json()["error"] == web.ESPERA_RECALCULO


def test_recalcular_mientras_se_entrena_409(cliente, monkeypatch):
    medicion = Medicion(0.9, 0.03, None, 0.85, 10, "2026-11-28T10:00:00", 300_000)
    respuestas = []

    def entrenar_lento(base, ruta):
        respuestas.append(cliente.post("/api/recalcular?todo=1"))
        respuestas.append(cliente.post("/api/entrenar"))
        return medicion

    monkeypatch.setattr(web, "puede_entrenar", lambda base: (True, ""))
    monkeypatch.setattr(web, "entrenar", entrenar_lento)
    assert cliente.post("/api/entrenar").status_code == 200
    assert [r.status_code for r in respuestas] == [409, 409]
    assert respuestas[0].json()["error"] == web.ESPERA_ENTRENAMIENTO
    assert "Ya se está entrenando" in respuestas[1].json()["error"]
    assert cliente.post("/api/recalcular").status_code == 200  # al terminar, se puede


def test_analisis_completo_con_claude_caido_entrega_el_resto(rutas):
    from detectame.demo import DetectorDemo

    cliente = TestClient(app_prueba(deps(claude=ClaudeRoto(), detector=DetectorDemo()), rutas))
    estado = esperar(cliente, analizar(cliente, nivel="completo").json()["tarea"])
    assert estado["estado"] == "hecho"
    inf = estado["informe"]
    assert inf["grupos"] and inf["bloques_fallidos"][0]["servicio"] == "Claude"
    assert any("no lo ha podido leer Claude: no hay conexión con Claude" in a for a in inf["avisos"])


BLOQUE_REANALIZAR = (
    "En definitiva, el pueblo permanecía tranquilo aquella mañana de otoño. "
    "Nadie dijo una palabra mientras dejaba el abrigo mojado sobre la silla rota."
)


def test_reanalizar_con_claude_caido_conserva_los_hallazgos(rutas):
    cliente = TestClient(app_prueba(deps(claude=ClaudeRoto()), rutas))
    previos = [
        {"cita": "Nadie dijo una palabra", "rasgos": [], "explicacion": "Suena plano.", "sugerencia": "Varía.",
         "intensidad": 2, "opinion_del_modelo": True},
        {"cita": "una frase que ya no está en el tramo", "explicacion": "x"},
    ]
    r = cliente.post("/api/reanalizar_bloque", json={
        "texto": BLOQUE_REANALIZAR, "modo": "corrector", "nivel": "completo", "hallazgos_previos": previos,
    })
    assert r.status_code == 200
    d = r.json()
    [h] = d["hallazgos"]
    ini = BLOQUE_REANALIZAR.index("Nadie dijo una palabra")
    assert (h["tramo"]["inicio"], h["tramo"]["fin"]) == (ini, ini + len("Nadie dijo una palabra"))
    assert h["explicacion"] == "Suena plano." and h["intensidad"] == 2
    assert d["claude_fallo"] is True and any(m["tipo"] == "hallazgo" for m in d["marcas"])
    assert "se conserva la explicación" in d["aviso"] and "no hay conexión con Claude" in d["aviso"]


def test_reanalizar_con_claude_caido_sin_previos_lo_dice(rutas):
    cliente = TestClient(app_prueba(deps(claude=ClaudeRoto(KeyError("x"))), rutas))
    r = cliente.post("/api/reanalizar_bloque", json={"texto": BLOQUE_REANALIZAR, "modo": "corrector", "nivel": "completo"})
    d = r.json()
    assert r.status_code == 200 and d["hallazgos"] == [] and d["claude_fallo"] is True
    assert "error interno" in d["aviso"] and "KeyError" not in d["aviso"]


def test_reanalizar_bien_no_marca_fallo(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    r = cliente.post("/api/reanalizar_bloque", json={"texto": BLOQUE_REANALIZAR, "modo": "corrector", "nivel": "completo"})
    assert r.json()["claude_fallo"] is False and "aviso" not in r.json()


def _lanzar(cliente, modo="corrector"):
    tarea = analizar(cliente, nivel="rapido", modo=modo).json()["tarea"]
    esperar(cliente, tarea)
    return tarea


def test_tareas_terminadas_se_podan(rutas, monkeypatch):
    reloj = [1000.0]
    monkeypatch.setattr(web, "_ahora", lambda: reloj[0])
    app = app_prueba(deps(), rutas)
    cliente = TestClient(app)
    viejas = [_lanzar(cliente) for _ in range(3)]
    juez = _lanzar(cliente, "juez")
    reloj[0] += 2 * 3600  # dos horas después
    nueva = _lanzar(cliente)
    vivas = set(app.state.detectame.tareas)
    assert vivas == {nueva, juez}  # la última de cada modo; lo de hace más de una hora, fuera
    assert cliente.get(f"/api/tareas/{viejas[0]}").status_code == 404


def test_tareas_recientes_tienen_tope(rutas, monkeypatch):
    monkeypatch.setattr(web, "_ahora", lambda: 5.0)
    monkeypatch.setattr(web, "MAX_TAREAS", 3)
    app = app_prueba(deps(), rutas)
    cliente = TestClient(app)
    ids = [_lanzar(cliente) for _ in range(6)]
    assert set(app.state.detectame.tareas) == set(ids[-3:])

def test_sin_componente_de_pangram_se_dice_claro(monkeypatch):
    import builtins

    from detectame.analisis import analizar as analizar_texto
    from detectame.pangram_cliente import SIN_COMPONENTE
    from tests.test_analisis import deps_falsas

    texto = parrafos(3, 60)
    d = deps_falsas(texto)
    d.pangram = web.cliente_pangram("pg-prueba")
    original = builtins.__import__

    def sin_pangram(nombre, *a, **k):
        if nombre.split(".")[0] == "pangram":
            raise ImportError(nombre)
        return original(nombre, *a, **k)

    monkeypatch.setattr(builtins, "__import__", sin_pangram)
    inf = analizar_texto(texto, "juez", d)
    assert inf.hallazgos  # Claude sigue funcionando
    assert any(a.startswith("No se ha podido cargar el componente de Pangram") for a in inf.avisos)
    assert SIN_COMPONENTE in inf.avisos and not any("formato esperado" in a for a in inf.avisos)


def test_reanalizar_conserva_la_opinion_del_modelo(rutas):
    cliente = TestClient(app_prueba(deps(claude=ClaudeRoto()), rutas))
    previos = [
        {"cita": "el pueblo permanecía tranquilo aquella mañana", "rasgos": ["cabe_destacar"], "explicacion": "a",
         "opinion_del_modelo": False},
        {"cita": "Nadie dijo una palabra", "rasgos": [], "explicacion": "b", "opinion_del_modelo": True},
        {"cita": "dejaba el abrigo mojado", "rasgos": ["rasgo_inventado"], "explicacion": "c", "opinion_del_modelo": False},
        {"cita": "Nadie dijo una palabra", "explicacion": "repetido"},
    ]
    r = cliente.post("/api/reanalizar_bloque", json={
        "texto": BLOQUE_REANALIZAR, "modo": "corrector", "nivel": "completo", "hallazgos_previos": previos,
    }).json()
    por_explicacion = {h["explicacion"]: h for h in r["hallazgos"]}
    assert set(por_explicacion) == {"a", "b", "c"}  # el repetido no se duplica
    assert por_explicacion["a"]["opinion_del_modelo"] is False and por_explicacion["a"]["rasgos"] == ["cabe_destacar"]
    assert por_explicacion["b"]["opinion_del_modelo"] is True
    assert por_explicacion["c"]["opinion_del_modelo"] is True and por_explicacion["c"]["rasgos"] == []
    assert [h["tramo"]["inicio"] for h in r["hallazgos"]] == sorted(h["tramo"]["inicio"] for h in r["hallazgos"])

# --- Revisión 2 · errores de funcionamiento ------------------------------------------------

def _error_anthropic(codigo):
    import anthropic
    import httpx2

    peticion = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    respuesta = httpx2.Response(codigo, request=peticion, headers={"request-id": "req_secreto"})
    clase = {401: anthropic.AuthenticationError, 429: anthropic.RateLimitError}.get(codigo, anthropic.InternalServerError)
    return clase(f"Error code: {codigo} - {{'type': 'error', 'request_id': 'req_secreto'}}", response=respuesta, body=None)


def test_analisis_completo_con_clave_mala_acaba_en_error_claro(rutas):
    cliente = TestClient(app_prueba(deps(claude=ClaudeRoto(_error_anthropic(401))), rutas))
    estado = esperar(cliente, analizar(cliente, nivel="completo").json()["tarea"])
    assert estado["estado"] == "error"
    assert estado["error"] == "La clave de Anthropic no es válida: revísala en Ajustes."


@pytest.mark.parametrize("error, esperado", [
    (lambda: _error_anthropic(401), "la clave de Anthropic no es válida: revísala en Ajustes"),
    (lambda: _error_anthropic(429), "límite de uso de Claude"),
    (lambda: _error_anthropic(529), "saturado"),
    (lambda: ConnectionError("sin red"), "no hay conexión con Claude"),
    (lambda: KeyError("interno"), "error interno del programa"),
])
def test_humanizar_explica_los_errores_de_claude_en_espanol(rutas, error, esperado):
    cliente = TestClient(app_prueba(deps(claude=ClaudeRoto(error())), rutas))
    texto = parrafos(3, 60)
    r = cliente.post("/api/humanizar", json={"texto": texto, "inicio": 0, "fin": 50, "modo": "corrector"})
    assert r.status_code == 422
    mensaje = r.json()["error"]
    assert mensaje.startswith("No se han podido proponer alternativas: ") and esperado in mensaje
    assert "req_" not in mensaje and "Error code" not in mensaje and "KeyError" not in mensaje


def test_aviso_de_reanalizar_concuerda_en_singular_y_plural(rutas):
    cliente = TestClient(app_prueba(deps(claude=ClaudeRoto()), rutas))
    uno = [{"cita": "Nadie dijo una palabra", "explicacion": "a"}]
    dos = uno + [{"cita": "el pueblo permanecía tranquilo", "explicacion": "b"}]
    cuerpo = {"texto": BLOQUE_REANALIZAR, "modo": "corrector", "nivel": "completo"}
    singular = cliente.post("/api/reanalizar_bloque", json={**cuerpo, "hallazgos_previos": uno}).json()["aviso"]
    plural = cliente.post("/api/reanalizar_bloque", json={**cuerpo, "hallazgos_previos": dos}).json()["aviso"]
    assert "se conserva la explicación de antes que sigue en el texto" in singular
    assert "se conservan las 2 explicaciones de antes que siguen en el texto" in plural


def test_poda_no_borra_completos_recien_terminados(rutas, monkeypatch):
    reloj = [1000.0]
    monkeypatch.setattr(web, "_ahora", lambda: reloj[0])
    app = app_prueba(deps(), rutas)
    cliente = TestClient(app)
    completo_corrector = esperar_id(cliente, analizar(cliente, nivel="completo", modo="corrector").json()["tarea"])
    completo_juez = esperar_id(cliente, analizar(cliente, nivel="completo", modo="juez").json()["tarea"])
    reloj[0] += 5
    for _ in range(8):
        _lanzar(cliente, "juez")
    assert cliente.get(f"/api/tareas/{completo_corrector}").status_code == 200
    assert cliente.get(f"/api/tareas/{completo_juez}").status_code == 200


def esperar_id(cliente, tarea):
    esperar(cliente, tarea)
    return tarea


def test_la_pagina_y_sus_scripts_se_revalidan_tras_actualizar(cliente):
    """Sin Cache-Control, la ventana podía seguir con los scripts de la versión anterior tras actualizar."""
    assert cliente.get("/static/comun.js").headers["cache-control"] == "no-cache"
    assert cliente.get("/").headers["cache-control"] == "no-cache"
