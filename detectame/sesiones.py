"""Historial local de sesiones de análisis y sus versiones (antes y después).

Se guarda en `<carpeta_datos>/sesiones/<id>.json`. Nada sale del ordenador.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

CARPETA_SESIONES = "sesiones"
MAX_SESIONES = 30
MAX_VERSIONES = 10
_ID_VALIDO = re.compile(r"^[0-9a-f]{8,32}$")


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _carpeta(datos: Path) -> Path:
    return Path(datos) / CARPETA_SESIONES


def _ruta_sesion(datos: Path, sid: str) -> Path:
    if not isinstance(sid, str) or not _ID_VALIDO.match(sid):
        raise ValueError("Identificador de sesión no válido.")
    return _carpeta(datos) / f"{sid}.json"


def _titulo_por_defecto(informe: dict, titulo: str | None) -> str:
    limpio = " ".join((titulo or "").split()).strip()
    if limpio:
        return limpio[:90]
    texto = " ".join((informe.get("texto") or "").split()).strip()
    if not texto:
        return "Manuscrito sin título"
    return (texto[:60] + "…") if len(texto) > 60 else texto


def _resumen_version(v: dict) -> dict:
    return {
        "fecha": v.get("fecha", ""),
        "etiqueta": v.get("etiqueta", ""),
        "palabras": int(v.get("palabras") or 0),
        "porcentaje_ia": v.get("porcentaje_ia"),
        "porcentaje_texto": v.get("porcentaje_texto") or "—",
        "marcas_n": int(v.get("marcas_n") or 0),
    }


def _extraer_metricas(informe: dict) -> tuple[int, float | None, str, int]:
    palabras = int(informe.get("palabras") or 0)
    ver = informe.get("veredicto") or {}
    pct = ver.get("porcentaje_ia")
    pct_val = float(pct) if isinstance(pct, (int, float)) else None
    pct_txt = str(ver.get("porcentaje_texto") or "—")
    marcas_n = len(informe.get("marcas") or [])
    return palabras, pct_val, pct_txt, marcas_n


def _escribir_atomico(ruta: Path, contenido: dict) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(contenido, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ruta)


def _podar_antiguas(carpeta: Path) -> None:
    if not carpeta.is_dir():
        return
    archivos = sorted(
        (p for p in carpeta.glob("*.json") if _ID_VALIDO.match(p.stem)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for viejo in archivos[MAX_SESIONES:]:
        try:
            viejo.unlink(missing_ok=True)
        except OSError:
            pass


def _resumen_sesion(data: dict) -> dict:
    versiones = data.get("versiones") or []
    ultima = versiones[-1] if versiones else {}
    primera = versiones[0] if versiones else {}
    return {
        "id": data.get("id", ""),
        "titulo": data.get("titulo", "Manuscrito"),
        "modo": data.get("modo", "corrector"),
        "creado": data.get("creado", ""),
        "actualizado": data.get("actualizado", ""),
        "num_versiones": len(versiones),
        "palabras": int(ultima.get("palabras") or 0),
        "porcentaje_ia": ultima.get("porcentaje_ia"),
        "porcentaje_texto": ultima.get("porcentaje_texto") or "—",
        "marcas_n": int(ultima.get("marcas_n") or 0),
        "primera_version": _resumen_version(primera) if primera else None,
        "versiones": [_resumen_version(v) for v in versiones],
    }


def guardar_sesion(
    datos: Path,
    *,
    informe: dict,
    modo: str = "corrector",
    titulo: str | None = None,
    etiqueta: str | None = None,
    sesion_id: str | None = None,
) -> dict:
    """Crea una sesión nueva o añade una versión a una sesión existente. Devuelve su resumen."""
    if modo not in ("corrector", "juez"):
        raise ValueError("El modo de sesión debe ser «corrector» o «juez».")
    ahora = _ahora_iso()
    palabras, pct_val, pct_txt, marcas_n = _extraer_metricas(informe)
    existente = None
    sid = None

    if sesion_id:
        try:
            ruta = _ruta_sesion(datos, sesion_id)
            if ruta.is_file():
                existente = json.loads(ruta.read_text(encoding="utf-8"))
                sid = sesion_id
        except (ValueError, OSError):
            existente = None

    if existente is not None and isinstance(existente, dict):
        versiones = list(existente.get("versiones") or [])
        num = len(versiones) + 1
        nueva_v = {
            "fecha": ahora,
            "etiqueta": (etiqueta or f"Revisión {num}").strip()[:60],
            "palabras": palabras,
            "porcentaje_ia": pct_val,
            "porcentaje_texto": pct_txt,
            "marcas_n": marcas_n,
            "informe": informe,
        }
        versiones.append(nueva_v)
        if len(versiones) > MAX_VERSIONES:
            # Conservamos siempre la versión inicial (para comparar antes/después) y las más recientes
            versiones = [versiones[0]] + versiones[-(MAX_VERSIONES - 1):]
        existente["versiones"] = versiones
        existente["actualizado"] = ahora
        if titulo and titulo.strip():
            existente["titulo"] = _titulo_por_defecto(informe, titulo)
        _escribir_atomico(_ruta_sesion(datos, sid), existente)
        return _resumen_sesion(existente)

    sid = uuid.uuid4().hex[:12]
    nueva = {
        "id": sid,
        "titulo": _titulo_por_defecto(informe, titulo),
        "modo": modo,
        "creado": ahora,
        "actualizado": ahora,
        "versiones": [
            {
                "fecha": ahora,
                "etiqueta": (etiqueta or "Análisis inicial").strip()[:60],
                "palabras": palabras,
                "porcentaje_ia": pct_val,
                "porcentaje_texto": pct_txt,
                "marcas_n": marcas_n,
                "informe": informe,
            }
        ],
    }
    _escribir_atomico(_ruta_sesion(datos, sid), nueva)
    _podar_antiguas(_carpeta(datos))
    return _resumen_sesion(nueva)


def listar_sesiones(datos: Path, modo: str | None = None) -> list[dict]:
    """Lista las sesiones guardadas ordenadas de más reciente a más antigua (sin cargar el texto completo en el resumen)."""
    carpeta = _carpeta(datos)
    if not carpeta.is_dir():
        return []
    salida: list[dict] = []
    for archivo in carpeta.glob("*.json"):
        if not _ID_VALIDO.match(archivo.stem):
            continue
        try:
            data = json.loads(archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("Sesión dañada ignorada: %s", archivo.name)
            continue
        if not isinstance(data, dict):
            continue
        if modo and data.get("modo") != modo:
            continue
        salida.append(_resumen_sesion(data))
    salida.sort(key=lambda s: s.get("actualizado", ""), reverse=True)
    return salida


def cargar_sesion(datos: Path, sesion_id: str, version: int | None = None) -> dict:
    """Carga una sesión completa y devuelve su resumen junto al `informe` de la versión pedida (última por defecto)."""
    ruta = _ruta_sesion(datos, sesion_id)
    if not ruta.is_file():
        raise FileNotFoundError("Esa sesión ya no existe.")
    data = json.loads(ruta.read_text(encoding="utf-8"))
    versiones = data.get("versiones") or []
    if not versiones:
        raise ValueError("La sesión no contiene versiones válidas.")
    idx = len(versiones) - 1 if version is None else int(version)
    if idx < 0 or idx >= len(versiones):
        raise ValueError("Número de versión fuera de rango.")
    res = _resumen_sesion(data)
    res["version_activa"] = idx
    res["informe"] = versiones[idx].get("informe")
    return res


def borrar_sesion(datos: Path, sesion_id: str) -> bool:
    """Elimina una sesión guardada. Devuelve True si existía."""
    ruta = _ruta_sesion(datos, sesion_id)
    if not ruta.is_file():
        return False
    ruta.unlink(missing_ok=True)
    return True
