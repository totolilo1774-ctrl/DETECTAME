"""La base inicial que trae el programa (clásicos de dominio público) y su catálogo cuadran entre sí."""

import json
import sqlite3
from pathlib import Path

import pytest

from detectame.metricas import METRICAS, cargar_rasgos
from detectame.referencia import (
    ANIO_CORTE,
    MIN_PALABRAS_PARRAFO,
    VERSION_MEDIDA,
    VERSION_METRICAS,
    BaseReferencia,
)

CARPETA = Path(__file__).resolve().parents[1] / "detectame" / "datos" / "base_inicial"
RUTA_BASE = CARPETA / "base_inicial.sqlite"
RUTA_CATALOGO = CARPETA / "catalogo.json"
ULTIMO_ANIO_MUERTE_DP = 1945  # España: 80 años post mortem para quien murió antes de 1987


@pytest.fixture(scope="module")
def catalogo() -> dict:
    return json.loads(RUTA_CATALOGO.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def con():
    # Solo lectura: el test no debe cambiar el archivo que se distribuye.
    c = sqlite3.connect(f"file:{RUTA_BASE.as_posix()}?mode=ro", uri=True)
    yield c
    c.close()


def test_existen_los_dos_archivos():
    assert RUTA_BASE.is_file()
    assert RUTA_CATALOGO.is_file()


def test_numero_de_obras_y_palabras_cuadran(catalogo, con):
    obras = catalogo["obras"]
    assert 20 <= len(obras) <= 30
    assert con.execute("SELECT COUNT(*) FROM libros").fetchone()[0] == len(obras)
    total = con.execute("SELECT SUM(palabras) FROM libros").fetchone()[0]
    assert total == catalogo["palabras_totales"] == sum(o["palabras"] for o in obras)
    assert total >= 2_000_000


def test_cada_obra_del_catalogo_esta_en_la_base_tal_cual(catalogo, con):
    for o in catalogo["obras"]:
        fila = con.execute(
            "SELECT autor, titulo, anio, capa, palabras, huella, ruta FROM libros WHERE id = ?", (o["id_base"],)
        ).fetchone()
        assert fila is not None, o["titulo"]
        assert fila == (o["autor"], o["titulo"], o["anio"], "clasicos", o["palabras"], o["huella_texto"],
                        f"gutenberg:{o['gutenberg']}")
        grupos = con.execute("SELECT COUNT(*) FROM parrafos WHERE libro_id = ?", (o["id_base"],)).fetchone()[0]
        assert grupos == o["grupos_parrafos"]


def test_ningun_libro_vacio(con):
    assert con.execute("SELECT COUNT(*) FROM libros WHERE palabras < 10000").fetchone()[0] == 0
    sin_grupos = con.execute(
        "SELECT COUNT(*) FROM libros l WHERE NOT EXISTS (SELECT 1 FROM parrafos p WHERE p.libro_id = l.id)"
    ).fetchone()[0]
    assert sin_grupos == 0
    # Todos los rasgos del programa tienen su recuento (aunque sea 0) en cada libro.
    n_rasgos = len(cargar_rasgos())
    for (n,) in con.execute("SELECT COUNT(*) FROM rasgos GROUP BY libro_id"):
        assert n == n_rasgos


def test_dominio_publico_y_anios(catalogo):
    vistos = set()
    for o in catalogo["obras"]:
        assert o["muerte_autor"] <= ULTIMO_ANIO_MUERTE_DP, o["autor"]
        assert 1800 <= o["anio"] <= o["muerte_autor"], o["titulo"]  # todas se publicaron en vida del autor
        assert o["anio"] < ANIO_CORTE
        assert o["url_descarga"].startswith(("https://www.gutenberg.org/", "https://gutenberg.pglaf.org/"))
        assert o["fecha_descarga"] and o["sha256_bruto"] and o["licencia"]
        assert o["gutenberg"] not in vistos
        vistos.add(o["gutenberg"])


def test_la_base_guarda_medidas_no_texto(con):
    columnas = {
        tabla: {c[1] for c in con.execute(f"PRAGMA table_info({tabla})")}
        for (tabla,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    }
    assert set(columnas["parrafos"]) == {"id", "libro_id", "palabras", *METRICAS}
    textuales = [(t, c) for t, cs in columnas.items() for c in cs if c in ("texto", "contenido", "parrafo")]
    assert textuales == []
    # Ningún campo de texto es largo: autor, título, ruta, huella y claves de rasgos.
    for t, cs in columnas.items():
        for c in cs:
            largo = con.execute(f"SELECT MAX(LENGTH({c})) FROM {t} WHERE typeof({c}) = 'text'").fetchone()[0]
            assert largo is None or largo <= 200, (t, c)


def test_version_de_las_metricas_es_la_del_programa(catalogo, con):
    assert catalogo["version_metricas"] == VERSION_METRICAS
    assert catalogo["version_medida"] == VERSION_MEDIDA
    assert catalogo["min_palabras_parrafo"] == MIN_PALABRAS_PARRAFO
    versiones = {v for (v,) in con.execute("SELECT DISTINCT version FROM libros_version")}
    assert versiones == {VERSION_MEDIDA}
    assert con.execute(
        "SELECT COUNT(*) FROM libros l LEFT JOIN libros_version v ON v.libro_id = l.id WHERE v.version IS NULL"
    ).fetchone()[0] == 0
    meta = dict(con.execute("SELECT clave, valor FROM meta"))
    assert meta["version_metricas"] == VERSION_METRICAS
    assert meta["min_palabras"] == str(MIN_PALABRAS_PARRAFO)


def test_el_programa_la_abre_sin_avisos(tmp_path):
    copia = tmp_path / "base.sqlite"
    copia.write_bytes(RUTA_BASE.read_bytes())
    base = BaseReferencia(copia)
    try:
        assert base.avisos_apertura == []
        assert not base.hay_pendientes()
        assert base.palabras(("clasicos",)) >= 2_000_000
        assert base.mediana("riqueza_lexica", "clasicos") is not None
    finally:
        base.cerrar()
