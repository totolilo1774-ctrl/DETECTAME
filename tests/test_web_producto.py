"""API de las funciones de producto: base de partida, sin conexión, variedad, «Esto es mi estilo»,
informe para el autor y margen del veredicto."""

import json
import sqlite3
from pathlib import Path

import pytest

from detectame.demo import PangramDemo
from detectame.preferencias import ruta_preferencias
from detectame.referencia import RUTA_BASE_INICIAL, BaseReferencia
from tests.test_analisis import DetectorFalso, parrafos
from tests.test_web import TestClient, analizar, app_prueba, deps, esperar, rutas  # noqa: F401  (fixture)


@pytest.fixture
def cliente(rutas):
    return TestClient(app_prueba(deps(), rutas))


# --- Base de partida -------------------------------------------------------------------------

def test_oferta_importar_y_quitar(cliente, rutas):
    info = cliente.get("/api/libros").json()["base_inicial"]
    assert info["oferta"] == "Empezar con 28 clásicos de dominio público (2,7 millones de palabras)"
    assert info["disponible"] and info["al_dia"] and info["en_tu_base"] == 0 and info["aviso"] is None
    r = cliente.post("/api/base_inicial")
    assert r.status_code == 200 and r.json()["anadidos"] == 28
    d = cliente.get("/api/libros").json()
    assert d["base_inicial"]["en_tu_base"] == 28
    assert all(lb["de_serie"] for lb in d["libros"]) and d["palabras_originales"] >= 2_000_000
    # Idempotente.
    assert cliente.post("/api/base_inicial").json()["anadidos"] == 0
    # Quitar uno suelto no intenta borrar ningún archivo; quitar todos deja la base vacía.
    uno = d["libros"][0]["id"]
    assert cliente.delete(f"/api/libros/{uno}").status_code == 204
    assert cliente.delete("/api/base_inicial").json()["quitados"] == 27
    assert cliente.get("/api/libros").json()["libros"] == []


def test_recalcular_explica_los_de_serie(cliente):
    cliente.post("/api/base_inicial")
    r = cliente.post("/api/recalcular?todo=1").json()
    assert r["recalculados"] == 0
    assert any("se recalculan al actualizar el programa" in a for a in r["avisos"])


def test_base_de_partida_antigua_no_se_importa(rutas, tmp_path):
    vieja = tmp_path / "vieja.sqlite"
    vieja.write_bytes(Path(RUTA_BASE_INICIAL).read_bytes())
    with sqlite3.connect(vieja) as c:
        c.execute("UPDATE meta SET valor = '1' WHERE clave = 'version_metricas'")
    cliente = TestClient(app_prueba(deps(), rutas, base_inicial=vieja))
    info = cliente.get("/api/libros").json()["base_inicial"]
    assert info["al_dia"] is False and "actualizar el programa" in info["aviso"]
    r = cliente.post("/api/base_inicial")
    assert r.status_code == 409 and "actualizar el programa" in r.json()["error"]


def test_al_arrancar_se_cambian_los_de_serie_viejos(rutas):
    rutas.datos.mkdir(parents=True)
    base = BaseReferencia(rutas.base)
    base.importar_base_inicial()
    with base._con:
        base._con.execute("UPDATE libros_version SET version = '1/40'")
    base.cerrar()
    cliente = TestClient(app_prueba(deps(), rutas))
    d = cliente.get("/api/libros").json()
    assert d["pendientes"] == 0 and len(d["libros"]) == 28


# --- Sin conexión ----------------------------------------------------------------------------

def test_sin_conexion_se_guarda_y_el_servidor_rechaza(rutas):
    claude, pangram = deps().claude, PangramDemo()
    cliente = TestClient(app_prueba(deps(pangram=pangram), rutas))
    assert cliente.get("/api/estado").json()["sin_conexion"] is False
    r = cliente.post("/api/preferencias", json={"sin_conexion": True})
    assert r.status_code == 200 and r.json()["sin_conexion"] is True
    assert json.loads(ruta_preferencias(rutas.datos).read_text(encoding="utf-8"))["sin_conexion"] is True
    assert cliente.get("/api/estado").json()["sin_conexion"] is True

    r = analizar(cliente, nivel="completo")
    assert r.status_code == 409 and "sin conexión" in r.json()["error"]
    texto = parrafos(3, 60)
    r = cliente.post("/api/humanizar", json={"texto": texto, "inicio": 0, "fin": 50})
    assert r.status_code == 409
    # El rápido sigue funcionando.
    tarea = analizar(cliente, nivel="rapido").json()["tarea"]
    assert esperar(cliente, tarea)["estado"] == "hecho"
    # Reanalizar un tramo en «completo» no llama a Claude: solo cifras, con un aviso.
    llamadas = len(getattr(claude, "llamadas", []) or [])
    r = cliente.post("/api/reanalizar_bloque", json={"texto": texto, "modo": "corrector", "nivel": "completo"})
    assert r.status_code == 200 and "Sin conexión" in r.json()["aviso"]
    assert len(getattr(claude, "llamadas", []) or []) == llamadas
    # Al reiniciar el programa sigue sin conexión.
    otro = TestClient(app_prueba(deps(), rutas))
    assert otro.get("/api/estado").json()["sin_conexion"] is True


def test_el_cliente_vigilado_corta_a_mitad_de_camino():
    from detectame.web import SinConexion, _Vigilado

    apagado = {"si": False}
    v = _Vigilado(PangramDemo(), lambda: apagado["si"])
    assert callable(v.predict)
    apagado["si"] = True
    with pytest.raises(SinConexion):
        v.predict("x")


# --- Variedad ----------------------------------------------------------------------------------

def test_variedad_se_guarda_y_llega_al_informe(rutas):
    cliente = TestClient(app_prueba(deps(detector=DetectorFalso(0.6)), rutas))
    pref = cliente.get("/api/preferencias").json()
    assert pref["variedad"] == "es" and len(pref["variedades"]) == 7
    assert cliente.post("/api/preferencias", json={"variedad": "marciano"}).status_code == 422
    r = cliente.post("/api/preferencias", json={"variedad": "mx"}).json()
    assert r["variedad"] == "mx" and r["variedad_texto"] == "México"
    app = cliente.app
    assert app.state.detectame.deps.ajustes.variedad == "mx"
    tarea = analizar(cliente, nivel="rapido").json()["tarea"]
    assert esperar(cliente, tarea)["informe"]["variedad"] == "mx"


# --- Esto es mi estilo -------------------------------------------------------------------------

def test_estilo_anadir_listar_quitar(cliente):
    assert cliente.get("/api/estilo").json()["estilo"] == []
    assert cliente.post("/api/estilo", json={"clave": "no_existe"}).status_code == 422
    r = cliente.post("/api/estilo", json={"clave": "variacion_frases"}).json()
    e = r["entrada"]
    assert e["tipo"] == "rasgo" and e["nombre"]
    cliente.post("/api/estilo", json={"expresion": "Cabe destacar"})
    assert len(cliente.get("/api/estilo").json()["estilo"]) == 2
    assert len(cliente.get("/api/preferencias").json()["estilo"]) == 2
    assert cliente.delete(f"/api/estilo/{e['id']}").status_code == 200
    assert cliente.delete(f"/api/estilo/{e['id']}").status_code == 404
    assert [x["texto"] for x in cliente.get("/api/estilo").json()["estilo"]] == ["cabe destacar"]


def test_estilo_oculta_marcas_solo_en_el_corrector(rutas):
    cliente = TestClient(app_prueba(deps(), rutas))
    texto = parrafos(3, 60)

    def marcas(modo):
        tarea = analizar(cliente, texto=texto, modo=modo, nivel="completo").json()["tarea"]
        return esperar(cliente, tarea)["informe"]

    antes = marcas("corrector")
    cortas = [m for m in antes["marcas"] if m["fin"] - m["inicio"] <= 200]
    assert cortas, "el análisis de prueba debería señalar algo"
    m = cortas[0]
    assert cliente.post("/api/estilo", json={"expresion": antes["texto"][m["inicio"]:m["fin"]]}).status_code == 200
    despues = marcas("corrector")
    assert despues["marcas_ocultas"] > 0 and len(despues["marcas"]) < len(antes["marcas"])
    assert despues["veredicto"] == antes["veredicto"]  # las cifras no cambian
    assert marcas("juez")["marcas_ocultas"] == 0


# --- Informe para el autor y margen ----------------------------------------------------------

def test_informe_para_el_autor(rutas):
    cliente = TestClient(app_prueba(deps(detector=DetectorFalso(0.8)), rutas))
    tarea = analizar(cliente, modo="juez", nivel="rapido").json()["tarea"]
    inf = esperar(cliente, tarea)["informe"]
    v = inf["veredicto"]
    assert v["etiqueta"] and v["margen_texto"] == "margen sin medir"
    r = cliente.post("/api/informe.pdf", json={"informe": inf, "para": "autor"})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert "informe-para-el-autor.pdf" in r.headers["content-disposition"]
    assert cliente.post("/api/informe.pdf", json={"informe": inf, "para": "vecino"}).status_code == 422


def test_pangram_captura_sin_conexion():
    from detectame.pangram_cliente import PangramNoDisponible, analizar_con_pangram
    from detectame.web import SinConexion

    class _PangramCortado:
        def predict(self, texto, model="default"):
            raise SinConexion("sin conexión")

    with pytest.raises(PangramNoDisponible) as exc:
        analizar_con_pangram("Texto de prueba.", _PangramCortado())
    assert "no hay conexión" in str(exc.value)


def test_interfaz_margen_sin_colision_y_avisos_sin_conexion():
    from pathlib import Path
    estatico = Path(__file__).resolve().parent.parent / "detectame" / "static"
    comun = (estatico / "comun.js").read_text(encoding="utf-8")
    css = (estatico / "estilo.css").read_text(encoding="utf-8")
    index = (estatico / "index.html").read_text(encoding="utf-8")
    resultados = (estatico / "resultados.html").read_text(encoding="utf-8")
    assert 'class: "margen-cifra"' in comun
    assert ".veredicto .cifra .margen-cifra" in css
    assert ".estilo-propio" in css
    assert 'id="aviso-sin-conexion"' in index
    assert 'id="aviso-sin-conexion"' in resultados
