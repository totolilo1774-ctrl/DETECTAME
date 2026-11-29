import sys
from pathlib import Path

from detectame.rutas import (
    carpeta_datos,
    ruta_base,
    ruta_biblioteca,
    ruta_config,
    ruta_modelo,
    ruta_paquete,
)


def test_carpeta_datos_forzada(monkeypatch, tmp_path):
    monkeypatch.setenv("DETECTAME_DATOS", str(tmp_path))
    assert carpeta_datos() == tmp_path
    assert ruta_base() == tmp_path / "referencia.sqlite"
    assert ruta_biblioteca() == tmp_path / "biblioteca"
    assert ruta_modelo() == tmp_path / "modelo.joblib"
    assert ruta_config() == tmp_path / "config.env"


def test_ruta_biblioteca_forzada(tmp_path):
    entorno = {
        "DETECTAME_DATOS": str(tmp_path / "datos"),
        "DETECTAME_BIBLIOTECA": str(tmp_path / "libros"),
    }
    assert carpeta_datos(entorno) == tmp_path / "datos"
    assert ruta_biblioteca(entorno) == tmp_path / "libros"


def test_carpeta_datos_windows_usa_appdata(monkeypatch, tmp_path):
    monkeypatch.setattr("detectame.rutas.os.name", "nt")
    assert carpeta_datos({"APPDATA": str(tmp_path)}) == tmp_path / "Detectame"


def test_carpeta_datos_windows_fallback_sin_appdata(monkeypatch, tmp_path):
    monkeypatch.setattr("detectame.rutas.os.name", "nt")
    monkeypatch.setattr("detectame.rutas.Path.home", classmethod(lambda cls: tmp_path))
    assert carpeta_datos({}) == tmp_path / "AppData" / "Roaming" / "Detectame"


def test_carpeta_datos_posix(monkeypatch, tmp_path):
    monkeypatch.setattr("detectame.rutas.os.name", "posix")
    monkeypatch.setattr("detectame.rutas.Path.home", classmethod(lambda cls: tmp_path))
    assert carpeta_datos({}) == tmp_path / ".local" / "share" / "detectame"


def test_ruta_paquete_en_desarrollo():
    assert ruta_paquete("rasgos.yaml").is_file()
    assert ruta_paquete("static", "index.html").is_file()
    assert ruta_paquete("datos", "es_ES.dic.txt").is_file()
    assert ruta_paquete("fuentes", "DejaVuSans.ttf").is_file()


def test_ruta_paquete_empaquetado_pyinstaller(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert ruta_paquete("static", "index.html") == Path(tmp_path) / "detectame" / "static" / "index.html"
    assert ruta_paquete("rasgos.yaml") == Path(tmp_path) / "detectame" / "rasgos.yaml"
