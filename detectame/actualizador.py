"""Comprobación y descarga segura de actualizaciones de Detectame desde GitHub Releases.

Nunca se ejecuta en modo «Trabajar sin conexión». Solo acepta instaladores oficiales de Windows
(`Detectame-Instalador-X.Y.Z.exe`) servidos por HTTPS desde GitHub, verifica la cabecera del ejecutable
y actualiza encima de la instalación actual sin borrar datos ni claves.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from detectame import __version__

REPO_POR_DEFECTO = "totolilo1774-ctrl/DETECTAME"
HOSTS_PERMITIDOS = (
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)
_NOMBRE_INSTALADOR = re.compile(r"^Detectame-Instalador-(\d+\.\d+\.\d+)\.exe$")
_VERSION_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
MAX_BYTES_INSTALADOR = 250 * 1024 * 1024  # 250 MB de tope de seguridad
TIMEOUT_RED = 15


class ErrorActualizacion(RuntimeError):
    pass


@dataclass(frozen=True)
class InfoActualizacion:
    hay_actualizacion: bool
    version_actual: str
    version_nueva: str
    notas: str = ""
    url_descarga: str | None = None
    nombre_archivo: str | None = None
    tamano_bytes: int = 0
    sha256: str | None = None
    mensaje: str = ""


class _RedirectSeguro(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _url_permitida(newurl):
            raise ErrorActualizacion("La redirección de descarga apunta a un dominio no oficial.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER_SEGURO = urllib.request.build_opener(_RedirectSeguro())


def _abrir_url_segura(req, timeout=TIMEOUT_RED):
    return _OPENER_SEGURO.open(req, timeout=timeout)


def parsear_version(texto: str) -> tuple[int, int, int] | None:
    m = _VERSION_RE.search(texto or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def es_version_superior(candidata: str, actual: str) -> bool:
    c = parsear_version(candidata)
    a = parsear_version(actual)
    return bool(c and a and c > a)


def _url_permitida(url: str) -> bool:
    partes = urllib.parse.urlsplit(url or "")
    host = (partes.hostname or "").lower()
    return partes.scheme == "https" and host in HOSTS_PERMITIDOS


def _repo_actual() -> str:
    if getattr(sys, "frozen", False):
        return REPO_POR_DEFECTO
    repo = os.environ.get("DETECTAME_REPO_ACTUALIZACION", "").strip()
    if repo and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        return repo
    return REPO_POR_DEFECTO


def comprobar_actualizacion(
    version_actual: str = __version__,
    *,
    abrir_url=_abrir_url_segura,
) -> InfoActualizacion:
    """Consulta la última versión publicada en GitHub Releases."""
    url = f"https://api.github.com/repos/{_repo_actual()}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Detectame/{version_actual}",
        },
    )
    try:
        with abrir_url(req, timeout=TIMEOUT_RED) as resp:
            datos = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return InfoActualizacion(
                hay_actualizacion=False,
                version_actual=version_actual,
                version_nueva=version_actual,
                mensaje=f"Tienes la última versión disponible ({version_actual}).",
            )
        raise ErrorActualizacion(f"No se ha podido consultar si hay actualizaciones (error {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ErrorActualizacion("No se ha podido comprobar si hay actualizaciones: revisa tu conexión.") from exc

    tag = str(datos.get("tag_name") or "").strip()
    v_nueva = parsear_version(tag)
    if not v_nueva:
        return InfoActualizacion(
            hay_actualizacion=False,
            version_actual=version_actual,
            version_nueva=version_actual,
            mensaje=f"Tienes la versión {version_actual}.",
        )
    version_str = f"{v_nueva[0]}.{v_nueva[1]}.{v_nueva[2]}"
    if not es_version_superior(version_str, version_actual):
        return InfoActualizacion(
            hay_actualizacion=False,
            version_actual=version_actual,
            version_nueva=version_str,
            mensaje=f"Detectame está al día (versión {version_actual}).",
        )

    url_exe = None
    nombre_exe = None
    tamano = 0
    sha256 = None
    for asset in datos.get("assets") or []:
        nombre = str(asset.get("name") or "")
        enlace = str(asset.get("browser_download_url") or "")
        if _NOMBRE_INSTALADOR.match(nombre) and _url_permitida(enlace):
            url_exe = enlace
            nombre_exe = nombre
            tamano = int(asset.get("size") or 0)
            digest = str(asset.get("digest") or "").strip().lower()
            if digest.startswith("sha256:") and re.fullmatch(r"[0-9a-f]{64}", digest[7:]):
                sha256 = digest[7:]
            break

    notas = str(datos.get("body") or "").strip()[:1200]
    if not url_exe:
        return InfoActualizacion(
            hay_actualizacion=False,
            version_actual=version_actual,
            version_nueva=version_str,
            notas=notas,
            mensaje=f"Hay una versión nueva ({version_str}), pero su instalador para Windows todavía se está preparando.",
        )
    return InfoActualizacion(
        hay_actualizacion=True,
        version_actual=version_actual,
        version_nueva=version_str,
        notas=notas,
        url_descarga=url_exe,
        nombre_archivo=nombre_exe,
        tamano_bytes=tamano,
        sha256=sha256,
        mensaje=f"Hay una versión nueva disponible: Detectame {version_str}.",
    )


def descargar_instalador(
    url: str,
    nombre_archivo: str,
    *,
    carpeta: Path | None = None,
    sha256_esperado: str | None = None,
    abrir_url=_abrir_url_segura,
) -> Path:
    """Descarga y valida el instalador oficial en una carpeta temporal."""
    if not _NOMBRE_INSTALADOR.match(nombre_archivo or ""):
        raise ErrorActualizacion("El nombre del instalador no es válido.")
    if not _url_permitida(url):
        raise ErrorActualizacion("La dirección de descarga no es oficial.")

    destino_dir = Path(carpeta) if carpeta else Path(tempfile.gettempdir()) / "Detectame-Actualizacion"
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / nombre_archivo
    temporal = destino.with_suffix(".exe.part")

    req = urllib.request.Request(url, headers={"User-Agent": f"Detectame/{__version__}"})
    total = 0
    cabecera = b""
    hasher = hashlib.sha256()
    try:
        with abrir_url(req, timeout=60) as resp, temporal.open("wb") as salida:
            while trozo := resp.read(65536):
                if not cabecera:
                    cabecera = trozo[:2]
                    if cabecera != b"MZ":
                        raise ErrorActualizacion("El archivo descargado no es un instalador válido de Windows.")
                total += len(trozo)
                if total > MAX_BYTES_INSTALADOR:
                    raise ErrorActualizacion("El instalador supera el tamaño máximo permitido.")
                hasher.update(trozo)
                salida.write(trozo)
    except ErrorActualizacion:
        temporal.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        temporal.unlink(missing_ok=True)
        raise ErrorActualizacion("No se ha podido descargar la actualización: revisa tu conexión.") from exc

    if total < 2 or cabecera != b"MZ":
        temporal.unlink(missing_ok=True)
        raise ErrorActualizacion("El archivo descargado está incompleto o dañado.")
    if sha256_esperado and hasher.hexdigest().lower() != sha256_esperado.strip().lower():
        temporal.unlink(missing_ok=True)
        raise ErrorActualizacion("La verificación de integridad SHA-256 del instalador ha fallado.")

    temporal.replace(destino)
    return destino


def lanzar_instalador_actualizacion(ruta_instalador: Path, ejecutable_app: Path | None = None) -> None:
    """Lanza el instalador silencioso de Inno Setup y, al terminar, vuelve a abrir Detectame."""
    ruta_exe = str(Path(ruta_instalador))
    if ejecutable_app and Path(ejecutable_app).exists():
        # Pequeña espera para que este servidor se cierre, instala encima sin borrar datos y reabre.
        cmd = (
            f'ping 127.0.0.1 -n 3 >nul & "{ruta_exe}" /SILENT /SUPPRESSMSGBOXES /NORESTART '
            f'/CLOSEAPPLICATIONS & start "" "{ejecutable_app}"'
        )
        subprocess.Popen(
            ["cmd.exe", "/c", cmd],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0),
            close_fds=True,
        )
    else:
        subprocess.Popen(
            [ruta_exe, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
            close_fds=True,
        )
