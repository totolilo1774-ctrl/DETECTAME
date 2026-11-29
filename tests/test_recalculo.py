"""«Recalcular» por libro (solo los pendientes) y en varios procesos."""

import pickle
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import detectame.referencia as ref
from detectame.referencia import (
    AVISO_METRICAS_ANTIGUAS, MIN_PALABRAS_PARRAFO, VERSION_MEDIDA, VERSION_METRICAS, BaseReferencia, medir_archivo,
)
from tests.conftest import texto_de_prueba

RAIZ = Path(__file__).resolve().parent.parent


def _libros(carpeta: Path, n: int = 4) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = []
    for i in range(n):
        ruta = carpeta / f"libro{i}.txt"
        extra = " No solo llovía, sino que además hacía frío. Hoy en día todo cambia." if i % 2 else ""
        ruta.write_text(texto_de_prueba(40 + i, parrafos=25 + 5 * i) + extra, encoding="utf-8")
        rutas.append(ruta)
    return rutas


def _base_con_libros(tmp_path: Path, nombre: str, rutas: list[Path]) -> BaseReferencia:
    base = BaseReferencia(tmp_path / nombre / "base.sqlite")
    for i, ruta in enumerate(rutas):
        base.alimentar(ruta, f"Autor{i}", f"Libro {i}", 1990, "moderna" if i % 3 else "clasicos")
    return base


def _volcado(base: BaseReferencia) -> dict[str, list]:
    tablas = {
        "libros": "SELECT * FROM libros ORDER BY id",
        "parrafos": "SELECT * FROM parrafos ORDER BY id",
        "parrafos_sin_medir": "SELECT * FROM parrafos_sin_medir ORDER BY parrafo_id, metrica",
        "rasgos": "SELECT * FROM rasgos ORDER BY libro_id, rasgo_id",
        "parrafos_rasgos": "SELECT * FROM parrafos_rasgos ORDER BY parrafo_id, rasgo_id",
        "libros_version": "SELECT * FROM libros_version ORDER BY libro_id",
    }
    return {t: base._con.execute(q).fetchall() for t, q in tablas.items()}


def _dejar_pendiente(base: BaseReferencia, libro_id: int | None = None) -> None:
    with base._con:
        if libro_id is None:
            base._con.execute("DELETE FROM libros_version")
        else:
            base._con.execute("UPDATE libros_version SET version = 'vieja' WHERE libro_id = ?", (libro_id,))


# --- Versión por libro -----------------------------------------------------------------------

def test_la_version_cambia_con_el_tamano_de_grupo():
    assert VERSION_MEDIDA == f"{VERSION_METRICAS}/{MIN_PALABRAS_PARRAFO}"


def test_alimentar_marca_la_version_y_quitar_la_borra(base, libro_txt):
    lb = base.alimentar(libro_txt, "A", "T", 1990, "moderna")
    assert base._con.execute("SELECT version FROM libros_version WHERE libro_id = ?", (lb.id,)).fetchone() == (VERSION_MEDIDA,)
    assert base.pendientes() == [] and not base.hay_pendientes()
    base.quitar(lb.id)
    assert base._con.execute("SELECT COUNT(*) FROM libros_version").fetchone()[0] == 0


def test_sin_pendientes_recalcular_no_hace_nada(base, libro_txt, monkeypatch):
    base.alimentar(libro_txt, "A", "T", 1990, "moderna")
    llamadas = []
    monkeypatch.setattr(ref, "medir_archivo", lambda ruta: llamadas.append(ruta))
    pasos = []
    assert base.recalcular(lambda *a: pasos.append(a)) == []
    assert llamadas == [] and pasos == []


def test_solo_rehace_los_pendientes(tmp_path):
    base = _base_con_libros(tmp_path, "b", _libros(tmp_path / "libros", 3))
    _dejar_pendiente(base, 2)
    assert [lb.id for lb in base.pendientes()] == [2]
    pasos = []
    assert base.recalcular(lambda *a: pasos.append(a), procesos=1) == []
    assert pasos == [(0, 1, ""), (1, 1, "Libro 1")]
    assert base.pendientes() == []


def test_aviso_si_y_solo_si_hay_pendientes(tmp_path, libro_txt):
    ruta = tmp_path / "b.sqlite"
    b = BaseReferencia(ruta)
    b.alimentar(libro_txt, "A", "T", 1990, "moderna")
    b.cerrar()
    assert BaseReferencia(ruta).avisos_apertura == []
    b = BaseReferencia(ruta)
    _dejar_pendiente(b)
    b.cerrar()
    b = BaseReferencia(ruta)
    assert b.avisos_apertura == [AVISO_METRICAS_ANTIGUAS]
    assert b.recalcular(procesos=1) == []
    assert b.avisos_apertura == []  # también en la conexión que ha recalculado
    b.cerrar()
    assert BaseReferencia(ruta).avisos_apertura == []


def test_libro_que_falla_sigue_pendiente(tmp_path):
    base = _base_con_libros(tmp_path, "b", _libros(tmp_path / "libros", 2))
    _dejar_pendiente(base)
    Path(base.libros()[0].ruta).unlink()
    avisos = base.recalcular(procesos=1)
    assert len(avisos) == 1 and "No encuentro el archivo" in avisos[0]
    assert [lb.id for lb in base.pendientes()] == [1]
    assert AVISO_METRICAS_ANTIGUAS in base.avisos_apertura


def _quitar_tabla_de_versiones(ruta: Path, version_meta: str | None) -> None:
    con = sqlite3.connect(ruta)
    with con:
        con.execute("DROP TABLE libros_version")
        con.execute("DELETE FROM meta WHERE clave = 'version_metricas'")
        if version_meta is not None:
            con.execute("INSERT INTO meta VALUES ('version_metricas', ?)", (version_meta,))
    con.close()


@pytest.mark.parametrize("version_meta, pendientes", [(VERSION_METRICAS, 0), ("1", 2), (None, 2)])
def test_migracion_desde_la_marca_global(tmp_path, version_meta, pendientes):
    base = _base_con_libros(tmp_path, "b", _libros(tmp_path / "libros", 2))
    ruta = base.ruta
    base.cerrar()
    _quitar_tabla_de_versiones(ruta, version_meta)
    b = BaseReferencia(ruta)
    assert len(b.pendientes()) == pendientes
    assert (AVISO_METRICAS_ANTIGUAS in b.avisos_apertura) == bool(pendientes)
    b.cerrar()
    assert len(BaseReferencia(ruta).pendientes()) == pendientes  # la migración se hace una vez


def test_migracion_con_otro_tamano_de_grupo_deja_pendiente(tmp_path):
    base = _base_con_libros(tmp_path, "b", _libros(tmp_path / "libros", 1))
    ruta = base.ruta
    base.cerrar()
    _quitar_tabla_de_versiones(ruta, VERSION_METRICAS)
    con = sqlite3.connect(ruta)
    with con:
        con.execute("UPDATE meta SET valor = '60' WHERE clave = 'min_palabras'")
    con.close()
    assert len(BaseReferencia(ruta).pendientes()) == 1


# --- Varios procesos ---------------------------------------------------------------------------

def test_en_paralelo_queda_igual_que_uno_a_uno(tmp_path):
    rutas = _libros(tmp_path / "libros", 4)
    uno = _base_con_libros(tmp_path, "uno", rutas)
    varios = _base_con_libros(tmp_path, "varios", rutas)
    for b in (uno, varios):  # que el recálculo cambie algo: borrar cifras de un libro
        with b._con:
            b._con.execute("DELETE FROM parrafos_rasgos WHERE libro_id = 2")
    assert _volcado(uno) == _volcado(varios)
    pasos = []
    assert uno.recalcular(todo=True, procesos=1) == []
    assert varios.recalcular(lambda *a: pasos.append(a), todo=True, procesos=3) == []
    assert _volcado(uno) == _volcado(varios)
    assert _volcado(uno)["parrafos_rasgos"]  # no están vacías
    assert pasos == [(0, 4, ""), *((i, 4, f"Libro {i - 1}") for i in range(1, 5))]
    assert uno.filas_entrenamiento() == varios.filas_entrenamiento()


def test_en_paralelo_avisa_igual_de_los_que_fallan(tmp_path):
    rutas = _libros(tmp_path / "libros", 3)
    base = _base_con_libros(tmp_path, "b", rutas)
    roto = tmp_path / "roto.docx"
    roto.write_bytes(b"esto no es un docx")  # no se puede leer: falla en el otro proceso
    with base._con:
        base._con.execute("UPDATE libros SET ruta = ? WHERE id = 2", (str(roto),))
    avisos = base.recalcular(todo=True, procesos=2)
    assert len(avisos) == 1 and avisos[0].startswith('No puedo leer el archivo de "Libro 1"')
    assert [lb.id for lb in base.pendientes()] == []  # el que falla conserva su versión y sus cifras


def test_si_los_procesos_no_arrancan_sigue_uno_a_uno(tmp_path, monkeypatch):
    rutas = _libros(tmp_path / "libros", 3)
    uno = _base_con_libros(tmp_path, "uno", rutas)
    otra = _base_con_libros(tmp_path, "otra", rutas)

    class SinProcesos:
        def __init__(self, *a, **k):
            raise OSError("no se pueden crear procesos")

    monkeypatch.setattr(ref, "ProcessPoolExecutor", SinProcesos)
    pasos = []
    assert otra.recalcular(lambda *a: pasos.append(a), todo=True, procesos=4) == []
    assert uno.recalcular(todo=True, procesos=1) == []
    assert _volcado(uno) == _volcado(otra)
    assert [p[0] for p in pasos] == [0, 1, 2, 3]


def test_si_el_grupo_se_rompe_a_medias_termina_uno_a_uno(tmp_path, monkeypatch):
    from concurrent.futures import Future
    from concurrent.futures.process import BrokenProcessPool

    rutas = _libros(tmp_path / "libros", 3)
    uno = _base_con_libros(tmp_path, "uno", rutas)
    otra = _base_con_libros(tmp_path, "otra", rutas)

    class GrupoQueSeRompe:
        def __init__(self, *a, **k):
            self.n = 0

        def submit(self, funcion, ruta):
            f = Future()
            self.n += 1
            if self.n == 1:
                f.set_result(funcion(ruta))
            else:
                f.set_exception(BrokenProcessPool("se ha caído un proceso"))
            return f

        def shutdown(self, **k):
            pass

    monkeypatch.setattr(ref, "ProcessPoolExecutor", GrupoQueSeRompe)
    assert otra.recalcular(todo=True, procesos=3) == []
    uno.recalcular(todo=True, procesos=1)
    assert _volcado(uno) == _volcado(otra)


def test_la_tarea_de_cada_proceso_devuelve_datos_sencillos(tmp_path, libro_txt):
    tipo, medida = medir_archivo(str(libro_txt))
    assert tipo == "ok" and medida.palabras > 0 and medida.grupos
    assert pickle.loads(pickle.dumps(medida)) == medida
    assert pickle.loads(pickle.dumps(medir_archivo)) is medir_archivo  # se pasa por nombre, sin estado
    assert medir_archivo(str(tmp_path / "no_existe.txt"))[0] == "leer"
    vacio = tmp_path / "vacio.docx"
    vacio.write_bytes(b"esto no es un docx")
    assert medir_archivo(str(vacio))[0] == "leer"


def test_importar_la_tarea_no_arranca_servidor_ni_ventana():
    """Lo que importa cada proceso de «Recalcular» al arrancar (spawn) no trae la web ni la ventana."""
    codigo = (
        "import sys; import detectame.referencia as r; "
        "assert callable(r.medir_archivo); "
        "malos = [m for m in ('detectame.web', 'detectame.__main__', 'uvicorn', 'fastapi', 'webview') if m in sys.modules]; "
        "print(malos)"
    )
    salida = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, capture_output=True, text=True, timeout=60)
    assert salida.returncode == 0, salida.stderr
    assert salida.stdout.strip() == "[]"


def test_el_lanzador_llama_a_freeze_support_antes_de_nada():
    lineas = [
        ln.strip() for ln in (RAIZ / "empaquetado" / "lanzador.py").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    codigo = [ln for ln in lineas if not ln.startswith('"""')]
    assert codigo[0] == "import multiprocessing"
    assert codigo[1] == "multiprocessing.freeze_support()"
    assert codigo.index("multiprocessing.freeze_support()") < next(i for i, ln in enumerate(codigo) if "detectame" in ln)
    principal = (RAIZ / "detectame" / "__main__.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[-1]
    assert "freeze_support()" in principal.split("main()")[0]


def test_procesos_por_defecto_deja_un_nucleo_libre(monkeypatch):
    monkeypatch.setattr(ref.os, "cpu_count", lambda: 8)
    assert ref.procesos_recalculo() == 4  # tope de cuatro procesos
    monkeypatch.setattr(ref.os, "cpu_count", lambda: 1)
    assert ref.procesos_recalculo() == 1
    monkeypatch.setattr(ref.os, "cpu_count", lambda: None)
    assert ref.procesos_recalculo() == 1
