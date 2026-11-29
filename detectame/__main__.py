"""Punto de entrada de `python -m detectame` y del ejecutable empaquetado (spec §7.9)."""

import json
import logging
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Mapping

from detectame.config import leer_entorno
from detectame.rutas import carpeta_datos

HOST = "127.0.0.1"
PUERTO = 8765
MAX_BYTES_LOG = 1024 * 1024
_OPENER_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _preparar_salidas(entorno: Mapping[str, str] | None = None) -> None:
    """Garantiza stdout/stderr válidos cuando la aplicación corre sin consola (PyInstaller --noconsole)."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        carpeta = carpeta_datos(entorno)
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta_log = carpeta / "detectame.log"
        modo = "w" if ruta_log.exists() and ruta_log.stat().st_size > MAX_BYTES_LOG else "a"
        destino = open(ruta_log, modo, encoding="utf-8", buffering=1)
    except OSError:
        destino = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = destino
    if sys.stderr is None:
        sys.stderr = destino


def _salud_activa(puerto: int, timeout: float = 0.5) -> bool:
    """Devuelve True si ya hay una instancia de Detectame respondiendo en `127.0.0.1:<puerto>`."""
    url = f"http://{HOST}:{puerto}/api/salud"
    try:
        with _OPENER_LOCAL.open(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            datos = json.loads(resp.read().decode("utf-8"))
            return bool(isinstance(datos, dict) and datos.get("ok") is True)
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return False


def _abrir_navegador_cuando_listo(
    url: str,
    puerto: int,
    parada: threading.Event,
    espera_max: float = 15.0,
) -> None:
    limite = time.monotonic() + espera_max
    while not parada.is_set() and time.monotonic() < limite:
        if _salud_activa(puerto, timeout=0.4):
            webbrowser.open(url)
            return
        parada.wait(0.15)


def _arrancar_servidor(puerto: int, entorno: Mapping[str, str] | None, sin_navegador: bool) -> None:
    import uvicorn

    from detectame import web

    app = web.app_desde_entorno(entorno)
    config = uvicorn.Config(app, host=web.HOST, port=puerto, log_config=None)
    servidor = uvicorn.Server(config)
    web.registrar_servidor(servidor)

    parada = threading.Event()
    if not sin_navegador:
        url = f"http://{web.HOST}:{puerto}"
        threading.Thread(
            target=_abrir_navegador_cuando_listo,
            args=(url, puerto, parada),
            daemon=True,
        ).start()

    try:
        servidor.run()
    finally:
        parada.set()
        web.registrar_servidor(None)


def main(entorno: Mapping[str, str] | None = None) -> int:
    _preparar_salidas(entorno)
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    ent = leer_entorno(entorno)
    puerto = int(ent.get("DETECTAME_PUERTO", "").strip() or PUERTO)
    sin_navegador = ent.get("DETECTAME_SIN_NAVEGADOR", "").strip() == "1"
    url = f"http://{HOST}:{puerto}"

    if _salud_activa(puerto):
        if not sin_navegador:
            webbrowser.open(url)
        return 0

    _arrancar_servidor(puerto, entorno, sin_navegador)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
