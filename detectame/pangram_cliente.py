"""Envoltorio del SDK de Pangram: segunda opinión opcional sobre un texto."""

from dataclasses import dataclass, field

import requests
from pangram import PangramRequestError, PangramText

from detectame.formato import num, pct

UMBRAL_HUMANO_MAXIMO = 0.30
UMBRAL_IA_MINIMO = 0.70
PROPORCION_IA_MINIMA = 0.80


@dataclass
class VentanaPangram:
    inicio: int
    fin: int  # exclusivo
    puntuacion: float
    etiqueta: str
    confianza: str


@dataclass
class ResultadoPangram:
    fraccion_ia: float
    fraccion_asistida: float
    fraccion_humana: float
    prediccion: str
    ventanas: list[VentanaPangram] = field(default_factory=list)
    texto_devuelto: str = ""


class PangramNoDisponible(Exception):
    """Pangram no ha podido analizar el texto (sin saldo, sin red, clave errónea...)."""


def analizar_con_pangram(texto: str, cliente: PangramText) -> ResultadoPangram:
    try:
        r = cliente.predict(texto, model="default")
    except (PangramRequestError, ValueError, TimeoutError, requests.RequestException) as error:
        raise PangramNoDisponible(f"Pangram no está disponible: {error}") from error
    ventanas = [
        VentanaPangram(
            inicio=v["start_index"],
            fin=v["end_index"],
            puntuacion=v["ai_assistance_score"],
            etiqueta=v["label"],
            confianza=v["confidence"],
        )
        for v in r.get("windows", [])
    ]
    return ResultadoPangram(
        fraccion_ia=r["fraction_ai"],
        fraccion_asistida=r["fraction_ai_assisted"],
        fraccion_humana=r["fraction_human"],
        prediccion=r["prediction_short"],
        ventanas=ventanas,
        texto_devuelto=r["text"],
    )


def evaluar_umbral(humanos: list[float], ia: list[float]) -> tuple[bool, str]:
    """Prueba de fuego: humanos nunca por encima de 0,30 y al menos el 80 % de los textos de IA por encima de 0,70."""
    if not humanos or not ia:
        return False, "NO PASA: faltan textos; hacen falta bloques humanos y textos de IA para decidir."
    peor_humano = max(humanos)
    detectados = sum(1 for x in ia if x > UMBRAL_IA_MINIMO) / len(ia)
    fallos = []
    if peor_humano > UMBRAL_HUMANO_MAXIMO:
        fallos.append(
            f"un bloque humano sale con {num(peor_humano, 2)} de fracción de IA "
            f"(máximo admitido: {num(UMBRAL_HUMANO_MAXIMO, 2)})"
        )
    if detectados < PROPORCION_IA_MINIMA:
        fallos.append(
            f"solo el {pct(detectados * 100)} de los textos de IA supera {num(UMBRAL_IA_MINIMO, 2)} "
            f"(mínimo: {pct(PROPORCION_IA_MINIMA * 100)})"
        )
    if fallos:
        return False, "NO PASA: " + "; ".join(fallos) + "."
    return True, (
        f"PASA: el peor bloque humano sale con {num(peor_humano, 2)} y el {pct(detectados * 100)} "
        f"de los textos de IA supera {num(UMBRAL_IA_MINIMO, 2)}."
    )
