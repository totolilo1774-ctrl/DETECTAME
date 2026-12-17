"""Compara las cifras de un texto con la base de referencia y redacta cada motivo.

Las frases de `Evidencia.texto` las genera este código, nunca un modelo de lenguaje:
cualquier cifra que se cite después tiene que aparecer en una de ellas.
"""

import math
from dataclasses import dataclass
from typing import Literal

from detectame.formato import entre_comillas, num as _num, pct as _pct, redondear
from detectame.metricas import METRICAS, Coincidencia, DetalleFrases, MetricasParrafo, Rasgo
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
# La dirección se toma de los textos de IA solo si su mediana se separa de la humana al menos esta parte
# del rango intercuartílico humano; si no, la del diseño. Con medianas casi iguales (0,589 y 0,562) la
# «variedad de las frases» pasaba a ser señal de IA y castigaba a Larra (revisión 3, F8).
DIFERENCIA_MINIMA_DIRECCION = 0.25
# Una sola aparición no es indicio: en un texto corto, cualquier giro raro supera el triple de su
# frecuencia humana con salir una vez («sin duda alguna» en el Quijote, revisión 3, F6).
MIN_APARICIONES_RASGO = 2
# Salvo que en una base grande el rasgo casi no exista en prosa humana (menos de una vez por millón de
# palabras, p. ej. «cabe destacar»): entonces una sola aparición ya es rara de verdad.
PALABRAS_BASE_RASGO_UNICO = 1_000_000
RASGO_UNICO_POR_MILLON = 1.0

AVISO_BASE_PEQUENA = "Base de referencia pequeña: las comparaciones aún no son fiables."
# Solo se menciona la IA cuando, entre los textos de IA de la biblioteca, un párrafo así es corriente:
# al menos 5 de cada 100 lo son, y al menos el triple que entre los humanos. Comparar con la mediana
# no vale: las dos medianas casi coinciden y cualquier extremo «se parecía más a la IA» (revisión 3, F7).
MIN_RARO_IA = 5.0
FACTOR_PARECIDO_IA = 3.0

NOMBRES_CAPA = {"clasicos": "clásicos", "moderna": "moderna", "propia": "tus libros", "traducida": "traducciones"}

# métrica -> (cola si es bajo, cola si es alto); cada cola es (singular, plural) y sigue a
# «… párrafo(s) humano(s)»: «ningún párrafo humano las tiene tan cortas», «3 de cada 1000 … las tienen».
_COLAS = {
    "variacion_frases": (
        ("tiene frases de longitud tan uniforme", "tienen frases de longitud tan uniforme"),
        ("tiene frases de longitud tan variada", "tienen frases de longitud tan variada"),
    ),
    "riqueza_lexica": (
        ("tiene un vocabulario tan poco variado", "tienen un vocabulario tan poco variado"),
        ("tiene un vocabulario tan variado", "tienen un vocabulario tan variado"),
    ),
    "inicios_repetidos": (
        ("repite tan pocos inicios", "repiten tan pocos inicios"),
        ("lo hace tanto", "lo hacen tanto"),
    ),
    "longitud_media_frase": (
        ("las tiene tan cortas", "las tienen tan cortas"),
        ("las tiene tan largas", "las tienen tan largas"),
    ),
}
_MIL = 1000
CUOTA_RANGO = 0.8  # el rango de longitudes que se cita cubre al menos esta parte de las frases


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


def _por_mil(raro: float) -> int:
    return int(redondear(raro * _MIL / 100, 0))


def _cola(raro: float, singular: str, plural: str) -> str:
    """«En tu base, solo 3 de cada 1000 párrafos humanos …», con «ningún» y «menos de 1»."""
    mil = _num(_MIL)
    if raro == 0:
        return f"En tu base, ningún párrafo humano {singular}."
    k = _por_mil(raro)
    if k == 0:
        return f"En tu base, menos de 1 de cada {mil} párrafos humanos {singular}."
    return f"En tu base, solo {_num(k)} de cada {mil} párrafos humanos {singular if k == 1 else plural}."


def _frecuencia_capa(raro: float) -> str:
    if raro == 0:
        return "ninguno"
    k = _por_mil(raro)
    return f"{'menos de 1' if k == 0 else _num(k)} de cada {_num(_MIL)}"


def _palabras(n: int) -> str:
    return f"{_num(n)} {'palabra' if n == 1 else 'palabras'}"


def _rango_central(longitudes: tuple[int, ...]) -> tuple[int, int, int]:
    """El rango más estrecho que contiene al menos el 80 % de las frases: (cuántas, mínimo, máximo)."""
    orden = sorted(longitudes)
    n = len(orden)
    k = max(1, math.ceil(CUOTA_RANGO * n))
    i = min(range(n - k + 1), key=lambda j: orden[j + k - 1] - orden[j])
    a, b = orden[i], orden[i + k - 1]
    return sum(1 for x in orden if a <= x <= b), a, b


def _descripcion(metrica: str, valor: float, es_bajo: bool, d: DetalleFrases | None) -> str:
    """Primera parte del motivo: qué pasa en este párrafo, en palabras llanas."""
    sujeto = "fragmento" if d is not None and d.parrafos > 1 else "párrafo"
    sin_dialogo = d is not None and d.dialogo_excluido
    if metrica == "inicios_repetidos":
        cabeza = "Inicios poco repetidos." if es_bajo else "Inicios repetidos."
        inciso = ", sin contar el diálogo," if sin_dialogo else ","
        if d is None:
            return (
                f"{cabeza} En este {sujeto}, el {_pct(100 * valor)} de las veces una frase "
                "empieza con la misma palabra que la anterior."
            )
        r, n = d.repeticiones, d.frases
        if r == 0:
            # Los artículos y demás palabras gramaticales no cuentan: sin esta salvedad, «ninguna»
            # sería falso en «El hombre… El perro…».
            return (
                f"{cabeza} En este {sujeto}{inciso} ninguna de sus {_num(n)} frases empieza con la misma "
                "palabra que la anterior, sin contar artículos, preposiciones ni conjunciones."
            )
        else:
            cuantas = f"{_num(r)} de sus {_num(n)} frases {'empieza' if r == 1 else 'empiezan'}"
        palabra = f" («{d.palabra_repetida}…»)" if r and d.palabra_repetida else ""
        return f"{cabeza} En este {sujeto}{inciso} {cuantas} con la misma palabra que la anterior{palabra}."
    if metrica == "longitud_media_frase":
        cabeza = "Frases muy cortas." if es_bajo else "Frases muy largas."
        cola = ", sin contar el diálogo" if sin_dialogo else ""
        return f"{cabeza} Este {sujeto} tiene de media {_num(valor, 1)} palabras por frase{cola}."
    if metrica == "variacion_frases":
        inciso = ", sin contar el diálogo," if sin_dialogo else ","
        if es_bajo:
            cabeza = "Frases de longitud muy uniforme."
            if d is None or not d.longitudes:
                return f"{cabeza} Las frases de este {sujeto} apenas varían de longitud."
            cuantas, a, b = _rango_central(d.longitudes)
            todas = cuantas == len(d.longitudes)
            quien = "todas sus frases" if todas else f"{_num(cuantas)} de sus {_num(len(d.longitudes))} frases"
            medida = _palabras(a) if a == b else f"entre {_num(a)} y {_num(b)} palabras"
            return f"{cabeza} En este {sujeto}{inciso} {quien} miden {medida}."
        cabeza = "Frases de longitud muy variada."
        if d is None or not d.longitudes:
            return f"{cabeza} Las frases de este {sujeto} varían mucho de longitud."
        return f"{cabeza} En este {sujeto}{inciso} sus frases van de {_palabras(d.min_palabras)} a {_palabras(d.max_palabras)}."
    # riqueza_lexica
    if es_bajo:
        return f"Vocabulario poco variado. Este {sujeto} repite mucho las mismas palabras."
    return f"Vocabulario muy variado. Este {sujeto} apenas repite palabras."


def direccion_ia(base: BaseReferencia, metrica: str) -> Literal["bajo", "alto", "ambos"]:
    """Lado de la métrica donde está la IA: el del control si hay control suficiente; si no, el fijo."""
    if (
        base.palabras((CAPA_CONTROL,)) >= PALABRAS_CONTROL_DIRECCION
        and len(base.fuentes_control()) >= FUENTES_CONTROL_DIRECCION
    ):
        control = base.mediana(metrica, CAPA_CONTROL)
        humana = base.mediana(metrica)
        q1, q3 = base.cuantil(metrica, 0.25), base.cuantil(metrica, 0.75)
        if control is not None and humana is not None and q1 is not None and q3 is not None:
            if abs(control - humana) >= DIFERENCIA_MINIMA_DIRECCION * (q3 - q1) and control != humana:
                return "bajo" if control < humana else "alto"
    return DIRECCIONES_FIJAS[metrica]


def _evidencia_metrica(m: MetricasParrafo, metrica: str, base: BaseReferencia) -> Evidencia | None:
    if m.detalle is not None and metrica not in m.detalle.medibles:
        return None  # pocas frases (o casi todo diálogo): la cifra no dice nada
    valor = m.valores[metrica]
    p = base.percentil(metrica, valor)
    if p is None:
        return None
    direccion = direccion_ia(base, metrica)
    # Cada lado cuenta los empates: «igual o menor» abajo, «igual o mayor» arriba.
    arriba = base.percentil_desde_arriba(metrica, valor)
    es_bajo = p <= UMBRAL_PERCENTIL and direccion in ("bajo", "ambos")
    es_alto = not es_bajo and arriba <= UMBRAL_PERCENTIL and direccion in ("alto", "ambos")
    if not (es_bajo or es_alto):
        return None
    por_capa = {c: base.percentil(metrica, valor, c) for c in CAPAS_HUMANAS}
    raro = p if es_bajo else arriba
    singular, plural = _COLAS[metrica][0 if es_bajo else 1]
    texto = f"{_descripcion(metrica, valor, es_bajo, m.detalle)} {_cola(raro, singular, plural)}"
    partes = [
        f"{NOMBRES_CAPA[c]} {_frecuencia_capa(pc if es_bajo else base.percentil_desde_arriba(metrica, valor, c))}"
        for c in CAPAS_HUMANAS
        if (pc := por_capa[c]) is not None
    ]
    if len(partes) > 1 and raro > 0:  # con una sola capa, o si no hay ninguno, el desglose solo repetiría la cifra
        texto += f" Por capas: {', '.join(partes)}."
    parecido = None
    raro_ia = (base.percentil if es_bajo else base.percentil_desde_arriba)(metrica, valor, CAPA_CONTROL)
    if raro_ia is not None:
        parecido = raro_ia >= MIN_RARO_IA and raro_ia >= FACTOR_PARECIDO_IA * raro
        if parecido:
            cuantos = "todos los" if raro_ia >= 100 else _frecuencia_capa(raro_ia)
            texto += f" En cambio, en los textos de IA de tu biblioteca, {cuantos} párrafos {plural}."
    return Evidencia(m.tramo, "metrica", metrica, valor, p, por_capa, None, None, parecido, texto)


def _evidencia_rasgo(
    rasgo: Rasgo, coincidencias: list[Coincidencia], palabras_texto: int, base: BaseReferencia
) -> Evidencia | None:
    frecuencia = base.frecuencia(rasgo.id)
    if frecuencia is None or not frecuencia[1] or not palabras_texto:
        return None
    apariciones, palabras_base = frecuencia
    n = len(coincidencias)
    casi_inexistente = (
        palabras_base >= PALABRAS_BASE_RASGO_UNICO
        and apariciones / palabras_base * 1_000_000 < RASGO_UNICO_POR_MILLON
    )
    if n < MIN_APARICIONES_RASGO and not casi_inexistente:
        return None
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
