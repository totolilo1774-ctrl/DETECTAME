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


_PUNTUACION_PREVIA = frozenset(".!?…;:,")


def _saltar_puntuacion(texto: str, ini: int, fin: int) -> int:
    """Algunos patrones exigen el final de la frase anterior («. Además,»); el subrayado empieza en la palabra."""
    while ini < fin and (texto[ini].isspace() or texto[ini] in _PUNTUACION_PREVIA):
        ini += 1
    return ini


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
            ini = _saltar_puntuacion(texto, ini, fin)
            if ini >= ultimo_fin:
                encontradas.append(Coincidencia(r.id, Tramo(ini, fin, texto[ini:fin])))
                ultimo_fin = fin
    encontradas.sort(key=lambda c: (c.tramo.inicio, c.tramo.fin))
    return encontradas


# --- Métricas --------------------------------------------------------------

# Palabras gramaticales: si una frase empieza por una de ellas igual que la anterior, no es un inicio repetido.
# Artículos, contracciones, preposiciones, conjunciones, clíticos y posesivos átonos. Las palabras de contenido,
# los pronombres sujeto («Ella»), «no», «es» o «Era» sí cuentan.
PALABRAS_GRAMATICALES = frozenset("""
    el la los las un una unos unas lo al del
    a ante bajo con contra de desde durante en entre hacia hasta mediante para por según sin so sobre tras
    y e o u ni que pero mas sino si porque aunque pues
    me te se le les nos os
    mi mis tu tus su sus nuestro nuestra nuestros nuestras vuestro vuestra vuestros vuestras
""".split())
MIN_FRASES_INICIOS = 4
MIN_FRASES_LONGITUD = 2
# Raya, barra horizontal, semirraya o guion, y detrás texto o el signo con que empieza la réplica:
# «—¿Cómo?», «—¡Cierto!», «—«Vuelva…»», «—…y entonces», «― Pase», «– ¿Pase?».
_INICIO_DIALOGO = re.compile(r"[—―–-]\s*(?:[¿¡«\"“'(…]|\.\.\.|\w)")


@dataclass(frozen=True)
class DetalleFrases:
    """Lo que hace falta para redactar las cifras de un grupo; no se guarda en la base."""

    frases: int  # frases contadas (sin diálogo)
    repeticiones: int
    palabra_repetida: str | None  # tal como aparece en el texto, p. ej. «Ella»
    dialogo_excluido: bool
    min_palabras: int
    max_palabras: int
    parrafos: int
    medibles: tuple[str, ...] = ()  # tupla, no conjunto: el informe se serializa a JSON
    longitudes: tuple[int, ...] = ()


@dataclass
class MetricasParrafo:
    tramo: Tramo
    palabras: int
    valores: dict[str, float]
    detalle: DetalleFrases | None = None  # None: construido a mano; se da todo por medible


_PALABRA = re.compile(r"[a-záéíóúüñ]+")
_PRIMERA_PALABRA = re.compile(r"[^\W\d_]+")


def es_dialogo(parrafo: str) -> bool:
    """Línea de diálogo con raya (o guion): empieza por «—», «―», «–» o «-» seguido de texto o de «¿», «¡», ««», «…»."""
    return _INICIO_DIALOGO.match(parrafo.lstrip()) is not None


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


def _medir(texto: str) -> tuple[dict[str, float], DetalleFrases]:
    parrafos = dividir_en_parrafos(texto)
    # (frase, es_diálogo) en orden; el diálogo se salta para longitud, variación e inicios.
    secuencia = [(f, es_dialogo(p.texto)) for p in parrafos for f in dividir_en_frases(p.texto)]
    narradas = [f for f, dialogo in secuencia if not dialogo]
    longitudes = [contar_palabras(f.texto) for f in narradas]
    medibles = {"riqueza_lexica"}

    media = variacion = 0.0
    if len(longitudes) >= MIN_FRASES_LONGITUD:
        media = statistics.fmean(longitudes)
        variacion = statistics.pstdev(longitudes) / media if media else 0.0
        medibles |= {"longitud_media_frase", "variacion_frases"}

    # Solo pares de frases narradas seguidas en el original (un diálogo en medio corta la cadena).
    inicios: list[str | None] = []
    for f, dialogo in secuencia:
        m = _PRIMERA_PALABRA.search(f.texto) if not dialogo else None
        inicios.append(m.group() if m else None)
    pares = repeticiones = 0
    formas: dict[str, str] = {}
    cuenta: Counter[str] = Counter()
    for (fa, da), (fb, db), a, b in zip(secuencia, secuencia[1:], inicios, inicios[1:]):
        if da or db:
            continue
        pares += 1
        if a is not None and b is not None and a.lower() == b.lower() and a.lower() not in PALABRAS_GRAMATICALES:
            repeticiones += 1
            formas.setdefault(a.lower(), a)
            cuenta[a.lower()] += 1
    inicios_rep = 0.0
    if len(narradas) >= MIN_FRASES_INICIOS and pares:
        inicios_rep = repeticiones / pares
        medibles.add("inicios_repetidos")
    else:
        repeticiones = 0
        cuenta.clear()
    palabra = formas[max(cuenta, key=cuenta.get)] if cuenta else None  # empate: la primera en aparecer

    valores = {
        "variacion_frases": variacion,
        "riqueza_lexica": _mattr(texto),
        "inicios_repetidos": inicios_rep,
        "longitud_media_frase": media,
    }
    detalle = DetalleFrases(
        frases=len(narradas),
        repeticiones=repeticiones,
        palabra_repetida=palabra,
        dialogo_excluido=len(narradas) < len(secuencia),
        min_palabras=min(longitudes, default=0),
        max_palabras=max(longitudes, default=0),
        parrafos=len(parrafos),
        medibles=tuple(k for k in METRICAS if k in medibles),
        longitudes=tuple(longitudes),
    )
    return valores, detalle


def _valores(texto: str) -> dict[str, float]:
    return _medir(texto)[0]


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
        valores, detalle = _medir(tramo.texto)
        resultado.append(MetricasParrafo(tramo, contar_palabras(tramo.texto), valores, detalle))
    return resultado
