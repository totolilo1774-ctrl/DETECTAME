"""Condiciones de uso, aviso de privacidad y avisos de terceros, tal como se enseñan en Configuración.

Los originales viven en `docs/legal/*.md` y `THIRD-PARTY-NOTICES.txt` (raíz del repositorio); el
instalador los mete en `detectame/textos_legales/`. La página no recibe HTML: recibe una lista de bloques
(`{"tipo": "h1" | "h2" | "h3" | "p" | "li" | "cita", "texto": ...}`) y los pinta con textContent.
"""

import re
from pathlib import Path

from detectame.rutas import ruta_paquete

_RAIZ = Path(__file__).resolve().parent.parent

DOCUMENTOS = {
    "condiciones": ("Condiciones de uso", "condiciones.md"),
    "privacidad": ("Aviso de privacidad", "privacidad.md"),
    "terceros": ("Componentes de terceros", "THIRD-PARTY-NOTICES.txt"),
}

_ENLACE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_NEGRITA = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_CODIGO = re.compile(r"`([^`]+)`")
_TITULO = re.compile(r"^(#{1,3})\s+(.*)$")
_LISTA = re.compile(r"^\s*(?:[-*]|\d+\.)\s+(.*)$")


class DocumentoNoEncontrado(Exception):
    """El documento pedido no existe o falta en la instalación."""


def ruta_documento(clave: str) -> Path:
    """Ruta del original: primero la copia empaquetada y, en desarrollo, la del repositorio."""
    if clave not in DOCUMENTOS:
        raise DocumentoNoEncontrado(clave)
    nombre = DOCUMENTOS[clave][1]
    empaquetada = ruta_paquete("textos_legales", nombre)
    if empaquetada.is_file():
        return empaquetada
    if nombre.endswith(".md"):
        return _RAIZ / "docs" / "legal" / nombre
    return _RAIZ / nombre


def leer_original(clave: str) -> str:
    ruta = ruta_documento(clave)
    try:
        return ruta.read_text(encoding="utf-8-sig")
    except OSError as e:
        raise DocumentoNoEncontrado(clave) from e


def texto_en_linea(texto: str) -> str:
    """Quita las marcas de Markdown dentro de una línea: negritas, código y enlaces («texto (url)»)."""
    texto = _ENLACE.sub(lambda m: m.group(1) if m.group(1) == m.group(2) else f"{m.group(1)} ({m.group(2)})", texto)
    texto = _NEGRITA.sub(lambda m: m.group(1) or m.group(2), texto)
    return _CODIGO.sub(r"\1", texto)


def bloques(markdown: str) -> list[dict[str, str]]:
    """Convierte el Markdown sencillo de docs/legal en bloques de texto plano.
    Entiende títulos (#, ##, ###), listas (- o 1.), citas (>) y párrafos separados por líneas en blanco."""
    salida: list[dict[str, str]] = []
    actual: dict[str, str] | None = None

    def cerrar() -> None:
        nonlocal actual
        if actual is not None and actual["texto"].strip():
            actual["texto"] = texto_en_linea(" ".join(actual["texto"].split()))
            salida.append(actual)
        actual = None

    for linea in markdown.splitlines():
        if not linea.strip():
            cerrar()
            continue
        if m := _TITULO.match(linea):
            cerrar()
            salida.append({"tipo": f"h{len(m.group(1))}", "texto": texto_en_linea(m.group(2).strip())})
            continue
        if linea.lstrip().startswith(">"):
            contenido = linea.lstrip()[1:].strip()
            if actual is None or actual["tipo"] != "cita":
                cerrar()
                actual = {"tipo": "cita", "texto": ""}
            actual["texto"] += " " + contenido
            continue
        if m := _LISTA.match(linea):
            cerrar()
            actual = {"tipo": "li", "texto": m.group(1)}
            continue
        if actual is None:
            actual = {"tipo": "p", "texto": ""}
        actual["texto"] += " " + linea.strip()
    cerrar()
    return salida


def a_texto_plano(markdown: str) -> str:
    """Versión .txt para el instalador (página de licencia de Inno Setup)."""
    lineas: list[str] = []
    for b in bloques(markdown):
        tipo, texto = b["tipo"], b["texto"]
        if tipo == "h1":
            lineas += [texto.upper(), "=" * min(len(texto), 72), ""]
        elif tipo in ("h2", "h3"):
            lineas += [texto, "-" * min(len(texto), 72), ""]
        elif tipo == "li":
            if lineas and lineas[-1] == "" and len(lineas) > 1 and lineas[-2].startswith("  - "):
                lineas.pop()
            lineas += [f"  - {texto}", ""]
        elif tipo == "cita":
            lineas += [f"    {texto}", ""]
        else:
            lineas += [texto, ""]
    return "\n".join(lineas).rstrip() + "\n"


def documento(clave: str) -> dict:
    """Lo que devuelve GET /api/legal/{clave}: título y bloques (los avisos de terceros, en texto tal cual)."""
    titulo = DOCUMENTOS[clave][0] if clave in DOCUMENTOS else ""
    original = leer_original(clave)
    if clave == "terceros":
        return {"clave": clave, "titulo": titulo, "formato": "texto", "texto": original}
    return {"clave": clave, "titulo": titulo, "formato": "bloques", "bloques": bloques(original)}
