"""Informe local de estilo del autor: muletillas propias e informe de línea.

Completamente separado de la detección de IA: nunca modifica el porcentaje de IA ni el veredicto del modo Juez.
Sirve únicamente como herramienta de corrección de estilo para el propio autor en el modo Corrector.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

_RE_PALABRA = re.compile(r"\b[a-záéíóúüñA-ZÁÉÍÓÚÜÑ]{2,}\b", re.UNICODE)
_RE_ADVERBIO_MENTE = re.compile(r"\b[a-záéíóúüñA-ZÁÉÍÓÚÜÑ]{3,}mente\b", re.UNICODE)

# Palabras funcionales que no son muletillas por sí solas
_STOPWORDS = frozenset({
    "a", "acá", "ahí", "al", "algo", "algún", "alguna", "algunas", "alguno", "algunos", "allá", "allí",
    "ante", "antes", "aquel", "aquella", "aquellas", "aquello", "aquellos", "aquí", "así", "aun", "aún",
    "aunque", "bajo", "bien", "cada", "casi", "como", "cómo", "con", "contra", "cual", "cuál", "cuales",
    "cuando", "cuándo", "cuanto", "cuánto", "de", "del", "desde", "donde", "dónde", "dos", "el", "él",
    "ella", "ellas", "ello", "ellos", "en", "entre", "era", "erais", "éramos", "eran", "eras", "eres",
    "es", "esa", "esas", "ese", "eso", "esos", "esta", "está", "estaba", "estaban", "estabas", "estado",
    "estamos", "están", "estar", "estas", "estás", "este", "esto", "estos", "estoy", "estuvo", "fue",
    "fueron", "fui", "ha", "había", "habían", "haber", "habrá", "hace", "hacen", "hacer", "hacía",
    "hacia", "han", "has", "hasta", "hay", "haya", "he", "hecho", "hemos", "hubo", "la", "las", "le",
    "les", "lo", "los", "más", "me", "mi", "mí", "mía", "mías", "mientras", "mío", "míos", "mis",
    "mismo", "misma", "mismos", "mismas", "mucho", "mucha", "muchos", "muchas", "muy", "nada", "nadie",
    "ni", "ningún", "ninguna", "ninguno", "no", "nos", "nosotras", "nosotros", "nuestra", "nuestras",
    "nuestro", "nuestros", "nunca", "o", "os", "otra", "otras", "otro", "otros", "para", "pero", "poco",
    "poca", "pocos", "pocas", "poder", "por", "porque", "puede", "pueden", "puedo", "pues", "que", "qué",
    "quien", "quién", "quienes", "sea", "sean", "se", "según", "ser", "será", "sería", "si", "sí",
    "sido", "siempre", "siendo", "sin", "sino", "sobre", "sois", "solo", "sólo", "somos", "son", "soy",
    "su", "sus", "suya", "suyas", "suyo", "suyos", "tal", "también", "tampoco", "tan", "tanto", "te",
    "tenía", "tenían", "tener", "tengo", "ti", "tiene", "tienen", "toda", "todas", "todo", "todos",
    "tras", "tu", "tú", "tus", "tuvo", "un", "una", "unas", "uno", "unos", "usted", "ustedes", "va",
    "vamos", "van", "vas", "voy", "y", "ya", "yo",
})

# Palabras acabadas en «-mente» que NO son adverbios
_NO_ADVERBIOS_MENTE = frozenset({
    "mente", "demente", "clemente", "inclemente", "vehemente", "semente", "simiente",
    "comente", "fomente", "aumente", "lamente", "cimente", "fermente", "pavimente",
    "alimente", "experimente", "implemente", "documente", "argumente", "fragmente",
    "segmente", "complemente", "suplemente", "reglamente", "fundamente", "instrumente",
    "ornamente", "atormente", "amedrente", "sedimente", "condimente", "pigmente",
})

# Giros y palabras de relleno frecuentes en borradores en español
_RELLENO_LISTA = (
    "en realidad", "de hecho", "en cierto modo", "por así decirlo", "de alguna manera",
    "en el fondo", "la verdad es que", "lo cierto es que", "un poco", "algo así",
    "realmente", "básicamente", "literalmente", "sinceramente", "honestamente",
    "prácticamente", "simplemente", "únicamente", "solamente", "obviamente",
    "evidentemente", "definitivamente", "absolutamente", "totalmente", "completamente",
    "exactamente", "ciertamente", "verdaderamente",
)
_RE_RELLENO = re.compile(
    r"\b(?:" + "|".join(re.escape(r) for r in _RELLENO_LISTA) + r")\b",
    re.IGNORECASE | re.UNICODE,
)

# Etiquetas de diálogo cargadas: verbo de habla + gerundio o adverbio en -mente
_VERBOS_HABLA = (
    "dijo", "respondió", "contestó", "preguntó", "murmuró", "susurró", "gritó", "exclamó",
    "añadió", "replicó", "afirmó", "aseguró", "confesó", "explicó", "comentó", "advirtió",
    "insistió", "admitió", "observó", "declaró", "repuso", "inquirió", "balbuceó", "espetó",
    "decía", "respondía", "contestaba", "preguntaba", "murmuraba", "susurraba",
)
_RE_ETIQUETA_DIALOGO = re.compile(
    r"\b(?:" + "|".join(_VERBOS_HABLA) + r")\s+"
    r"(?:(?:[a-záéíóúüñ]{2,14}\s+){0,2}?)"
    r"(?:[a-záéíóúüñ]{3,}mente|[a-záéíóúüñ]{3,}(?:ando|iendo|yendo))\b",
    re.IGNORECASE | re.UNICODE,
)

MAX_POSICIONES = 40
MAX_ITEMS = 15


def _muletillas(texto: str, total_palabras: int) -> tuple[list[dict], list[dict]]:
    """Detecta palabras de contenido y expresiones (2-3 palabras) repetidas por el autor."""
    tokens = [(m.group(0), m.group(0).casefold(), m.start(), m.end()) for m in _RE_PALABRA.finditer(texto)]
    if not tokens:
        return [], []

    # 1. Palabras sueltas (longitud >= 4, no stopword)
    pos_pal: dict[str, list[dict]] = defaultdict(list)
    for _orig, low, ini, fin in tokens:
        if len(low) >= 4 and low not in _STOPWORDS:
            pos_pal[low].append({"inicio": ini, "fin": fin})

    min_pal = 3 if total_palabras < 600 else 5
    palabras_rep = []
    for pal, posiciones in pos_pal.items():
        n = len(posiciones)
        por_mil = (n * 1000.0 / total_palabras) if total_palabras else 0.0
        if n >= min_pal and (total_palabras < 600 or por_mil >= 2.5):
            palabras_rep.append({
                "texto": pal,
                "veces": n,
                "por_mil": round(por_mil, 1),
                "posiciones": posiciones[:MAX_POSICIONES],
            })
    palabras_rep.sort(key=lambda x: (-x["veces"], x["texto"]))

    # 2. Expresiones de 2 y 3 palabras (bigramas y trigramas contiguos dentro de la misma frase)
    pos_expr: dict[str, list[dict]] = defaultdict(list)
    for tam in (2, 3):
        for i in range(len(tokens) - tam + 1):
            ventana = tokens[i:i + tam]
            # Comprobar que no hay salto de frase ni puntuación fuerte entre las palabras
            hueco = texto[ventana[0][2]:ventana[-1][3]]
            if any(sep in hueco for sep in ("\n", ".", "!", "?", ";", ":", "—", "«", "»", '"')):
                continue
            palabras_v = [t[1] for t in ventana]
            # Al menos una palabra con contenido (no solo "de la", "en el", etc.)
            if all(p in _STOPWORDS for p in palabras_v):
                continue
            # Evitar trigramas donde primera y última son stopwords vacías y no aportan
            if tam == 2 and palabras_v[0] in _STOPWORDS and len(palabras_v[1]) < 4:
                continue
            clave = " ".join(palabras_v)
            pos_expr[clave].append({"inicio": ventana[0][2], "fin": ventana[-1][3]})

    min_expr = 2 if total_palabras < 400 else 3
    expr_rep = []
    for expr, posiciones in pos_expr.items():
        n = len(posiciones)
        if n >= min_expr:
            expr_rep.append({
                "texto": expr,
                "veces": n,
                "por_mil": round((n * 1000.0 / total_palabras) if total_palabras else 0.0, 1),
                "posiciones": posiciones[:MAX_POSICIONES],
            })
    expr_rep.sort(key=lambda x: (-x["veces"], -len(x["texto"]), x["texto"]))

    # Evitar duplicar un bigrama que está totalmente contenido con el mismo recuento en un trigrama
    filtradas: list[dict] = []
    for item in expr_rep:
        if any(
            item["texto"] in ya["texto"] and ya["veces"] >= item["veces"]
            for ya in filtradas
        ):
            continue
        filtradas.append(item)
        if len(filtradas) >= MAX_ITEMS:
            break

    return palabras_rep[:MAX_ITEMS], filtradas


def _recoger_coincidencias(texto: str, patron: re.Pattern[str], excluir: frozenset[str] = frozenset()) -> dict:
    """Agrupa coincidencias de un patrón en un resumen + lista de posiciones."""
    conteo: Counter[str] = Counter()
    posiciones: list[dict] = []
    for m in patron.finditer(texto):
        forma = " ".join(m.group(0).split()).casefold()
        if forma in excluir:
            continue
        conteo[forma] += 1
        if len(posiciones) < MAX_POSICIONES * 2:
            posiciones.append({"inicio": m.start(), "fin": m.end(), "texto": m.group(0)})
    top = [{"texto": k, "veces": v} for k, v in conteo.most_common(MAX_ITEMS)]
    return {
        "total": sum(conteo.values()),
        "top": top,
        "posiciones": posiciones,
    }


def analizar_estilo_autor(texto: str) -> dict:
    """Analiza muletillas propias e informe de línea (adverbios en -mente, relleno y etiquetas de diálogo)."""
    palabras = len(_RE_PALABRA.findall(texto))
    palabras_rep, expresiones_rep = _muletillas(texto, palabras)
    adverbios = _recoger_coincidencias(texto, _RE_ADVERBIO_MENTE, _NO_ADVERBIOS_MENTE)
    relleno = _recoger_coincidencias(texto, _RE_RELLENO)
    etiquetas = _recoger_coincidencias(texto, _RE_ETIQUETA_DIALOGO)
    return {
        "palabras": palabras,
        "muletillas": {
            "palabras": palabras_rep,
            "expresiones": expresiones_rep,
        },
        "linea": {
            "adverbios_mente": {
                **adverbios,
                "por_mil": round((adverbios["total"] * 1000.0 / palabras) if palabras else 0.0, 1),
            },
            "relleno": {
                **relleno,
                "por_mil": round((relleno["total"] * 1000.0 / palabras) if palabras else 0.0, 1),
            },
            "etiquetas_dialogo": {
                **etiquetas,
                "por_mil": round((etiquetas["total"] * 1000.0 / palabras) if palabras else 0.0, 1),
            },
        },
    }
