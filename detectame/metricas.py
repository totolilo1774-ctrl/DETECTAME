"""Métricas por párrafo y búsqueda de rasgos de escritura de IA.

Las métricas son deterministas y de coste lineal, y se normalizan por frase o por
ventana, de modo que un texto corto y un libro entero son comparables.
"""

import re
import statistics
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from detectame.rutas import ruta_paquete
from detectame.textos import Tramo, contar_palabras, dividir_en_frases, dividir_en_parrafos

METRICAS = ("variacion_frases", "riqueza_lexica", "inicios_repetidos", "longitud_media_frase")
VENTANA_MATTR = 50
RUTA_RASGOS = ruta_paquete("rasgos.yaml")


# --- Rasgos ----------------------------------------------------------------

@dataclass
class Rasgo:
    id: str
    nombre: str
    descripcion: str
    patrones: list[str]


@dataclass
class Coincidencia:
    rasgo_id: str
    tramo: Tramo


def cargar_rasgos(ruta: Path | None = None) -> list[Rasgo]:
    datos = yaml.safe_load((ruta or RUTA_RASGOS).read_text(encoding="utf-8"))
    return [
        Rasgo(r["id"], r["nombre"], " ".join(r["descripcion"].split()), list(r.get("patrones") or []))
        for r in datos["rasgos"]
    ]


@lru_cache(maxsize=None)
def _compilar(patron: str) -> re.Pattern:
    return re.compile(patron, re.IGNORECASE | re.MULTILINE)


def buscar_rasgos(texto: str, rasgos: list[Rasgo]) -> list[Coincidencia]:
    """Una coincidencia por aparición de un rasgo, ordenadas por posición.

    Si varios patrones del mismo rasgo se solapan, cuenta una sola vez (la que empieza antes y es más larga).
    """
    encontradas = []
    for r in rasgos:
        tramos = sorted(
            ((m.start(), m.end()) for patron in r.patrones for m in _compilar(patron).finditer(texto)),
            key=lambda t: (t[0], -t[1]),
        )
        ultimo_fin = -1
        for ini, fin in tramos:
            if ini >= ultimo_fin:
                encontradas.append(Coincidencia(r.id, Tramo(ini, fin, texto[ini:fin])))
                ultimo_fin = fin
    encontradas.sort(key=lambda c: (c.tramo.inicio, c.tramo.fin))
    return encontradas


# --- Métricas --------------------------------------------------------------

@dataclass
class MetricasParrafo:
    tramo: Tramo
    palabras: int
    valores: dict[str, float]


_PALABRA = re.compile(r"[a-záéíóúüñ]+")
_PRIMERA_PALABRA = re.compile(r"[^\W\d_]+")


def _mattr(texto: str, ventana: int = VENTANA_MATTR) -> float:
    fichas = _PALABRA.findall(texto.lower())
    n = len(fichas)
    if n == 0:
        return 0.0
    w = min(ventana, n)
    cuenta = Counter(fichas[:w])
    distintas = len(cuenta)
    suma = distintas
    for i in range(w, n):
        entrante, saliente = fichas[i], fichas[i - w]
        cuenta[entrante] += 1
        if cuenta[entrante] == 1:
            distintas += 1
        cuenta[saliente] -= 1
        if cuenta[saliente] == 0:
            distintas -= 1
        suma += distintas
    return suma / ((n - w + 1) * w)


def _valores(texto: str) -> dict[str, float]:
    frases = dividir_en_frases(texto)
    longitudes = [contar_palabras(f.texto) for f in frases]
    media = statistics.fmean(longitudes) if longitudes else 0.0
    variacion = statistics.pstdev(longitudes) / media if len(longitudes) > 1 and media else 0.0
    inicios = []
    for f in frases:
        m = _PRIMERA_PALABRA.search(f.texto)
        inicios.append(m.group().lower() if m else None)
    repetidos = sum(1 for a, b in zip(inicios, inicios[1:]) if a is not None and a == b)
    return {
        "variacion_frases": variacion,
        "riqueza_lexica": _mattr(texto),
        "inicios_repetidos": repetidos / (len(inicios) - 1) if len(inicios) > 1 else 0.0,
        "longitud_media_frase": media,
    }


def _agrupar_parrafos(parrafos: list[Tramo], min_palabras: int) -> list[list[Tramo]]:
    grupos: list[list[Tramo]] = []
    actual: list[Tramo] = []
    palabras = 0
    for p in parrafos:
        actual.append(p)
        palabras += contar_palabras(p.texto)
        if palabras >= min_palabras:
            grupos.append(actual)
            actual, palabras = [], 0
    if actual:
        if grupos:
            grupos[-1].extend(actual)
        else:
            grupos.append(actual)
    return grupos


def calcular_metricas(texto: str, min_palabras: int = 40) -> list[MetricasParrafo]:
    resultado = []
    for grupo in _agrupar_parrafos(dividir_en_parrafos(texto), min_palabras):
        inicio, fin = grupo[0].inicio, grupo[-1].fin
        tramo = Tramo(inicio, fin, texto[inicio:fin])
        resultado.append(MetricasParrafo(tramo, contar_palabras(tramo.texto), _valores(tramo.texto)))
    return resultado
