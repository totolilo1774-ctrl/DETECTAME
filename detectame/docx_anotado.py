"""Exporta una copia del archivo Word (.docx) original con las señales de Detectame como comentarios al margen.

No toca ni una sola letra, cursiva, nota ni estilo del manuscrito del autor: solo añade comentarios
de Word en los tramos señalados del documento original.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterable

import docx

AUTOR_COMENTARIO = "Detectame"
INICIALES_COMENTARIO = "DT"


def _normalizar_espacios(texto: str) -> str:
    return " ".join(texto.split())


def _texto_comentario_marca(m: dict) -> str:
    partes: list[str] = []
    if m.get("solo_claude") and m.get("tipo") != "evidencia":
        partes.append("[Solo Claude]")
    rasgos = [r for r in (m.get("rasgos") or []) if r]
    if rasgos:
        partes.append(" · ".join(rasgos))
    for linea in m.get("predicciones_texto") or []:
        if linea:
            partes.append(linea)
    for linea in m.get("evidencias_texto") or []:
        if linea:
            partes.append(linea)
    if m.get("pangram_texto"):
        partes.append(f"Pangram: {m['pangram_texto']}")
    if m.get("explicacion"):
        partes.append(m["explicacion"])
    return "\n".join(partes) if partes else "Fragmento señalado por Detectame."


def _texto_comentario_grupo(g: dict) -> str:
    partes = [g.get("texto") or f"Detector propio: {g.get('porcentaje_texto', '')}".strip()]
    for linea in g.get("evidencias_texto") or []:
        if linea:
            partes.append(linea)
    return "\n".join(p for p in partes if p)


def _runs_del_fragmento(parrafo, fragmento: str) -> list:
    """Devuelve los runs del párrafo que cubren `fragmento` (sin dividir runs ni tocar el texto)."""
    runs = [r for r in parrafo.runs if r.text]
    if not runs:
        return []
    completo = "".join(r.text for r in runs)
    pos = completo.find(fragmento)
    if pos < 0:
        return runs
    fin = pos + len(fragmento)
    elegidos = []
    cursor = 0
    for r in runs:
        tam = len(r.text)
        if cursor + tam > pos and cursor < fin:
            elegidos.append(r)
        cursor += tam
    return elegidos or runs


def _buscar_parrafo(parrafos: list, parrafos_norm: list[str], aguja: str, desde: int) -> int | None:
    """Localiza el primer párrafo a partir de `desde` que contiene `aguja` (exacta o normalizada)."""
    if not aguja:
        return None
    aguja_norm = _normalizar_espacios(aguja)
    if not aguja_norm:
        return None
    muestra = aguja_norm[:120]
    for i in range(desde, len(parrafos)):
        if aguja in parrafos[i].text or muestra in parrafos_norm[i]:
            return i
    # Segunda vuelta desde el principio por si el orden varió ligeramente
    for i in range(0, desde):
        if aguja in parrafos[i].text or muestra in parrafos_norm[i]:
            return i
    return None


def _items_a_comentar(inf: dict) -> Iterable[tuple[int, int, str]]:
    """Devuelve (inicio, fin, texto_comentario) en orden de lectura."""
    texto = inf.get("texto") or ""
    if not texto:
        return []
    items: list[tuple[int, int, str]] = []
    marcas = inf.get("marcas") or []
    for m in marcas:
        ini, fin = int(m.get("inicio", 0)), int(m.get("fin", 0))
        if 0 <= ini < fin <= len(texto):
            items.append((ini, fin, _texto_comentario_marca(m)))
    for g in inf.get("grupos") or []:
        if int(g.get("intensidad", 0)) < 2:
            continue
        ini, fin = int(g.get("inicio", 0)), int(g.get("fin", 0))
        if 0 <= ini < fin <= len(texto):
            # Si ya hay una marca dentro de este grupo, no duplicamos el comentario en el mismo bloque
            if any(a < fin and ini < b for a, b, _ in items):
                continue
            items.append((ini, fin, _texto_comentario_grupo(g)))
    items.sort(key=lambda x: x[0])
    return items


def anotar_docx(datos_docx: bytes, inf: dict) -> tuple[bytes, int]:
    """Devuelve `(bytes_docx, comentarios_anadidos)` sin alterar el texto ni el formato original."""
    from detectame.textos import comprobar_zip

    try:
        comprobar_zip(datos_docx, "DOCX")
        doc = docx.Document(io.BytesIO(datos_docx))
    except (zipfile.BadZipFile, ValueError, KeyError, OSError) as exc:
        raise ValueError("El archivo Word no es un .docx válido o supera los límites de seguridad.") from exc

    texto = inf.get("texto") or ""
    parrafos = [p for p in doc.paragraphs if p.text.strip()]
    parrafos_norm = [_normalizar_espacios(p.text) for p in parrafos]
    cursor_p = 0
    anadidos = 0

    for ini, fin, comentario in _items_a_comentar(inf):
        trozo = texto[ini:fin].strip()
        if not trozo:
            continue
        primera_linea = next((l.strip() for l in trozo.splitlines() if l.strip()), "")
        idx = _buscar_parrafo(parrafos, parrafos_norm, primera_linea, cursor_p)
        if idx is None:
            continue
        runs = _runs_del_fragmento(parrafos[idx], primera_linea)
        if not runs:
            continue
        doc.add_comment(runs, text=comentario, author=AUTOR_COMENTARIO, initials=INICIALES_COMENTARIO)
        anadidos += 1
        cursor_p = idx

    salida = io.BytesIO()
    doc.save(salida)
    return salida.getvalue(), anadidos
