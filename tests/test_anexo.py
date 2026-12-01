"""El anexo «Rasgos de IA» cubre todos los rasgos y sus ejemplos los detecta el propio programa."""

import re
from pathlib import Path

import pytest
import yaml
from tests.test_web import TestClient

from detectame.metricas import METRICAS, buscar_rasgos, cargar_rasgos

ANEXO = Path(__file__).resolve().parent.parent / "detectame" / "datos" / "anexo_rasgos.yaml"


@pytest.fixture
def cliente_web(tmp_path):
    from detectame.web import Rutas
    from tests.test_web import app_prueba, deps

    return TestClient(app_prueba(deps(), Rutas(datos=tmp_path / "datos", biblioteca=tmp_path / "biblioteca")))


def _anexo():
    return yaml.safe_load(ANEXO.read_text(encoding="utf-8"))


def test_anexo_cubre_todos_los_rasgos_y_metricas():
    d = _anexo()
    assert [r["id"] for r in d["rasgos"]] == [r.id for r in cargar_rasgos()]
    assert {m["id"] for m in d["metricas"]} == set(METRICAS)
    for r in d["rasgos"]:
        assert r["por_que"].strip() and r["ejemplos"] and r["en_su_lugar"].strip()


def test_cada_ejemplo_lo_detecta_su_rasgo():
    rasgos = {r.id: r for r in cargar_rasgos()}
    for r in _anexo()["rasgos"]:
        if not rasgos[r["id"]].patrones:
            continue  # inicios_repetidos se mide con las métricas
        for ejemplo in r["ejemplos"]:
            assert any(c.rasgo_id == r["id"] for c in buscar_rasgos(ejemplo, [rasgos[r["id"]]])), (r["id"], ejemplo)


def test_las_alternativas_no_tienen_el_rasgo():
    rasgos = {r.id: r for r in cargar_rasgos()}
    for r in _anexo()["rasgos"]:
        assert not buscar_rasgos(r["en_su_lugar"], [rasgos[r["id"]]]), (r["id"], r["en_su_lugar"])


# --- Cargador, ruta y pestaña -------------------------------------------------------------

def test_cargador_une_rasgos_y_anexo():
    from detectame.anexo import COMO_SE_MIDE_PATRON, RUTA_ANEXO, cargar_anexo
    from detectame.rutas import ruta_paquete

    assert RUTA_ANEXO == ruta_paquete("datos", "anexo_rasgos.yaml")  # vale también dentro del instalador
    a = cargar_anexo()
    assert a["aviso"].startswith("Ningún rasgo prueba nada")
    originales = cargar_rasgos()
    assert [r["id"] for r in a["rasgos"]] == [r.id for r in originales]
    por_id = {r["id"]: r for r in a["rasgos"]}
    for r in originales:
        e = por_id[r.id]
        assert e["nombre"] == r.nombre and e["descripcion"] == r.descripcion
        assert e["por_que"] and e["en_su_lugar"] and e["como_se_mide"]
        assert "\n" not in e["por_que"]
        if r.patrones:
            assert e["como_se_mide"] == COMO_SE_MIDE_PATRON
            for ej in e["ejemplos"]:
                assert ej["marcas"], (r.id, ej["texto"])
                for m in ej["marcas"]:
                    assert 0 <= m["inicio"] < m["fin"] <= len(ej["texto"])
        else:
            assert "párrafo" in e["como_se_mide"]  # inicios_repetidos trae su propia explicación
            assert all(not ej["marcas"] for ej in e["ejemplos"])
    assert "tres veces" in COMO_SE_MIDE_PATRON
    assert [m["id"] for m in a["metricas"]] == list(METRICAS)
    assert all(m["nombre"] and m["por_que"] and m["ejemplo"] and m["como_se_mide"] for m in a["metricas"])


def test_marcas_exactas_en_el_ejemplo():
    from detectame.anexo import cargar_anexo

    no_solo = next(r for r in cargar_anexo()["rasgos"] if r["id"] == "no_solo_sino")
    ej = no_solo["ejemplos"][0]
    m = ej["marcas"][0]
    assert ej["texto"][m["inicio"]:m["fin"]].lower().startswith("no solo")
    # En español de la base no hay caracteres fuera del plano básico: las posiciones del navegador coinciden.
    assert (m["inicio_js"], m["fin_js"]) == (m["inicio"], m["fin"])


def test_posiciones_utf16_con_emoji():
    from detectame.anexo import _utf16

    assert _utf16("😀 no solo", 2) == 3


def test_ruta_api_rasgos(cliente_web):
    r = cliente_web.get("/api/rasgos")
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {"aviso", "rasgos", "metricas"}
    assert len(d["rasgos"]) == len(cargar_rasgos()) and len(d["metricas"]) == len(METRICAS)


def test_pestana_rasgos_en_la_portada(cliente_web):
    from detectame import web

    portada = cliente_web.get("/").text
    pestanas = re.findall(r'data-vista="(\w+)"', portada)
    assert pestanas == ["corrector", "juez", "rasgos", "alimentar", "configuracion"]
    assert '<span class="etiqueta-nav">Rasgos de IA</span>' in portada
    assert 'id="vista-rasgos"' in portada and 'id="rasgos-cuerpo"' in portada
    app = (Path(web.ESTATICOS) / "app.js").read_text(encoding="utf-8")
    assert 'api("/api/rasgos")' in app
    for texto in ("Por qué suena a IA", "Escrito por una persona", "Cómo lo mide el programa",
                  "Medidas de las frases y del vocabulario"):
        assert texto in app
    css = (Path(web.ESTATICOS) / "estilo.css").read_text(encoding="utf-8")
    bloque = css[css.index("/* Rasgos de IA */"):]
    assert "#" not in re.sub(r"/\*.*?\*/", "", bloque, flags=re.S)  # solo variables del tema, ningún color fijo
