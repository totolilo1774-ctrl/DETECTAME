"""Carga y guardado de ajustes y claves desde el entorno, .env, el Administrador de credenciales y config.env.

Las claves de Anthropic y de Pangram viven en el Administrador de credenciales de Windows (`keyring`),
no en texto plano. `config.env` solo las conserva si el sistema no ofrece almacén seguro (con un aviso en el
registro) o si la carpeta de datos se ha cambiado a mano con `DETECTAME_DATOS` (uso portátil o de pruebas);
`DETECTAME_CLAVES_EN_ARCHIVO=1` fuerza ese modo. Las claves que aún estén en `config.env` se pasan al
almacén la primera vez que se leen y se borran del archivo.
"""

import logging
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from detectame.rutas import ruta_config

_registro = logging.getLogger(__name__)

SERVICIO_CLAVES = "Detectame"
NOMBRES_CLAVES = ("ANTHROPIC_API_KEY", "PANGRAM_API_KEY")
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
    variedad: str = "es"  # variedad del español del autor (preferencias.VARIEDADES); la fija web.py


def _valor(entorno: Mapping[str, str], nombre: str) -> str | None:
    texto = entorno.get(nombre, "").strip()
    return texto or None


def _limpiar_linea(valor: str) -> str:
    return valor.replace("\r", "").replace("\n", "").strip()


def _escapar_env(valor: str) -> str:
    return _limpiar_linea(valor).replace("\\", "\\\\").replace('"', '\\"')


def _leer_archivo(ruta: Path) -> dict[str, str]:
    if not ruta.is_file():
        return {}
    return {
        k: v
        for k, v in dotenv_values(ruta, encoding="utf-8", interpolate=False).items()
        if v is not None
    }


_avisado_sin_almacen = False


def _usa_almacen(ruta: Path) -> bool:
    """El almacén del sistema solo se usa con el `config.env` real del usuario (no con rutas ni carpetas de datos ajenas)."""
    if os.environ.get("DETECTAME_CLAVES_EN_ARCHIVO", "").strip() == "1":
        return False
    if os.environ.get("DETECTAME_DATOS", "").strip():
        return False
    return ruta == ruta_config()


def _almacen():
    """El backend de `keyring`, o `None` si el sistema no tiene ninguno utilizable (se avisa una vez en el registro)."""
    global _avisado_sin_almacen
    try:
        import keyring
        from keyring.backends import fail

        kr = keyring.get_keyring()
        if not isinstance(kr, fail.Keyring):
            return kr
    except Exception:  # noqa: BLE001 - cualquier fallo del almacén equivale a «no hay almacén»
        pass
    if not _avisado_sin_almacen:
        _avisado_sin_almacen = True
        _registro.warning(
            "No hay almacén seguro de credenciales: las claves se guardan en texto plano en config.env."
        )
    return None


def _escribir_env(destino: Path, valores: Mapping[str, str]) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    lineas = [f'{k}="{_escapar_env(v)}"' for k, v in valores.items() if _limpiar_linea(v)]
    destino.write_text(("\n".join(lineas) + "\n") if lineas else "", encoding="utf-8")
    if os.name != "nt":
        os.chmod(destino, 0o600)


def _claves_del_almacen(kr, destino: Path) -> dict[str, str]:
    """Claves del almacén; las que sigan en `config.env` se pasan al almacén y se borran del archivo."""
    en_archivo = _leer_archivo(destino)
    resultado: dict[str, str] = {}
    migradas: list[str] = []
    for nombre in NOMBRES_CLAVES:
        try:
            guardada = (kr.get_password(SERVICIO_CLAVES, nombre) or "").strip()
            antigua = _limpiar_linea(en_archivo.get(nombre, ""))
            if antigua:
                # Una clave en config.env solo está ahí porque el almacén falló al guardarla: es la más
                # reciente y gana a la del almacén (que puede ser la antigua).
                kr.set_password(SERVICIO_CLAVES, nombre, antigua)
                guardada = antigua
                migradas.append(nombre)
        except Exception as error:  # noqa: BLE001
            _registro.warning("No pude usar el almacén de credenciales para %s: %s", nombre, error)
            guardada = ""
            if nombre in migradas:
                migradas.remove(nombre)
        if guardada:
            resultado[nombre] = guardada
    if migradas:
        try:
            _escribir_env(destino, {k: v for k, v in en_archivo.items() if k not in migradas})
        except OSError as error:
            _registro.warning("No pude quitar las claves migradas de config.env: %s", error)
    return resultado


def leer_env(ruta: Path) -> dict[str, str]:
    """Lee un archivo tipo .env en UTF-8 sin modificar `os.environ`.

    Con el `config.env` real del usuario añade las claves guardadas en el Administrador de credenciales
    (y migra a él las que aún estuvieran en el archivo).
    """
    valores = _leer_archivo(ruta)
    if _usa_almacen(ruta):
        kr = _almacen()
        if kr is not None:
            valores.update(_claves_del_almacen(kr, ruta))
    return valores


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
    """Actualiza las claves guardadas sin tocar las omitidas (`None`).

    Un texto vacío o solo con espacios borra esa clave. Van al Administrador de credenciales cuando se
    puede (ver la cabecera del módulo) y, si no, a `config.env`. Devuelve la ruta de `config.env`.
    """
    destino = ruta if ruta is not None else ruta_config()
    actuales = _leer_archivo(destino)
    kr = _almacen() if _usa_almacen(destino) else None
    for nombre, valor in zip(NOMBRES_CLAVES, (anthropic, pangram)):
        if valor is None:
            continue
        limpio = _limpiar_linea(valor)
        if kr is not None:
            try:
                if limpio:
                    kr.set_password(SERVICIO_CLAVES, nombre, limpio)
                else:
                    _borrar_del_almacen(kr, nombre)
                actuales.pop(nombre, None)
                continue
            except Exception as error:  # noqa: BLE001
                _registro.warning("No pude guardar %s en el almacén de credenciales: %s", nombre, error)
                try:  # que la copia vieja del almacén no tape a la nueva
                    _borrar_del_almacen(kr, nombre)
                except Exception:  # noqa: BLE001
                    pass
        if limpio:
            actuales[nombre] = limpio
        else:
            actuales.pop(nombre, None)
    _escribir_env(destino, actuales)
    return destino


def _borrar_del_almacen(kr, nombre: str) -> None:
    from keyring.errors import PasswordDeleteError

    try:
        kr.delete_password(SERVICIO_CLAVES, nombre)
    except PasswordDeleteError:
        pass  # ya no estaba


def borrar_claves(ruta: Path | None = None) -> None:
    """Borra las dos claves del Administrador de credenciales y de `config.env` (lo usa el desinstalador)."""
    destino = ruta if ruta is not None else ruta_config()
    kr = _almacen() if _usa_almacen(destino) else None
    if kr is not None:
        for nombre in NOMBRES_CLAVES:
            try:
                _borrar_del_almacen(kr, nombre)
            except Exception as error:  # noqa: BLE001
                _registro.warning("No pude borrar %s del almacén de credenciales: %s", nombre, error)
    if destino.is_file():
        _escribir_env(destino, {k: v for k, v in _leer_archivo(destino).items() if k not in NOMBRES_CLAVES})


def borrar_claves_cli() -> int:
    """`Detectame.exe --borrar-claves`: lo llama el desinstalador. 0 si todo fue bien."""
    try:
        if _usa_almacen(ruta_config()) and _almacen() is None:
            borrar_claves()
            return 2  # sin backend de credenciales (en el .exe: falta incluirlo en el empaquetado)
        borrar_claves()
    except Exception as error:  # noqa: BLE001
        _registro.error("No pude borrar las claves: %s", error)
        return 1
    return 0
