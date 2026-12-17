"""Pruebas del almacén local de sesiones y versiones."""

import pytest

from detectame.sesiones import (
    MAX_VERSIONES,
    borrar_sesion,
    cargar_sesion,
    guardar_sesion,
    listar_sesiones,
)
from tests.test_web import DetectorFalso, TestClient, app_prueba, deps, parrafos, rutas  # noqa: F401


def _inf(texto: str, pct: float, marcas: int) -> dict:
    return {
        "texto": texto,
        "palabras": len(texto.split()),
        "veredicto": {"porcentaje_ia": pct, "porcentaje_texto": f"{int(pct)} %"},
        "marcas": [{"id": i} for i in range(marcas)],
        "grupos": [],
    }


def test_guardar_listar_cargar_y_borrar(tmp_path):
    res = guardar_sesion(tmp_path, informe=_inf("Capítulo uno de prueba.", 42.0, 5), modo="corrector", titulo="Cap 1")
    assert res["titulo"] == "Cap 1"
    assert res["num_versiones"] == 1
    assert res["porcentaje_texto"] == "42 %"
    assert res["marcas_n"] == 5

    lista = listar_sesiones(tmp_path, modo="corrector")
    assert len(lista) == 1
    assert lista[0]["id"] == res["id"]
    assert listar_sesiones(tmp_path, modo="juez") == []

    # Añadir segunda versión a la misma sesión
    res2 = guardar_sesion(
        tmp_path,
        informe=_inf("Capítulo uno corregido y más natural.", 15.0, 1),
        modo="corrector",
        etiqueta="Tras pulir",
        sesion_id=res["id"],
    )
    assert res2["id"] == res["id"]
    assert res2["num_versiones"] == 2
    assert res2["primera_version"]["porcentaje_texto"] == "42 %"
    assert res2["porcentaje_texto"] == "15 %"

    v0 = cargar_sesion(tmp_path, res["id"], version=0)
    assert v0["version_activa"] == 0
    assert v0["informe"]["texto"] == "Capítulo uno de prueba."

    v_ult = cargar_sesion(tmp_path, res["id"])
    assert v_ult["version_activa"] == 1
    assert "corregido" in v_ult["informe"]["texto"]

    assert borrar_sesion(tmp_path, res["id"]) is True
    assert borrar_sesion(tmp_path, res["id"]) is False
    assert listar_sesiones(tmp_path) == []


def test_conserva_version_inicial_al_superar_limite(tmp_path):
    res = guardar_sesion(tmp_path, informe=_inf("v0", 80.0, 10), etiqueta="Inicial")
    sid = res["id"]
    for i in range(1, MAX_VERSIONES + 4):
        res = guardar_sesion(tmp_path, informe=_inf(f"v{i}", float(80 - i), 1), etiqueta=f"Rev {i}", sesion_id=sid)
    assert res["num_versiones"] == MAX_VERSIONES
    assert res["versiones"][0]["etiqueta"] == "Inicial"
    assert res["versiones"][-1]["etiqueta"] == f"Rev {MAX_VERSIONES + 3}"


def test_id_invalido_rechazado(tmp_path):
    with pytest.raises(ValueError):
        cargar_sesion(tmp_path, "../otro")
    with pytest.raises(ValueError):
        borrar_sesion(tmp_path, "no-valido!")


def test_endpoints_sesiones_y_estilo_autor(rutas):
    cliente = TestClient(app_prueba(deps(detector=DetectorFalso(0.3)), rutas))

    # 1. Informe de estilo del autor
    r_est = cliente.post(
        "/api/estilo_autor",
        json={"texto": "De repente miró la puerta. De repente dijo sonriendo que realmente era tarde."},
    )
    assert r_est.status_code == 200
    datos_est = r_est.json()
    assert any(e["texto"] == "de repente" for e in datos_est["muletillas"]["expresiones"])
    assert datos_est["linea"]["etiquetas_dialogo"]["total"] == 1
    assert datos_est["linea"]["relleno"]["total"] >= 1

    # 2. Guardar, listar, cargar y borrar sesión
    r_post = cliente.post(
        "/api/sesiones",
        json={"informe": _inf("Texto de prueba.", 30.0, 2), "modo": "corrector", "titulo": "Prueba API"},
    )
    assert r_post.status_code == 200
    sid = r_post.json()["id"]

    r_list = cliente.get("/api/sesiones?modo=corrector")
    assert r_list.status_code == 200
    assert any(s["id"] == sid for s in r_list.json())

    r_get = cliente.get(f"/api/sesiones/{sid}")
    assert r_get.status_code == 200
    assert r_get.json()["informe"]["texto"] == "Texto de prueba."

    r_del = cliente.delete(f"/api/sesiones/{sid}")
    assert r_del.status_code == 204
