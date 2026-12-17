"""Registro de errores en `detectame.log` (carpeta de datos), con rotación y sin claves ni texto del libro."""

import logging

import pytest

import detectame
from detectame import __main__ as lanzador
from detectame import web
from tests.test_web import TestClient, app_prueba, deps


@pytest.fixture(autouse=True)
def _restaurar_ganchos(monkeypatch):
    """configurar_registro cambia los ganchos globales de excepciones y avisos: se dejan como estaban."""
    import sys
    import threading

    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    yield
    logging.captureWarnings(False)


@pytest.fixture
def registro(tmp_path):
    """Configura el registro en una carpeta temporal y lo deja como estaba al terminar."""
    raiz = logging.getLogger()
    antes = list(raiz.handlers), raiz.level
    ruta = lanzador.configurar_registro({"DETECTAME_DATOS": str(tmp_path)})
    yield ruta
    for h in list(raiz.handlers):
        if h not in antes[0]:
            raiz.removeHandler(h)
            h.close()
    raiz.setLevel(antes[1])


def _vaciar():
    for h in logging.getLogger().handlers:
        h.flush()


def test_configurar_registro_escribe_en_la_carpeta_de_datos_con_la_version(registro, tmp_path):
    assert registro == tmp_path / "detectame.log"
    _vaciar()
    contenido = registro.read_text(encoding="utf-8")
    assert f"Detectame {detectame.__version__}" in contenido


def test_configurar_registro_dos_veces_no_duplica(registro, tmp_path):
    lanzador.configurar_registro({"DETECTAME_DATOS": str(tmp_path)})
    archivos = [h for h in logging.getLogger().handlers
                if getattr(h, "_detectame", False) and isinstance(h, logging.FileHandler)]
    assert len(archivos) == 1


def test_el_registro_rota(tmp_path):
    ruta = tmp_path / "detectame.log"
    ruta.write_text("x" * (lanzador.MAX_BYTES_LOG + 100), encoding="utf-8")
    raiz = logging.getLogger()
    antes = list(raiz.handlers)
    try:
        lanzador.configurar_registro({"DETECTAME_DATOS": str(tmp_path)})
        logging.getLogger("detectame").warning("una línea")
        _vaciar()
        assert (tmp_path / "detectame.log.1").exists()
        assert ruta.stat().st_size < lanzador.MAX_BYTES_LOG
    finally:
        for h in list(raiz.handlers):
            if h not in antes:
                raiz.removeHandler(h)
                h.close()


def test_el_registro_no_guarda_claves(registro):
    logging.getLogger("detectame.prueba").error("fallo con sk-ant-api03-ABCdef_123-xyz y api_key=pg-secreta")
    _vaciar()
    contenido = registro.read_text(encoding="utf-8")
    assert "ABCdef_123" not in contenido and "pg-secreta" not in contenido
    assert "sk-ant-***" in contenido


def test_fallo_inesperado_al_leer_queda_en_el_registro_sin_el_texto(registro, tmp_path, monkeypatch):
    from detectame.web import Rutas

    def rompe(nombre, datos):
        raise RuntimeError("fallo interno de prueba")

    monkeypatch.setattr(web, "leer_archivo", rompe)
    cliente = TestClient(app_prueba(deps(), Rutas(datos=tmp_path / "d", biblioteca=tmp_path / "b")))
    r = cliente.post("/api/leer", files={"archivo": ("a.txt", "TEXTO SECRETO DEL LIBRO".encode())})
    assert r.status_code == 422
    _vaciar()
    contenido = registro.read_text(encoding="utf-8")
    assert "Traceback" in contenido and "fallo interno de prueba" in contenido
    assert "TEXTO SECRETO DEL LIBRO" not in contenido


def test_error_no_previsto_da_500_en_espanol_y_se_registra(registro, tmp_path, monkeypatch):
    from detectame.web import Rutas

    monkeypatch.setattr(web, "_linea_ia", lambda *a: (_ for _ in ()).throw(KeyError("roto")))
    app = app_prueba(deps(), Rutas(datos=tmp_path / "d", biblioteca=tmp_path / "b"))
    cliente = TestClient(app, raise_server_exceptions=False)
    r = cliente.get("/api/libros")
    assert r.status_code == 500 and "detectame.log" in r.json()["error"]
    assert r.headers["X-Frame-Options"] == "DENY"
    _vaciar()
    assert "KeyError" in registro.read_text(encoding="utf-8")


def test_analisis_que_falla_en_segundo_plano_queda_registrado(registro, tmp_path, monkeypatch):
    import time

    from detectame.web import Rutas
    from tests.test_analisis import parrafos

    def rompe(*a, **kw):
        raise ZeroDivisionError("división de prueba")

    monkeypatch.setattr(web, "analizar", rompe)
    cliente = TestClient(app_prueba(deps(), Rutas(datos=tmp_path / "d", biblioteca=tmp_path / "b")))
    tarea = cliente.post("/api/analizar", json={"texto": parrafos(3, 60), "modo": "juez"}).json()["tarea"]
    for _ in range(100):
        estado = cliente.get(f"/api/tareas/{tarea}").json()
        if estado["estado"] != "en_curso":
            break
        time.sleep(0.05)
    assert estado["estado"] == "error"
    _vaciar()
    contenido = registro.read_text(encoding="utf-8")
    assert "ZeroDivisionError" in contenido and "Traceback" in contenido
