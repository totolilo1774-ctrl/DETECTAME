"""Exporta una copia del archivo Word (.docx) original con las señales de Detectame como comentarios al margen
y, si el autor ha aplicado reescrituras en el Corrector, como Control de cambios real de Word (<w:del>/<w:ins>).

Respeta las cursivas, negritas, notas y estilos del manuscrito original.
"""

from __future__ import annotations

import copy
import io
import zipfile
from collections.abc import Iterable
from datetime import datetime, timezone

import docx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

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


def _crear_run_xml(texto: str, rpr, etiqueta_texto: str = "w:t"):
    r = OxmlElement("w:r")
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    t = OxmlElement(etiqueta_texto)
    t.set(qn("xml:space"), "preserve")
    t.text = texto
    r.append(t)
    return r


def _aplicar_cambio_en_parrafo(parrafo, original: str, nuevo: str, rev_id: int, fecha_iso: str) -> tuple[bool, int]:
    """Inserta un par <w:del>/<w:ins> en el lugar exacto de `original` dentro de `parrafo`, conservando estilos."""
    runs = [r for r in parrafo.runs if r.text]
    if not runs:
        return False, rev_id
    completo = "".join(r.text for r in runs)
    pos = completo.find(original)
    if pos < 0:
        return False, rev_id
    fin = pos + len(original)

    # Localizar los runs que intersectan [pos, fin)
    afectados = []
    cursor = 0
    for r in runs:
        tam = len(r.text)
        r_ini, r_fin = cursor, cursor + tam
        if r_fin > pos and r_ini < fin:
            afectados.append((r, r_ini, r_fin))
        cursor = r_fin
    if not afectados:
        return False, rev_id

    primer_r, p_ini, _ = afectados[0]
    ultimo_r, u_ini, _ = afectados[-1]
    prefijo = primer_r.text[: max(0, pos - p_ini)]
    sufijo = ultimo_r.text[max(0, fin - u_ini):]
    rpr_primero = primer_r._r.find(qn("w:rPr"))
    rpr_ultimo = ultimo_r._r.find(qn("w:rPr"))

    nodos_nuevos = []
    if prefijo:
        nodos_nuevos.append(_crear_run_xml(prefijo, rpr_primero, "w:t"))

    el_del = OxmlElement("w:del")
    el_del.set(qn("w:id"), str(rev_id))
    el_del.set(qn("w:author"), AUTOR_COMENTARIO)
    el_del.set(qn("w:date"), fecha_iso)
    el_del.append(_crear_run_xml(original, rpr_primero, "w:delText"))
    nodos_nuevos.append(el_del)
    rev_id += 1

    if nuevo:
        el_ins = OxmlElement("w:ins")
        el_ins.set(qn("w:id"), str(rev_id))
        el_ins.set(qn("w:author"), AUTOR_COMENTARIO)
        el_ins.set(qn("w:date"), fecha_iso)
        el_ins.append(_crear_run_xml(nuevo, rpr_primero, "w:t"))
        nodos_nuevos.append(el_ins)
        rev_id += 1

    if sufijo:
        nodos_nuevos.append(_crear_run_xml(sufijo, rpr_ultimo, "w:t"))

    ancla = primer_r._r
    for nodo in nodos_nuevos:
        ancla.addprevious(nodo)
    for r, _, _ in afectados:
        padre = r._r.getparent()
        if padre is not None:
            padre.remove(r._r)
    return True, rev_id


def _aplicar_control_cambios(doc, cambios: Iterable[dict]) -> int:
    """Aplica cambios aceptados como Control de cambios nativo de Word. Devuelve cuántos se aplicaron."""
    lista = [
        (str(c.get("original") or ""), str(c.get("nuevo") or ""))
        for c in (cambios or [])
        if isinstance(c, dict) and str(c.get("original") or "").strip() and c.get("original") != c.get("nuevo")
    ]
    if not lista:
        return 0
    fecha_iso = datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    rev_id = 1000
    aplicados = 0
    for orig, nuevo in lista:
        for p in doc.paragraphs:
            if orig in p.text:
                ok, rev_id = _aplicar_cambio_en_parrafo(p, orig, nuevo, rev_id, fecha_iso)
                if ok:
                    aplicados += 1
                    break
    return aplicados


def anotar_docx(datos_docx: bytes, inf: dict, cambios: Iterable[dict] | None = None) -> tuple[bytes, int]:
    """Devuelve `(bytes_docx, comentarios_anadidos)` con comentarios al margen y control de cambios opcional."""
    from detectame.textos import comprobar_zip

    try:
        comprobar_zip(datos_docx, "DOCX")
        doc = docx.Document(io.BytesIO(datos_docx))
    except (zipfile.BadZipFile, ValueError, KeyError, OSError) as exc:
        raise ValueError("El archivo Word no es un .docx válido o supera los límites de seguridad.") from exc

    if cambios:
        _aplicar_control_cambios(doc, cambios)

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
