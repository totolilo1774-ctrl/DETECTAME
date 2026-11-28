"""Carga de ajustes y claves desde el archivo .env o el entorno."""
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

MODELO_POR_DEFECTO = "claude-opus-5-5"
PALABRAS_BLOQUE_POR_DEFECTO = 3000


class SinClaveAnthropic(Exception):
    """No hay clave de Anthropic: la aplicación no puede arrancar."""


@dataclass(frozen=True)
class Ajustes:
    clave_anthropic: str
    clave_pangram: str | None
    modelo: str
    palabras_bloque: int


def _valor(entorno: Mapping[str, str], nombre: str) -> str | None:
    texto = entorno.get(nombre, "").strip()
    return texto or None


def cargar_ajustes(entorno: Mapping[str, str] | None = None) -> Ajustes:
    if entorno is None:
        load_dotenv(Path.cwd() / ".env")
        entorno = os.environ
    clave_anthropic = _valor(entorno, "ANTHROPIC_API_KEY")
    if clave_anthropic is None:
        raise SinClaveAnthropic(
            "Falta la clave de Anthropic en el archivo .env. Sin ella no puedo explicar nada."
        )
    palabras = _valor(entorno, "DETECTAME_PALABRAS_BLOQUE")
    return Ajustes(
        clave_anthropic=clave_anthropic,
        clave_pangram=_valor(entorno, "PANGRAM_API_KEY"),
        modelo=_valor(entorno, "DETECTAME_MODELO") or MODELO_POR_DEFECTO,
        palabras_bloque=int(palabras) if palabras else PALABRAS_BLOQUE_POR_DEFECTO,
    )
