"""Envoltorio del SDK de Pangram: segunda opinión opcional sobre un texto."""

import bisect
import logging
import re
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from typing import TYPE_CHECKING

from detectame.formato import num, pct
from detectame.normalizacion import normalizar_con_indices

if TYPE_CHECKING:  # el SDK de Pangram (y requests) solo se importan al llamarlo
    from pangram import PangramText

UMBRAL_HUMANO_MAXIMO = 0.30
UMBRAL_IA_MINIMO = 0.70
PROPORCION_IA_MINIMA = 0.80

log = logging.getLogger(__name__)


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


SIN_COMPONENTE = (
    "No se ha podido cargar el componente de Pangram: puede que la instalación esté incompleta "
    "(el resto del análisis no lo necesita)"
)


def cargar_sdk():
    """Importa el SDK de Pangram y requests; si la instalación no los trae, PangramNoDisponible."""
    try:
        import pangram
        import requests
    except ImportError as error:
        raise PangramNoDisponible(SIN_COMPONENTE) from error
    return pangram, requests


def _normalizar(original: str) -> tuple[str, list[int]]:
    """Aplica al original las normalizaciones habituales de Pangram, anotando de dónde sale cada carácter."""
    return normalizar_con_indices(original)


_TOKEN = re.compile(r"\w+|[^\w\s]")
_UMBRAL_SM = 200


def _unicos(toks: list[str], ini: int, fin: int, k: int) -> dict[object, int]:
    if fin - ini < k:
        return {}
    vistos: dict[object, int] = {}
    if k == 1:
        for i in range(ini, fin):
            clave = toks[i]
            vistos[clave] = -1 if clave in vistos else i
    else:
        for i in range(ini, fin - k + 1):
            clave = tuple(toks[i : i + k])
            vistos[clave] = -1 if clave in vistos else i
    return {c: i for c, i in vistos.items() if i >= 0}


def _lis(pares: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Subsecuencia creciente más larga en `j` para pares `(i, j)` ordenados por `i`."""
    if not pares:
        return []
    colas: list[int] = []
    indices: list[int] = []
    previo = [-1] * len(pares)
    for idx, (_, j) in enumerate(pares):
        pos = bisect.bisect_left(colas, j)
        if pos == len(colas):
            colas.append(j)
            indices.append(idx)
        else:
            colas[pos] = j
            indices[pos] = idx
        if pos > 0:
            previo[idx] = indices[pos - 1]
    res: list[tuple[int, int]] = []
    k = indices[-1]
    while k != -1:
        res.append(pares[k])
        k = previo[k]
    res.reverse()
    return res


def _alinear_rango(
    toks_a: list[str],
    toks_b: list[str],
    a0: int,
    a1: int,
    b0: int,
    b1: int,
    salida: list[tuple[int, int, int]],
) -> None:
    p = 0
    while a0 + p < a1 and b0 + p < b1 and toks_a[a0 + p] == toks_b[b0 + p]:
        p += 1
    if p:
        salida.append((a0, b0, p))
        a0 += p
        b0 += p

    s = 0
    while a0 < a1 - s and b0 < b1 - s and toks_a[a1 - 1 - s] == toks_b[b1 - 1 - s]:
        s += 1
    sufijo = (a1 - s, b1 - s, s) if s else None
    a1 -= s
    b1 -= s

    if a0 < a1 and b0 < b1:
        if (a1 - a0 <= _UMBRAL_SM and b1 - b0 <= _UMBRAL_SM) or min(a1 - a0, b1 - b0) <= 8:
            for x, y, tam in SequenceMatcher(None, toks_a[a0:a1], toks_b[b0:b1], autojunk=False).get_matching_blocks():
                if tam:
                    salida.append((a0 + x, b0 + y, tam))
        else:
            anclas: list[tuple[int, int]] = []
            k_usado = 1
            for k in (1, 5, 3, 8):
                ua = _unicos(toks_a, a0, a1, k)
                if not ua:
                    continue
                ub = _unicos(toks_b, b0, b1, k)
                pares = [(i, ub[clave]) for clave, i in ua.items() if clave in ub]
                if pares:
                    anclas = _lis(pares)
                    k_usado = k
                    break
            if not anclas:
                for x, y, tam in SequenceMatcher(None, toks_a[a0:a1], toks_b[b0:b1], autojunk=False).get_matching_blocks():
                    if tam:
                        salida.append((a0 + x, b0 + y, tam))
            else:
                bloques_ancla: list[tuple[int, int, int]] = []
                cur_a, cur_b = a0, b0
                for i, j in anclas:
                    if i < cur_a or j < cur_b:
                        if bloques_ancla:
                            bi, bj, bt = bloques_ancla[-1]
                            if i - bi == j - bj and i + k_usado > bi + bt:
                                nt = i + k_usado - bi
                                bloques_ancla[-1] = (bi, bj, nt)
                                cur_a, cur_b = bi + nt, bj + nt
                        continue
                    ia, jb = i, j
                    while ia > cur_a and jb > cur_b and toks_a[ia - 1] == toks_b[jb - 1]:
                        ia -= 1
                        jb -= 1
                    ea, eb = i + k_usado, j + k_usado
                    while ea < a1 and eb < b1 and toks_a[ea] == toks_b[eb]:
                        ea += 1
                        eb += 1
                    bloques_ancla.append((ia, jb, ea - ia))
                    cur_a, cur_b = ea, eb

                pa, pb = a0, b0
                for bi, bj, bt in bloques_ancla:
                    if bi > pa and bj > pb:
                        _alinear_rango(toks_a, toks_b, pa, bi, pb, bj, salida)
                    salida.append((bi, bj, bt))
                    pa, pb = bi + bt, bj + bt
                if a1 > pa and b1 > pb:
                    _alinear_rango(toks_a, toks_b, pa, a1, pb, b1, salida)

    if sufijo:
        salida.append(sufijo)


def _alinear(a: str, b: str) -> list[tuple[int, int, int]]:
    """Bloques coincidentes (i, j, tamaño) en caracteres, alineando por anclas únicas y SequenceMatcher en los huecos."""
    ta = [(m.group(), m.start()) for m in _TOKEN.finditer(a)]
    tb = [(m.group(), m.start()) for m in _TOKEN.finditer(b)]
    toks_a = [t for t, _ in ta]
    toks_b = [t for t, _ in tb]
    pares_tok: list[tuple[int, int, int]] = []
    _alinear_rango(toks_a, toks_b, 0, len(toks_a), 0, len(toks_b), pares_tok)
    bloques = []
    for x, y, tam in pares_tok:
        for k in range(tam):
            texto, i = ta[x + k]
            bloques.append((i, tb[y + k][1], len(texto)))
    return bloques


def recolocar(original: str, devuelto: str, ventanas: list[VentanaPangram]) -> list[VentanaPangram]:
    """Traslada las ventanas, medidas sobre el texto que devuelve Pangram (normalizado), al texto original.

    Primero aplica al original las normalizaciones conocidas (comillas, espacios y saltos repetidos) con un
    mapa de índices; lo que aún difiera se alinea por palabras con SequenceMatcher. Cada extremo se lleva al carácter coincidente más cercano
    hacia dentro de la ventana, de modo que el tramo resultante nunca incluye texto vecino ajeno.
    """
    if original == devuelto or not ventanas:
        return [replace(v) for v in ventanas]
    n, m = len(devuelto), len(original)
    # siguiente[i]: posición en el original del primer carácter coincidente con índice devuelto >= i.
    # anterior[i]: posición en el original (+1) del último carácter coincidente con índice devuelto < i.
    normalizado, origen = _normalizar(original)
    if normalizado == devuelto:
        bloques = [(0, 0, n)]
    else:
        bloques = _alinear(devuelto, normalizado)
    siguiente = [m] * (n + 1)
    anterior = [0] * (n + 1)
    emparejado = [False] * n
    for a, b, tam in bloques:
        for k in range(tam):
            emparejado[a + k] = True
            siguiente[a + k] = origen[b + k]
            anterior[a + k + 1] = origen[b + k] + 1
    for i in range(n - 1, -1, -1):
        if not emparejado[i]:
            siguiente[i] = siguiente[i + 1]
    for i in range(1, n + 1):
        if not emparejado[i - 1]:
            anterior[i] = anterior[i - 1]
    resultado = []
    for v in ventanas:
        ini = min(max(v.inicio, 0), n)
        fin = min(max(v.fin, 0), n)
        a, b = siguiente[ini], anterior[fin]
        if b < a:
            b = a
        while a < b and original[a].isspace():
            a += 1
        while b > a and original[b - 1].isspace():
            b -= 1
        resultado.append(replace(v, inicio=a, fin=b))
    return resultado


CLAVE_PANGRAM_INVALIDA = "La clave de Pangram no es válida: revísala en Ajustes"
_CODIGO = re.compile(r"\[(\d{3})\]")


def motivo_pangram(error: Exception, requests=None) -> str:
    """Por qué falló Pangram, en español y sin el texto en bruto de su API (que va al registro)."""
    codigo = getattr(error, "status_code", None)
    if codigo is None and (m := _CODIGO.search(str(error))):
        codigo = int(m.group(1))
    if codigo in (401, 403):
        return CLAVE_PANGRAM_INVALIDA
    if codigo == 402:
        return "Pangram no está disponible: la cuenta no tiene saldo"
    if codigo == 429:
        return "Pangram no está disponible: se ha alcanzado el límite de uso"
    if isinstance(error, (TimeoutError, ConnectionError)) or (
        requests is not None and isinstance(error, requests.RequestException)
    ):
        return "Pangram no está disponible: no hay conexión"
    if codigo is not None:
        return f"Pangram no está disponible: ha respondido con un error {codigo}"
    return "Pangram no está disponible: su respuesta no es la esperada (los detalles quedan en el archivo detectame.log)"


def analizar_con_pangram(texto: str, cliente: "PangramText") -> ResultadoPangram:
    pangram, requests = cargar_sdk()
    PangramRequestError = pangram.PangramRequestError

    try:
        r = cliente.predict(texto, model="default")
    except (PangramRequestError, ValueError, TimeoutError, ConnectionError, requests.RequestException) as error:
        log.warning("Pangram no ha podido analizar un bloque: %s", error)
        raise PangramNoDisponible(motivo_pangram(error, requests)) from error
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
    ventanas = recolocar(texto, r["text"], ventanas)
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
