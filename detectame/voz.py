"""Perfil de voz del autor y párrafos suyos de muestra (spec §7.8), sacados de la capa «propia».

Las cifras de rasgos salen de la base; lo demás (longitud de las frases, inicios de párrafo,
diálogo y muestras) se lee en el momento de las copias de `biblioteca/`. No se guarda ningún
texto: si falta un archivo, el perfil se queda con lo que da la base y no hay muestras.
"""

import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from detectame.metricas import Rasgo
from detectame.referencia import BaseReferencia
from detectame.textos import contar_palabras, dividir_en_frases, dividir_en_parrafos, leer_archivo

CAPA_PROPIA = "propia"
MIN_PALABRAS_MUESTRA = 40
PERCENTILES = (10, 25, 50, 75, 90)
INICIOS = 8
_PALABRA = re.compile(r"[^\W\d_]+")
_RAYAS = ("—", "–", "-")
PALABRAS_VACIAS = frozenset(
    """a al algo algún alguna algunas alguno algunos ante antes aquel aquella aquellas aquello aquellos así aun aún
    bajo bien cada como cómo con contra cual cuál cuando cuándo de del desde donde dónde dos e el él ella ellas ello
    ellos en entre era eran es esa esas ese eso esos esta está estaba estaban estar este esto estos fue fueron ha
    había habían han hasta hay la las le les lo los más me mi mí mis mucho muy nada ni no nos nosotros o os otra
    otras otro otros para pero poco por porque que qué quien quién se sé ser si sí sin sino sobre su sus también
    tan tanto te tenía ti todo todos tu tú tus u un una unas uno unos usted ustedes y ya yo""".split()
)


@dataclass
class PerfilVoz:
    longitudes_frase: list[int]  # palabras por frase en los percentiles 10, 25, 50, 75 y 90
    inicios_frecuentes: list[str]  # primeras palabras de párrafo más habituales, en minúscula
    rasgos_por_10000: dict[str, float]
    rasgos_nunca: list[str]
    proporcion_dialogo: float  # párrafos que empiezan con raya
    palabras: int


def _libros_propios(base: BaseReferencia):
    return [lb for lb in base.libros() if lb.capa == CAPA_PROPIA]


def textos_propios(base: BaseReferencia) -> list[str]:
    """Texto de cada libro propio leído de su copia en la biblioteca; los que no se pueden leer se saltan."""
    textos = []
    for libro in _libros_propios(base):
        ruta = Path(libro.ruta)
        try:
            textos.append(leer_archivo(ruta.name, ruta.read_bytes()))
        except (OSError, ValueError):
            continue
    return textos


def vocabulario(textos: list[str]) -> set[str]:
    return {p.lower() for t in textos for p in _PALABRA.findall(t)}


def _percentiles(valores: list[int]) -> list[int]:
    if len(valores) < 2:
        return list(valores) * len(PERCENTILES) if valores else []
    cortes = statistics.quantiles(valores, n=100, method="inclusive")
    return sorted(round(cortes[p - 1]) for p in PERCENTILES)


def perfil_de_voz(base: BaseReferencia, rasgos: list[Rasgo], textos: list[str] | None = None) -> PerfilVoz | None:
    """Cifras de la capa «propia»; `None` si no hay libros propios."""
    if not _libros_propios(base):
        return None
    textos = textos_propios(base) if textos is None else textos
    por_10000, nunca = {}, []
    for r in rasgos:
        if not r.patrones:
            continue  # los que salen de una métrica (inicios repetidos) no tienen recuento propio
        frecuencia = base.frecuencia(r.id, CAPA_PROPIA)
        if frecuencia is None or not frecuencia[1]:
            continue
        apariciones, palabras = frecuencia
        por_10000[r.id] = apariciones / palabras * 10_000
        if apariciones == 0:
            nunca.append(r.id)
    longitudes, inicios, dialogo, parrafos = [], Counter(), 0, 0
    for texto in textos:
        longitudes += [contar_palabras(f.texto) for f in dividir_en_frases(texto)]
        for p in dividir_en_parrafos(texto):
            parrafos += 1
            if p.texto.startswith(_RAYAS):
                dialogo += 1
            elif m := _PALABRA.search(p.texto):
                inicios[m.group().lower()] += 1
    return PerfilVoz(
        longitudes_frase=_percentiles([n for n in longitudes if n]),
        inicios_frecuentes=[p for p, _ in inicios.most_common(INICIOS)],
        rasgos_por_10000=por_10000,
        rasgos_nunca=nunca,
        proporcion_dialogo=dialogo / parrafos if parrafos else 0.0,
        palabras=base.palabras((CAPA_PROPIA,)),
    )


def _llenas(texto: str) -> set[str]:
    return {p for p in (x.lower() for x in _PALABRA.findall(texto)) if p not in PALABRAS_VACIAS}


def muestras_propias(base: BaseReferencia, fragmento: str, n: int = 3, textos: list[str] | None = None) -> list[str]:
    """Los `n` párrafos propios (de 40 palabras o más) con más vocabulario en común con el fragmento (Jaccard, sin palabras vacías)."""
    textos = textos_propios(base) if textos is None else textos
    buscadas = _llenas(fragmento)
    puntuados = []
    for texto in textos:
        for p in dividir_en_parrafos(texto):
            if contar_palabras(p.texto) < MIN_PALABRAS_MUESTRA:
                continue
            suyas = _llenas(p.texto)
            union = buscadas | suyas
            puntuados.append((len(buscadas & suyas) / len(union) if union else 0.0, len(puntuados), p.texto))
    puntuados.sort(key=lambda x: (-x[0], x[1]))  # en empate, el que aparece antes
    return [t for _, _, t in puntuados[:n]]
