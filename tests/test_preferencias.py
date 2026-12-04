"""Preferencias del usuario en su carpeta de datos: sin conexión, variedad del español y «Esto es mi estilo»."""

import json

import pytest

from detectame.preferencias import (
    VARIEDAD_POR_DEFECTO,
    VARIEDADES,
    EstiloRechazado,
    Preferencias,
    anadir_estilo,
    cargar_preferencias,
    descripcion_variedad,
    guardar_preferencias,
    normalizar_expresion,
    quitar_estilo,
)


def test_por_defecto_sin_archivo(tmp_path):
    p = cargar_preferencias(tmp_path / "preferencias.json")
    assert p == Preferencias()
    assert p.sin_conexion is False and p.variedad == VARIEDAD_POR_DEFECTO == "es" and p.estilo == []


def test_se_guarda_y_se_lee(tmp_path):
    ruta = tmp_path / "datos" / "preferencias.json"
    p = Preferencias(sin_conexion=True, variedad="rioplatense")
    guardar_preferencias(ruta, p)
    assert cargar_preferencias(ruta) == p
    assert json.loads(ruta.read_text(encoding="utf-8"))["variedad"] == "rioplatense"
    assert not list(ruta.parent.glob("*.tmp"))


def test_archivo_danado_o_valores_raros_vuelven_al_defecto(tmp_path):
    ruta = tmp_path / "preferencias.json"
    ruta.write_text("{esto no es json", encoding="utf-8")
    assert cargar_preferencias(ruta) == Preferencias()
    ruta.write_text(json.dumps({"sin_conexion": "sí", "variedad": "marciano", "estilo": [{"x": 1}, 3]}), encoding="utf-8")
    p = cargar_preferencias(ruta)
    assert p.sin_conexion is False and p.variedad == "es" and p.estilo == []


def test_las_siete_variedades():
    assert list(VARIEDADES) == ["es", "mx", "rioplatense", "co", "cl", "caribe", "neutro"]
    assert VARIEDADES["rioplatense"]["nombre"] == "Argentina y Río de la Plata"
    assert "España" in descripcion_variedad("es")
    assert descripcion_variedad("desconocida") == descripcion_variedad("es")


def test_estilo_por_rasgo_y_por_expresion():
    p = Preferencias()
    p, e1 = anadir_estilo(p, clave="cabe_destacar", nombre="«Cabe destacar»")
    p, e2 = anadir_estilo(p, expresion="  Y   entonces, de repente ")
    assert e1["tipo"] == "rasgo" and e1["clave"] == "cabe_destacar"
    assert e2["tipo"] == "expresion" and e2["texto"] == "y entonces, de repente"
    # Repetir no duplica.
    p, e3 = anadir_estilo(p, clave="cabe_destacar", nombre="otra vez")
    assert e3["id"] == e1["id"] and len(p.estilo) == 2
    p = quitar_estilo(p, e1["id"])
    assert [e["id"] for e in p.estilo] == [e2["id"]]
    with pytest.raises(EstiloRechazado):
        quitar_estilo(p, "no-existe")


def test_estilo_rechaza_lo_vacio_y_lo_largo():
    with pytest.raises(EstiloRechazado):
        anadir_estilo(Preferencias())
    with pytest.raises(EstiloRechazado):
        anadir_estilo(Preferencias(), expresion="   ")
    with pytest.raises(EstiloRechazado, match="corta"):
        anadir_estilo(Preferencias(), expresion="palabra " * 60)


def test_normalizar_expresion():
    assert normalizar_expresion(" Cabe\n DESTACAR ") == "cabe destacar"
