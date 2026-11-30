"""Carga y guardado de ajustes y claves desde el entorno, .env y config.env."""

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from detectame.rutas import ruta_config

MODELO_POR_DEFECTO = "claude-opus-5-5"
PALABRAS_BLOQUE_POR_DEFECTO = 3000


class SinClaveAnthropic(Exception):
    """No hay clave de Anthropic disponible."""


@dataclass(frozen=True)
class Ajustes:
    clave_anthropic: str
    clave_pangram: str | None
    modelo: str
    palabras_bloque: int


def _valor(entorno: Mapping[str, str], nombre: str) -> str | None:
    texto = entorno.get(nombre, "").strip()
    return texto or None


def _limpiar_linea(valor: str) -> str:
    return valor.replace("\r", "").replace("\n", "").strip()


def _escapar_env(valor: str) -> str:
    return _limpiar_linea(valor).replace("\\", "\\\\").replace('"', '\\"')


def leer_env(ruta: Path) -> dict[str, str]:
    """Lee un archivo tipo .env en UTF-8 sin modificar `os.environ`."""
    if not ruta.is_file():
        return {}
    return {
        k: v
        for k, v in dotenv_values(ruta, encoding="utf-8", interpolate=False).items()
        if v is not None
    }


def env_de_desarrollo() -> dict[str, str]:
    """El `.env` de la carpeta actual, solo al trabajar con el código. El programa instalado no lo lee:
    un `.env` en la carpeta desde la que se lanza podría cambiar la carpeta de datos o las claves."""
    if getattr(sys, "frozen", False):
        return {}
    return leer_env(Path.cwd() / ".env")


def leer_entorno(entorno: Mapping[str, str] | None = None) -> dict[str, str]:
    """Combina las fuentes de configuración con prioridad: entorno > ./.env (solo en desarrollo) > config.env."""
    if entorno is not None:
        return dict(entorno)
    combinado: dict[str, str] = {}
    for fuente in (leer_env(ruta_config()), env_de_desarrollo(), os.environ):
        for clave, valor in fuente.items():
            if valor is not None and str(valor).strip():
                combinado[clave] = str(valor)
    return combinado


def cargar_ajustes(entorno: Mapping[str, str] | None = None) -> Ajustes:
    ent = leer_entorno(entorno)
    clave_anthropic = _valor(ent, "ANTHROPIC_API_KEY")
    if clave_anthropic is None:
        raise SinClaveAnthropic(
            "Falta la clave de Anthropic en el archivo .env. Sin ella no puedo explicar nada."
        )
    palabras = _valor(ent, "DETECTAME_PALABRAS_BLOQUE")
    return Ajustes(
        clave_anthropic=clave_anthropic,
        clave_pangram=_valor(ent, "PANGRAM_API_KEY"),
        modelo=_valor(ent, "DETECTAME_MODELO") or MODELO_POR_DEFECTO,
        palabras_bloque=int(palabras) if palabras else PALABRAS_BLOQUE_POR_DEFECTO,
    )


def guardar_claves(
    anthropic: str | None = None,
    pangram: str | None = None,
    ruta: Path | None = None,
) -> Path:
    """Actualiza las claves guardadas en `config.env` sin tocar las omitidas (`None`).

    Un texto vacío o solo con espacios borra esa clave.
    """
    destino = ruta if ruta is not None else ruta_config()
    actuales = leer_env(destino)
    for clave, valor in (("ANTHROPIC_API_KEY", anthropic), ("PANGRAM_API_KEY", pangram)):
        if valor is None:
            continue
        limpio = _limpiar_linea(valor)
        if limpio:
            actuales[clave] = limpio
        else:
            actuales.pop(clave, None)
    destino.parent.mkdir(parents=True, exist_ok=True)
    lineas = [
        f'{k}="{_escapar_env(v)}"'
        for k, v in actuales.items()
        if _limpiar_linea(v)
    ]
    destino.write_text(("\n".join(lineas) + "\n") if lineas else "", encoding="utf-8")
    if os.name != "nt":
        os.chmod(destino, 0o600)
    return destino
