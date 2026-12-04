"""Importar a la base del usuario los clásicos que trae el programa (base de partida)."""

import sqlite3
from pathlib import Path

import pytest

from detectame.referencia import (
    PREFIJO_BASE_INICIAL,
    VERSION_MEDIDA,
    BaseInicialAntigua,
    BaseReferencia,
    resumen_base_inicial,
)
from tests.conftest import texto_de_prueba

ORIGEN = Path(__file__).resolve().parents[1] / "detectame" / "datos" / "base_inicial" / "base_inicial.sqlite"


def _contar(base: BaseReferencia, tabla: str) -> int:
    return base._con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]


def _origen(con: sqlite3.Connection, tabla: str) -> int:
    return con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]


@pytest.fixture
def origen_ro():
    c = sqlite3.connect(f"file:{ORIGEN.as_posix()}?mode=ro", uri=True)
    yield c
    c.close()


@pytest.fixture
def base(tmp_path):
    b = BaseReferencia(tmp_path / "referencia.sqlite")
    yield b
    b.cerrar()


def test_resumen_de_lo_que_trae_el_programa():
    r = resumen_base_inicial()
    assert r["obras"] == 28
    assert r["palabras"] >= 2_000_000
    assert r["version_al_dia"] is True
    assert r["oferta"] == "Empezar con 28 clásicos de dominio público (2,7 millones de palabras)"


def test_importa_todas_las_tablas_renumerando(base, tmp_path, origen_ro):
    # Un libro del usuario antes: sus ids chocan con los de la base inicial y no deben pisarse.
    libro = tmp_path / "mio.txt"
    libro.write_text(texto_de_prueba(1), encoding="utf-8")
    mio = base.alimentar(libro, "Yo", "Mío", 2020, "propia")
    grupos_mios = _contar(base, "parrafos")
    tablas = ("libros", "parrafos", "parrafos_sin_medir", "rasgos", "parrafos_rasgos", "libros_version")
    antes = {t: _contar(base, t) for t in tablas}

    r = base.importar_base_inicial(ORIGEN)

    assert r.anadidos == 28 and r.ya_estaban == 0
    assert r.palabras == origen_ro.execute("SELECT SUM(palabras) FROM libros").fetchone()[0]
    for tabla in tablas:
        assert _contar(base, tabla) == antes[tabla] + _origen(origen_ro, tabla), tabla
    # El libro del usuario sigue intacto y con sus cifras.
    assert [lb for lb in base.libros() if lb.id == mio.id][0].titulo == "Mío"
    assert base._con.execute("SELECT COUNT(*) FROM parrafos WHERE libro_id = ?", (mio.id,)).fetchone()[0] == grupos_mios
    # Todas las obras importadas llevan su ruta gutenberg:, capa clasicos y la versión actual de las métricas.
    importados = [lb for lb in base.libros() if lb.ruta.startswith(PREFIJO_BASE_INICIAL)]
    assert len(importados) == 28 and {lb.capa for lb in importados} == {"clasicos"}
    assert not base.hay_pendientes()
    versiones = {v for (v,) in base._con.execute("SELECT version FROM libros_version")}
    assert versiones == {VERSION_MEDIDA}
    # Cada grupo de párrafos de cada obra está, con sus mismas cifras.
    for (huella, grupos) in origen_ro.execute(
        "SELECT l.huella, COUNT(p.id) FROM libros l JOIN parrafos p ON p.libro_id = l.id GROUP BY l.id"
    ):
        n = base._con.execute(
            "SELECT COUNT(*) FROM parrafos p JOIN libros l ON l.id = p.libro_id WHERE l.huella = ?", (huella,)
        ).fetchone()[0]
        assert n == grupos
    # parrafos_rasgos apunta a párrafos de su mismo libro (ids bien traducidos).
    mal = base._con.execute(
        "SELECT COUNT(*) FROM parrafos_rasgos r JOIN parrafos p ON p.id = r.parrafo_id WHERE p.libro_id != r.libro_id"
    ).fetchone()[0]
    assert mal == 0
    assert base.palabras(("clasicos",)) >= 2_000_000


def test_es_idempotente(base):
    base.importar_base_inicial(ORIGEN)
    antes = _contar(base, "parrafos")
    r = base.importar_base_inicial(ORIGEN)
    assert r.anadidos == 0 and r.ya_estaban == 28
    assert _contar(base, "parrafos") == antes


def test_salta_las_obras_que_ya_estaban(base, origen_ro):
    # Simula que el usuario ya tenía una de las obras (misma huella).
    autor, titulo, anio, capa, palabras, huella = origen_ro.execute(
        "SELECT autor, titulo, anio, capa, palabras, huella FROM libros ORDER BY id LIMIT 1"
    ).fetchone()
    with base._con:
        base._con.execute(
            "INSERT INTO libros (autor, titulo, anio, capa, ruta, palabras, huella) VALUES (?,?,?,?,?,?,?)",
            (autor, titulo, anio, capa, "C:/mis libros/fortunata.epub", palabras, huella),
        )
    r = base.importar_base_inicial(ORIGEN)
    assert r.anadidos == 27 and r.ya_estaban == 1


def test_quitar_solo_los_de_serie(base, tmp_path):
    libro = tmp_path / "mio.txt"
    libro.write_text(texto_de_prueba(1), encoding="utf-8")
    base.alimentar(libro, "Yo", "Mío", 2020, "propia")
    base.importar_base_inicial(ORIGEN)
    assert base.quitar_base_inicial() == 28
    assert [lb.titulo for lb in base.libros()] == ["Mío"]
    # Sin restos en las tablas de cifras.
    huerfanos = base._con.execute("SELECT COUNT(*) FROM parrafos WHERE libro_id NOT IN (SELECT id FROM libros)").fetchone()[0]
    assert huerfanos == 0
    assert base.quitar_base_inicial() == 0


def test_version_distinta_no_importa_cifras_viejas(base, tmp_path):
    vieja = tmp_path / "vieja.sqlite"
    vieja.write_bytes(ORIGEN.read_bytes())
    with sqlite3.connect(vieja) as c:
        c.execute("UPDATE libros_version SET version = '1/40'")
        c.execute("UPDATE meta SET valor = '1' WHERE clave = 'version_metricas'")
    with pytest.raises(BaseInicialAntigua, match="al actualizar el programa"):
        base.importar_base_inicial(vieja)
    assert base.libros() == []
    assert resumen_base_inicial(vieja)["version_al_dia"] is False


def test_sustituye_los_de_serie_medidos_con_otra_version(base):
    base.importar_base_inicial(ORIGEN)
    with base._con:
        base._con.execute("UPDATE libros_version SET version = '1/40'")
    assert base.hay_pendientes()
    r = base.importar_base_inicial(ORIGEN)
    assert r.anadidos == 28 and r.sustituidos == 28
    assert not base.hay_pendientes()
    assert len(base.libros()) == 28


def test_recalcular_salta_los_de_serie_con_una_explicacion(base, tmp_path):
    base.importar_base_inicial(ORIGEN)
    libro = tmp_path / "mio.txt"
    libro.write_text(texto_de_prueba(1), encoding="utf-8")
    base.alimentar(libro, "Yo", "Mío", 2020, "propia")
    avisos = base.recalcular(todo=True, procesos=1)
    assert len(avisos) == 1
    assert "se recalculan al actualizar el programa" in avisos[0]
    assert "No encuentro" not in avisos[0]
    # Siguen ahí, con sus cifras.
    assert base.palabras(("clasicos",)) >= 2_000_000
