"""Envoltorio del SDK de Pangram: segunda opinión opcional sobre un texto."""

from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher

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


_COMILLAS = {c: '"' for c in "«»“”„‟"} | {c: "'" for c in "‘’‚‛"}


def _normalizar(original: str) -> tuple[str, list[int]]:
    """Aplica al original las normalizaciones habituales de Pangram, anotando de dónde sale cada carácter."""
    salida: list[str] = []
    origen: list[int] = []
    previo = ""
    for i, c in enumerate(original):
        c = _COMILLAS.get(c, c)
        if c in " \n" and previo == c:
            continue  # los espacios y saltos de línea repetidos se colapsan
        salida.append(c)
        origen.append(i)
        previo = c
    return "".join(salida), origen


_ANCLA = 8  # caracteres que deben coincidir para dar por recuperado el alineamiento
_DESVIO_MAXIMO = 300  # mayor desfase que se busca antes de recurrir a SequenceMatcher


def _alinear(a: str, b: str) -> list[tuple[int, int, int]]:
    """Bloques coincidentes (i, j, tamaño) entre dos textos casi idénticos, en tiempo lineal.

    Recorre ambos a la vez y, ante una diferencia, busca el menor desfase (sustitución, borrado o inserción)
    tras el cual vuelven a coincidir ANCLA caracteres. Si no lo encuentra, delega el resto en SequenceMatcher.
    """
    n, m = len(a), len(b)
    bloques: list[tuple[int, int, int]] = []
    i = j = 0
    while i < n and j < m:
        k = 0
        while i + k < n and j + k < m and a[i + k] == b[j + k]:
            k += 1
        if k:
            bloques.append((i, j, k))
            i, j = i + k, j + k
            continue
        for d in range(1, _DESVIO_MAXIMO + 1):
            hallado = next(
                (
                    (ii, jj)
                    for ii, jj in ((i + d, j + d), (i + d, j), (i, j + d))
                    if ii < n and jj < m and a[ii:ii + _ANCLA] == b[jj:jj + _ANCLA]
                    and len(a[ii:ii + _ANCLA]) == len(b[jj:jj + _ANCLA])
                ),
                None,
            )
            if hallado:
                i, j = hallado
                break
        else:
            for x, y, tam in SequenceMatcher(None, a[i:], b[j:], autojunk=False).get_matching_blocks():
                if tam:
                    bloques.append((i + x, j + y, tam))
            return bloques
    return bloques


def recolocar(original: str, devuelto: str, ventanas: list[VentanaPangram]) -> list[VentanaPangram]:
    """Traslada las ventanas, medidas sobre el texto que devuelve Pangram (normalizado), al texto original.

    Primero aplica al original las normalizaciones conocidas (comillas, espacios y saltos repetidos) con un
    mapa de índices; lo que aún difiera se alinea con _alinear. Cada extremo se lleva al carácter coincidente más cercano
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
