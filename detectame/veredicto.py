"""Composición del veredicto: detector propio > Pangram > respaldo de Claude (spec §7.2 y §7.6)."""

from dataclasses import dataclass
from typing import Literal

from detectame.claude_lector import LecturaVerificada
from detectame.detector import Medicion, Prediccion
from detectame.formato import num, pct, redondear
from detectame.pangram_cliente import ResultadoPangram
from detectame.textos import contar_palabras

UMBRAL_ALTO = 0.70
UMBRAL_BAJO = 0.30

_CATEGORIA_PANGRAM = {"AI": "probablemente IA", "Human": "probablemente humano", "Mixed": "mixto"}

AVISO_RESPALDO = (
    "Sin detector entrenado ni Pangram: veredicto orientativo de Claude y métricas. "
    "La fiabilidad es claramente menor."
)

SIN_VEREDICTO = "sin veredicto"

FIABILIDAD_SIN_MEDIR = (
    "Sin medir: el detector propio aún no está entrenado, así que no se sabe "
    "cuántos párrafos escritos por personas confunde con IA."
)
FIABILIDAD_SIN_CIFRA = "Este detector todavía no tiene una medición de fiabilidad."

# Freno: por encima de estos límites, medidos al entrenar, el detector propio no da cifra (revisión 3, F2 y
# F12). «15 % de IA, ± 54 puntos» no le dice nada a nadie.
MARGEN_MAXIMO = 25.0  # puntos, para el tamaño del texto
FALSOS_POSITIVOS_MAXIMOS = 0.10  # párrafos humanos tomados por IA en la validación
NO_FIABLE = "Tu detector propio aún no es fiable, así que no da cifra: al ponerlo a prueba con tu biblioteca, {razones}."
AVISO_RESPALDO_NO_FIABLE = "Veredicto orientativo de Claude y métricas. La fiabilidad es claramente menor."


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
    pangram_parcial: bool = False  # la cifra de Pangram cubre solo parte de los bloques
    pangram_bloques: tuple[int, int] | None = None  # (analizados, totales) cuando es parcial
    # Margen de error en puntos (± sobre la cifra), medido al validar el detector propio para textos de
    # `margen_palabras` palabras. None: sin medir (Pangram, modelo antiguo o sin datos bastantes).
    margen: float | None = None
    margen_palabras: int | None = None
    # Por qué el detector propio no ha dado cifra aunque está entrenado (`motivo_no_fiable`).
    detector_no_fiable: str | None = None


def margen_para(medicion: Medicion | None, palabras: int | None) -> tuple[float | None, int | None]:
    """El margen medido para el tamaño más grande que no pasa de `palabras` (los textos largos tienen
    menos error que los cortos). Con un texto más corto que el menor tamaño medido, el de ese tamaño:
    es lo más cercano que se ha medido, y se dice para qué tamaño es."""
    lista = sorted(getattr(medicion, "margenes", None) or [], key=lambda par: par[0])
    if not lista:
        return None, None
    elegido = lista[0]
    for tamano, puntos in lista:
        if palabras is not None and tamano <= palabras:
            elegido = [tamano, puntos]
    return float(elegido[1]), int(elegido[0])


def motivo_no_fiable(medicion: Medicion | None, palabras: int | None) -> str | None:
    """Una frase para quien escribe si el detector no es fiable para un texto de este tamaño; None si lo es
    (o si no se sabe: sin medición no hay con qué frenarlo, y la fiabilidad ya dice «sin medir»)."""
    if medicion is None:
        return None
    razones = []
    fp = medicion.falsos_positivos_humanos
    if fp is not None and fp > FALSOS_POSITIVOS_MAXIMOS:
        razones.append(f"tomó por IA {_articulo(pct(100 * fp), 'el')} de los párrafos escritos por personas")
    margen, _ = margen_para(medicion, palabras)
    if margen is not None and margen > MARGEN_MAXIMO:
        razones.append(f"en 1 de cada 10 pruebas, su cifra se desvió más de {num(margen)} puntos")
    if not razones:
        return None
    return NO_FIABLE.format(razones=" y, ".join(razones) if len(razones) == 2 else razones[0])


def _entero(p: float) -> int:
    """Porcentaje entero tal y como se muestra (para que categoría y cifra no se contradigan)."""
    return int(redondear(100 * p, 0))


def _categoria(p: float) -> str:
    if _entero(p) >= 100 * UMBRAL_ALTO:
        return "probablemente IA"
    if _entero(p) <= 100 * UMBRAL_BAJO:
        return "probablemente humano"
    return "mixto"


def _media_ponderada(propio: list[Prediccion]) -> float:
    pesos = [contar_palabras(p.tramo.texto) for p in propio]
    total = sum(pesos)
    if total == 0:
        return sum(p.probabilidad_ia for p in propio) / len(propio)
    return sum(p.probabilidad_ia * w for p, w in zip(propio, pesos)) / total


def _articulo(texto: str, articulo: str) -> str:
    """«el 3 %», pero «menos del 0,1 %» sin artículo."""
    return texto if texto.startswith("menos") else f"{articulo} {texto}"


def _fiabilidad(medicion: Medicion | None) -> str | None:
    if medicion is None:
        return FIABILIDAD_SIN_MEDIR
    fp = medicion.falsos_positivos_humanos
    if fp is None:
        return FIABILIDAD_SIN_CIFRA
    frase = f"Este detector confunde {_articulo(pct(100 * fp), 'el')} de los párrafos humanos con IA"
    fpp = medicion.falsos_positivos_propios
    if fpp is not None:
        frase += f" ({_articulo(pct(100 * fpp), 'el')} de los tuyos)"
    return frase + "."


def _discrepancia(a: float, b: float, nombre_pangram: str = "Pangram") -> str | None:
    alto, bajo = 100 * UMBRAL_ALTO, 100 * UMBRAL_BAJO
    ea, eb = _entero(a), _entero(b)
    if (ea >= alto and eb <= bajo) or (ea <= bajo and eb >= alto):
        return (
            f"El detector propio da {_articulo(pct(100 * a), 'un')} de IA y {nombre_pangram} "
            f"{_articulo(pct(100 * b), 'un')}. No coinciden: mira las pruebas antes de fiarte de ninguno."
        )
    return None


def componer_veredicto(
    propio: list[Prediccion] | None,
    pangram: ResultadoPangram | None,
    lectura: LecturaVerificada,
    medicion: Medicion | None,
    nota_parcial: str | None = None,
    sin_claude: str | None = None,
    pangram_cobertura: tuple[int, int] | None = None,
    palabras: int | None = None,
    no_fiable: str | None = None,
) -> Veredicto:
    """`sin_claude`: aviso que sustituye al del respaldo cuando Claude no ha leído el texto
    (análisis rápido, o todas sus lecturas fallaron); entonces no se atribuye ninguna lectura a Claude.
    `pangram_cobertura`: (bloques analizados, bloques totales) cuando Pangram solo analizó una parte."""
    parcial = pangram is not None and pangram_cobertura is not None and pangram_cobertura[0] < pangram_cobertura[1]
    nombre_pangram = f"Pangram (sobre {pangram_cobertura[0]} de {pangram_cobertura[1]} bloques)" if parcial else "Pangram"
    aviso = None
    discrepancia = None
    segunda = None
    margen = margen_palabras = None
    if propio:
        fuente = "propio"
        porcentaje = _media_ponderada(propio)
        categoria = _categoria(porcentaje)
        margen, margen_palabras = margen_para(medicion, palabras)
        if pangram is not None:
            segunda = pangram.fraccion_ia
            discrepancia = _discrepancia(porcentaje, segunda, nombre_pangram)
    elif pangram is not None:
        fuente = "pangram"
        porcentaje = pangram.fraccion_ia
        categoria = _CATEGORIA_PANGRAM.get(pangram.prediccion, _categoria(porcentaje))
    else:
        fuente = "respaldo"
        porcentaje = None
        categoria = SIN_VEREDICTO if sin_claude else lectura.lectura_global
        aviso = sin_claude or (f"{no_fiable} {AVISO_RESPALDO_NO_FIABLE}" if no_fiable else AVISO_RESPALDO)
    if no_fiable and fuente == "pangram":
        aviso = no_fiable
    if nota_parcial:
        nota = nota_parcial if nota_parcial.rstrip()[-1:] in ".…!?" else f"{nota_parcial}."
        aviso = f"{aviso} {nota}" if aviso else nota
    return Veredicto(
        fuente=fuente,
        porcentaje_ia=porcentaje,
        categoria=categoria,
        aviso=aviso,
        discrepancia=discrepancia,
        lectura_claude="" if sin_claude else lectura.lectura_global,
        segunda_opinion=segunda,
        fiabilidad=_fiabilidad(medicion),
        pangram_parcial=parcial,
        pangram_bloques=pangram_cobertura if parcial else None,
        margen=margen,
        margen_palabras=margen_palabras,
        detector_no_fiable=no_fiable,
    )
