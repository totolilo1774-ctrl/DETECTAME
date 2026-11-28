"""Composición del veredicto: detector propio > Pangram > respaldo de Claude (spec §7.2 y §7.6)."""

from dataclasses import dataclass
from typing import Literal

from detectame.claude_lector import LecturaVerificada
from detectame.detector import Medicion, Prediccion
from detectame.formato import pct
from detectame.pangram_cliente import ResultadoPangram
from detectame.textos import contar_palabras

UMBRAL_ALTO = 0.70
UMBRAL_BAJO = 0.30

_CATEGORIA_PANGRAM = {"AI": "probablemente IA", "Human": "probablemente humano", "Mixed": "mixto"}

AVISO_RESPALDO = (
    "Sin detector entrenado ni Pangram: veredicto orientativo de Claude y métricas. "
    "La fiabilidad es claramente menor."
)


@dataclass
class Veredicto:
    fuente: Literal["propio", "pangram", "respaldo"]
    porcentaje_ia: float | None
    categoria: str
    aviso: str | None
    discrepancia: str | None
    lectura_claude: str
    segunda_opinion: float | None = None
    fiabilidad: str | None = None


def _categoria(p: float) -> str:
    if p >= UMBRAL_ALTO:
        return "probablemente IA"
    if p <= UMBRAL_BAJO:
        return "probablemente humano"
    return "mixto"


def _media_ponderada(propio: list[Prediccion]) -> float:
    pesos = [contar_palabras(p.tramo.texto) for p in propio]
    total = sum(pesos)
    if total == 0:
        return sum(p.probabilidad_ia for p in propio) / len(propio)
    return sum(p.probabilidad_ia * w for p, w in zip(propio, pesos)) / total


def _fiabilidad(medicion: Medicion | None) -> str | None:
    if medicion is None:
        return None
    fp = medicion.falsos_positivos_humanos
    if fp is None:
        return "Este detector todavía no tiene una medición de fiabilidad."
    frase = f"Este detector confunde el {pct(100 * fp)} de los párrafos humanos con IA"
    fpp = medicion.falsos_positivos_propios
    if fpp is not None:
        frase += f" (el {pct(100 * fpp)} de los tuyos)"
    return frase + "."


def _discrepancia(a: float, b: float) -> str | None:
    if (a >= UMBRAL_ALTO and b <= UMBRAL_BAJO) or (a <= UMBRAL_BAJO and b >= UMBRAL_ALTO):
        return (
            f"El detector propio y Pangram no coinciden: {pct(100 * a)} frente a {pct(100 * b)}. "
            "Mira las pruebas antes de fiarte de ninguno."
        )
    return None


def componer_veredicto(
    propio: list[Prediccion] | None,
    pangram: ResultadoPangram | None,
    lectura: LecturaVerificada,
    medicion: Medicion | None,
    nota_parcial: str | None = None,
) -> Veredicto:
    aviso = None
    discrepancia = None
    segunda = None
    if propio:
        fuente = "propio"
        porcentaje = _media_ponderada(propio)
        categoria = _categoria(porcentaje)
        if pangram is not None:
            segunda = pangram.fraccion_ia
            discrepancia = _discrepancia(porcentaje, segunda)
    elif pangram is not None:
        fuente = "pangram"
        porcentaje = pangram.fraccion_ia
        categoria = _CATEGORIA_PANGRAM.get(pangram.prediccion, _categoria(porcentaje))
    else:
        fuente = "respaldo"
        porcentaje = None
        categoria = lectura.lectura_global
        aviso = AVISO_RESPALDO
    if nota_parcial:
        aviso = f"{aviso} {nota_parcial}." if aviso else f"{nota_parcial}."
    return Veredicto(
        fuente=fuente,
        porcentaje_ia=porcentaje,
        categoria=categoria,
        aviso=aviso,
        discrepancia=discrepancia,
        lectura_claude=lectura.lectura_global,
        segunda_opinion=segunda,
        fiabilidad=_fiabilidad(medicion),
    )
