"""Compara las cifras de un texto con la base de referencia y redacta cada motivo.

Las frases de `Evidencia.texto` las genera este código, nunca un modelo de lenguaje:
cualquier cifra que se cite después tiene que aparecer en una de ellas.
"""

from dataclasses import dataclass
from typing import Literal

from detectame.formato import entre_comillas, num as _num, pct as _pct
from detectame.metricas import METRICAS, Coincidencia, MetricasParrafo, Rasgo
from detectame.referencia import CAPA_CONTROL, CAPAS_HUMANAS, PALABRAS_MINIMAS, BaseReferencia
from detectame.textos import Tramo

UMBRAL_PERCENTIL = 1.0
PALABRAS_CONTROL_DIRECCION = 30_000
FUENTES_CONTROL_DIRECCION = 3
# Hacia dónde empuja la IA cada métrica; solo ese lado cuenta como indicio.
DIRECCIONES_FIJAS = {
    "variacion_frases": "bajo",
    "riqueza_lexica": "bajo",
    "inicios_repetidos": "alto",
    "longitud_media_frase": "ambos",
}
FACTOR_RASGO = 3.0

AVISO_BASE_PEQUENA = "Base de referencia pequeña: las comparaciones aún no son fiables."
FRASE_CONTROL = " Se parece más a la capa de IA de control que a la humana."

NOMBRES_CAPA = {"clasicos": "clásicos", "moderna": "moderna", "propia": "tus libros", "traducida": "traducciones"}

# métrica -> (nombre, cola de la frase si es bajo, cola si es alto, formato del valor)
# La cola sigue a «… de los párrafos humanos de tu base» y concuerda con «tiene/empieza/repite».
_METRICAS_TEXTO = {
    "variacion_frases": (
        "Variación de la longitud de las frases",
        "tiene las frases tan uniformes en longitud",
        "tiene las frases tan variadas en longitud",
        "num",
    ),
    "riqueza_lexica": (
        "Riqueza de vocabulario",
        "tiene un vocabulario tan pobre",
        "tiene un vocabulario tan rico",
        "num",
    ),
    "inicios_repetidos": (
        "Frases que empiezan igual que la anterior",
        "empieza tan pocas frases igual que la anterior",
        "empieza tantas frases igual que la anterior",
        "pct",
    ),
    "longitud_media_frase": (
        "Longitud media de las frases",
        "tiene las frases tan cortas",
        "tiene las frases tan largas",
        "palabras",
    ),
}


@dataclass
class Evidencia:
    tramo: Tramo
    tipo: Literal["metrica", "rasgo"]
    clave: str
    valor: float
    percentil: float | None
    percentil_por_capa: dict[str, float | None]
    frecuencia_texto: float | None
    frecuencia_base: float | None
    parecido_control: bool | None
    texto: str


def _cabeza_metrica(raro: float) -> str:
    if raro == 0:
        return "Ningún párrafo humano de tu base"
    if raro < 0.1:
        return f"{_pct(raro).capitalize()} de los párrafos humanos de tu base"
    return f"Solo el {_pct(raro)} de los párrafos humanos de tu base"


def _valor_legible(metrica: str, v: float) -> str:
    formato = _METRICAS_TEXTO[metrica][3]
    if formato == "pct":
        return _pct(100 * v)
    if formato == "palabras":
        return f"{_num(v, 1)} palabras"
    return _num(v, 2)


def direccion_ia(base: BaseReferencia, metrica: str) -> Literal["bajo", "alto", "ambos"]:
    """Lado de la métrica donde está la IA: el del control si hay control suficiente; si no, el fijo."""
    if (
        base.palabras((CAPA_CONTROL,)) >= PALABRAS_CONTROL_DIRECCION
        and len(base.fuentes_control()) >= FUENTES_CONTROL_DIRECCION
    ):
        control = base.mediana(metrica, CAPA_CONTROL)
        humana = base.mediana(metrica)
        if control is not None and humana is not None:
            return "bajo" if control < humana else "alto"
    return DIRECCIONES_FIJAS[metrica]


def _evidencia_metrica(m: MetricasParrafo, metrica: str, base: BaseReferencia) -> Evidencia | None:
    valor = m.valores[metrica]
    p = base.percentil(metrica, valor)
    if p is None:
        return None
    direccion = direccion_ia(base, metrica)
    es_bajo = p <= UMBRAL_PERCENTIL and direccion in ("bajo", "ambos")
    es_alto = p >= 100 - UMBRAL_PERCENTIL and direccion in ("alto", "ambos")
    if not (es_bajo or es_alto):
        return None
    nombre, bajo, alto, _ = _METRICAS_TEXTO[metrica]
    por_capa = {c: base.percentil(metrica, valor, c) for c in CAPAS_HUMANAS}
    partes = []
    for c in CAPAS_HUMANAS:
        pc = por_capa[c]
        if pc is not None:
            partes.append(f"{NOMBRES_CAPA[c]} {_pct(pc if es_bajo else 100 - pc)}")
    raro = p if es_bajo else 100 - p
    texto = (
        f"{nombre}: {_valor_legible(metrica, valor)}. "
        f"{_cabeza_metrica(raro)} {bajo if es_bajo else alto}"
        f" ({', '.join(partes)})."
    )
    parecido = None
    mediana_ia = base.mediana(metrica, CAPA_CONTROL)
    if mediana_ia is not None:
        parecido = abs(valor - mediana_ia) < abs(valor - base.mediana(metrica))
        if parecido:
            texto += FRASE_CONTROL
    return Evidencia(m.tramo, "metrica", metrica, valor, p, por_capa, None, None, parecido, texto)


def _evidencia_rasgo(
    rasgo: Rasgo, coincidencias: list[Coincidencia], palabras_texto: int, base: BaseReferencia
) -> Evidencia | None:
    frecuencia = base.frecuencia(rasgo.id)
    if frecuencia is None or not frecuencia[1] or not palabras_texto:
        return None
    apariciones, palabras_base = frecuencia
    n = len(coincidencias)
    f_texto = n / palabras_texto * 10_000
    f_base = apariciones / palabras_base * 10_000
    veces = "una vez" if n == 1 else f"{_num(n)} veces"
    cabeza = f'{entre_comillas(rasgo.nombre)} aparece {veces} en {_num(palabras_texto)} palabras'
    if apariciones == 0:
        texto = f"{cabeza}; en tu base de {_num(palabras_base)} palabras no aparece ni una vez."
    elif f_texto > FACTOR_RASGO * f_base:
        texto = f"{cabeza}; en tu base, una vez cada {_num(round(palabras_base / apariciones))} palabras."
    else:
        return None
    primero = min(coincidencias, key=lambda c: c.tramo.inicio)
    return Evidencia(primero.tramo, "rasgo", rasgo.id, float(n), None, {}, f_texto, f_base, None, texto)


def comparar(
    metricas: list[MetricasParrafo],
    coincidencias: list[Coincidencia],
    rasgos: list[Rasgo],
    palabras_texto: int,
    base: BaseReferencia,
) -> tuple[list[Evidencia], list[str]]:
    if base.palabras() < PALABRAS_MINIMAS:
        return [], [AVISO_BASE_PEQUENA]
    evidencias: list[Evidencia] = []
    for m in metricas:
        for metrica in METRICAS:
            if (e := _evidencia_metrica(m, metrica, base)) is not None:
                evidencias.append(e)
    # `inicios_repetidos` se deriva solo de la métrica, no de patrones.
    por_rasgo: dict[str, list[Coincidencia]] = {}
    for c in coincidencias:
        por_rasgo.setdefault(c.rasgo_id, []).append(c)
    for rasgo in rasgos:
        if rasgo.id == "inicios_repetidos" or rasgo.id not in por_rasgo:
            continue
        if (e := _evidencia_rasgo(rasgo, por_rasgo[rasgo.id], palabras_texto, base)) is not None:
            evidencias.append(e)
    return evidencias, []
