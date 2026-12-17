"""Rutas de datos del usuario y de recursos empaquetados (spec §7.9)."""

import os
import sys
from collections.abc import Mapping
from pathlib import Path


def _entorno(entorno: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if entorno is None else entorno


def carpeta_datos(entorno: Mapping[str, str] | None = None) -> Path:
    """Carpeta donde viven la base, la biblioteca, el modelo y config.env.

    Si `DETECTAME_DATOS` tiene valor, se usa tal cual. En Windows se usa
    `%APPDATA%\\Detectame` y en otros sistemas `~/.local/share/detectame`.
    """
    ent = _entorno(entorno)
    forzada = ent.get("DETECTAME_DATOS", "").strip()
    if forzada:
        return Path(forzada)
    if os.name == "nt":
        appdata = ent.get("APPDATA", "").strip()
        if appdata:
            return Path(appdata) / "Detectame"
        return Path.home() / "AppData" / "Roaming" / "Detectame"
    return Path.home() / ".local" / "share" / "detectame"


def ruta_base(entorno: Mapping[str, str] | None = None) -> Path:
    return carpeta_datos(entorno) / "referencia.sqlite"


def ruta_biblioteca(entorno: Mapping[str, str] | None = None) -> Path:
    ent = _entorno(entorno)
    forzada = ent.get("DETECTAME_BIBLIOTECA", "").strip()
    if forzada:
        return Path(forzada)
    return carpeta_datos(entorno) / "biblioteca"


def ruta_modelo(entorno: Mapping[str, str] | None = None) -> Path:
    return carpeta_datos(entorno) / "modelo.joblib"


def ruta_config(entorno: Mapping[str, str] | None = None) -> Path:
    return carpeta_datos(entorno) / "config.env"


def ruta_paquete(*partes: str) -> Path:
    """Ruta a un recurso incluido dentro del paquete `detectame/`.

    Funciona tanto en desarrollo como empaquetado con PyInstaller (`sys._MEIPASS`).
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS) / "detectame"
    else:
        base = Path(__file__).parent
    return base.joinpath(*partes)
