"""Pruebas del modo de evaluación de 7 días (sin tocar la versión completa)."""

from __future__ import annotations

import json

from detectame.evaluacion import evaluar_prueba


def test_sin_marca_no_es_prueba(tmp_path):
    est = evaluar_prueba(tmp_path, ruta_marca=tmp_path / "no_existe.json")
    assert est.es_prueba is False
    assert est.caducada is False
    assert not (tmp_path / "evaluacion.json").exists()


def test_prueba_siete_dias_y_caducidad(tmp_path):
    marca = tmp_path / "_evaluacion.json"
    marca.write_text(json.dumps({"dias": 7}), encoding="utf-8")
    t0 = 1_700_000_000

    e1 = evaluar_prueba(tmp_path, ahora=t0, ruta_marca=marca)
    assert e1.es_prueba and not e1.caducada and e1.dias_restantes == 7

    e6 = evaluar_prueba(tmp_path, ahora=t0 + 6 * 86400, ruta_marca=marca)
    assert e6.es_prueba and not e6.caducada and e6.dias_restantes == 1

    e7 = evaluar_prueba(tmp_path, ahora=t0 + 7 * 86400 + 5, ruta_marca=marca)
    assert e7.es_prueba and e7.caducada and e7.dias_restantes == 0

    # Si retrasan el reloj tras caducar, sigue caducada
    e_atras = evaluar_prueba(tmp_path, ahora=t0 + 86400, ruta_marca=marca)
    assert e_atras.caducada and e_atras.reloj_alterado


def test_archivo_manipulado_caduca(tmp_path):
    marca = tmp_path / "_evaluacion.json"
    marca.write_text(json.dumps({"dias": 7}), encoding="utf-8")
    evaluar_prueba(tmp_path, ahora=1_700_000_000, ruta_marca=marca)
    (tmp_path / "evaluacion.json").write_text(
        json.dumps({"inicio": 1_900_000_000, "ultimo_visto": 1_900_000_000, "firma": "falsa"}),
        encoding="utf-8",
    )
    est = evaluar_prueba(tmp_path, ahora=1_700_000_100, ruta_marca=marca)
    assert est.es_prueba and est.caducada and est.reloj_alterado
