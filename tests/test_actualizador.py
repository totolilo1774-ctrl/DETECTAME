"""Pruebas del comprobador y descargador de actualizaciones (detectame/actualizador.py)."""

from __future__ import annotations

import io
import json

import pytest

from detectame import actualizador
from detectame.actualizador import (
    ErrorActualizacion,
    InfoActualizacion,
    comprobar_actualizacion,
    descargar_instalador,
    es_version_superior,
)
from tests.test_web import TestClient, app_prueba, deps, rutas  # noqa: F401


class _RespuestaFalsa:
    def __init__(self, datos: bytes):
        self._buf = io.BytesIO(datos)

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_comparar_versiones():
    assert es_version_superior("3.2.0", "3.1.0")
    assert es_version_superior("v3.10.0", "3.2.0")
    assert not es_version_superior("3.2.0", "3.2.0")
    assert not es_version_superior("3.1.9", "3.2.0")


def test_comprobar_actualizacion_encuentra_version_nueva():
    carga = json.dumps({
        "tag_name": "v4.0.0",
        "body": "Rediseño completo.",
        "assets": [{
            "name": "Detectame-Instalador-4.0.0.exe",
            "browser_download_url": "https://github.com/totolilo1774-ctrl/DETECTAME/releases/download/v4.0.0/Detectame-Instalador-4.0.0.exe",
            "size": 1024,
        }],
    }).encode("utf-8")

    info = comprobar_actualizacion("3.2.0", abrir_url=lambda req, timeout=15: _RespuestaFalsa(carga))
    assert info.hay_actualizacion is True
    assert info.version_nueva == "4.0.0"
    assert info.nombre_archivo == "Detectame-Instalador-4.0.0.exe"


def test_descargar_instalador_rechaza_url_o_cabecera_invalida(tmp_path):
    with pytest.raises(ErrorActualizacion):
        descargar_instalador("https://ejemplo.com/Detectame-Instalador-4.0.0.exe", "Detectame-Instalador-4.0.0.exe", carpeta=tmp_path)
    with pytest.raises(ErrorActualizacion):
        descargar_instalador(
            "https://github.com/totolilo1774-ctrl/DETECTAME/releases/download/v4.0.0/Detectame-Instalador-4.0.0.exe",
            "Detectame-Instalador-4.0.0.exe",
            carpeta=tmp_path,
            abrir_url=lambda req, timeout=60: _RespuestaFalsa(b"no es un exe"),
        )
    ruta = descargar_instalador(
        "https://github.com/totolilo1774-ctrl/DETECTAME/releases/download/v4.0.0/Detectame-Instalador-4.0.0.exe",
        "Detectame-Instalador-4.0.0.exe",
        carpeta=tmp_path,
        abrir_url=lambda req, timeout=60: _RespuestaFalsa(b"MZ" + b"\x00" * 100),
    )
    assert ruta.exists() and ruta.name == "Detectame-Instalador-4.0.0.exe"


def test_api_actualizacion_respeta_sin_conexion_y_permite_instalar(rutas, monkeypatch, tmp_path):
    cliente = TestClient(app_prueba(deps(), rutas))
    cliente.post("/api/preferencias", json={"sin_conexion": True})
    assert cliente.get("/api/actualizacion").status_code == 409
    assert cliente.post("/api/actualizacion/instalar").status_code == 409

    cliente.post("/api/preferencias", json={"sin_conexion": False})
    falsa = InfoActualizacion(
        hay_actualizacion=True,
        version_actual="3.2.0",
        version_nueva="4.0.0",
        url_descarga="https://github.com/totolilo1774-ctrl/DETECTAME/releases/download/v4.0.0/Detectame-Instalador-4.0.0.exe",
        nombre_archivo="Detectame-Instalador-4.0.0.exe",
        mensaje="Hay una versión nueva disponible: Detectame 4.0.0.",
    )
    lanzados = []
    monkeypatch.setattr("detectame.web.comprobar_actualizacion", lambda: falsa)
    monkeypatch.setattr("detectame.web.descargar_instalador", lambda u, n, **_kw: tmp_path / n)
    monkeypatch.setattr("detectame.web.lanzar_instalador_actualizacion", lambda r, e=None: lanzados.append(r))
    monkeypatch.setattr("detectame.web._apagar", lambda: None)

    r = cliente.get("/api/actualizacion")
    assert r.status_code == 200 and r.json()["version_nueva"] == "4.0.0"

    r2 = cliente.post("/api/actualizacion/instalar")
    assert r2.status_code == 202 and r2.json()["iniciada"] is True
    assert len(lanzados) == 1
