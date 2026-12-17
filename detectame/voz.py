"""Perfil de voz del autor y selección de muestras reales de su capa «propia» (spec §7.8)."""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from detectame.metricas import cargar_rasgos
from detectame.referencia import BaseReferencia, Libro
from detectame.textos import contar_palabras, dividir_en_frases, dividir_en_parrafos, leer_archivo

MIN_PALABRAS_MUESTRA = 40
TOP_INICIOS = 10
_RAYAS = ("—", "–")
_PALABRA = re.compile(r"[a-záéíóúüñ]+")
_PRIMERA_PALABRA = re.compile(r"[^\W\d_]+")

# Palabras funcionales muy comunes en español que no aportan similitud temática.
_VACIAS = frozenset({
    "a", "acá", "ahí", "al", "algo", "algún", "alguna", "algunas", "alguno", "algunos", "allá", "allí",
    "ante", "antes", "aquel", "aquella", "aquellas", "aquello", "aquellos", "aquí", "así", "aun", "aún",
    "aunque", "bajo", "bien", "cada", "casi", "como", "cómo", "con", "contra", "cual", "cuál", "cuales",
    "cuáles", "cuando", "cuándo", "cuya", "cuyas", "cuyo", "cuyos", "de", "del", "desde", "donde", "dónde",
    "e", "el", "él", "ella", "ellas", "ello", "ellos", "en", "entre", "era", "eran", "eres", "es", "esa",
    "esas", "ese", "eso", "esos", "esta", "está", "estaba", "estaban", "están", "estar", "estas", "este",
    "esto", "estos", "fue", "fueron", "ha", "haber", "había", "habían", "hace", "hacia", "han", "hasta",
    "hay", "la", "las", "le", "les", "lo", "los", "más", "me", "menos", "mi", "mí", "mientras", "mis",
    "misma", "mismas", "mismo", "mismos", "mucha", "muchas", "mucho", "muchos", "muy", "nada", "ni",
    "ningún", "ninguna", "ningunas", "ninguno", "ningunos", "no", "nos", "nosotras", "nosotros", "nuestra",
    "nuestras", "nuestro", "nuestros", "o", "os", "otra", "otras", "otro", "otros", "para", "pero", "poca",
    "pocas", "poco", "pocos", "por", "porque", "pues", "que", "qué", "quien", "quién", "quienes", "quiénes",
    "se", "sea", "según", "ser", "si", "sí", "sido", "siempre", "sin", "sino", "sobre", "solo", "sólo",
    "somos", "son", "soy", "su", "sus", "tal", "también", "tampoco", "tan", "tanta", "tantas", "tanto",
    "tantos", "te", "ti", "tiene", "tienen", "toda", "todas", "todavía", "todo", "todos", "tras", "tu",
    "tú", "tus", "u", "un", "una", "unas", "uno", "unos", "vosotras", "vosotros", "vuestra", "vuestras",
    "vuestro", "vuestros", "y", "ya", "yo",
})


@dataclass
class PerfilVoz:
    longitudes_frase: list[int]
    inicios_frecuentes: list[str]
    rasgos_por_10000: dict[str, float]
    rasgos_nunca: list[str]
    proporcion_dialogo: float
    palabras: int


def _leer_libro(libro: Libro) -> str | None:
    ruta = Path(libro.ruta)
    if not ruta.is_file():
        return None
    try:
        return leer_archivo(ruta.name, ruta.read_bytes())
    except (ValueError, OSError):
        return None


def _vocabulario(texto: str) -> set[str]:
    return {w for w in _PALABRA.findall(texto.lower()) if len(w) > 1 and w not in _VACIAS}


def _jaccard(a: set[str], b: set[str]) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def perfil_de_voz(base: BaseReferencia) -> PerfilVoz | None:
    """Estadísticas de la capa «propia». Devuelve `None` si no hay libros propios en la base."""
    propios = [lb for lb in base.libros() if lb.capa == "propia"]
    if not propios:
        return None

    longitudes: list[int] = []
    inicios: Counter[str] = Counter()
    total_parrafos = 0
    dialogos = 0

    for lb in propios:
        texto = _leer_libro(lb)
        if not texto:
            continue
        for parrafo in dividir_en_parrafos(texto):
            total_parrafos += 1
            if parrafo.texto.startswith(_RAYAS):
                dialogos += 1
            if m := _PRIMERA_PALABRA.search(parrafo.texto):
                inicios[m.group().lower()] += 1
            for frase in dividir_en_frases(parrafo.texto):
                if (n := contar_palabras(frase.texto)) > 0:
                    longitudes.append(n)

    inicios_frecuentes = [w for w, _ in sorted(inicios.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_INICIOS]]
    proporcion_dialogo = dialogos / total_parrafos if total_parrafos else 0.0

    rasgos_por_10000: dict[str, float] = {}
    rasgos_nunca: list[str] = []
    for rasgo in cargar_rasgos():
        frec = base.frecuencia(rasgo.id, "propia")
        if frec is None:
            continue
        apariciones, palabras_capa = frec
        rasgos_por_10000[rasgo.id] = (apariciones / palabras_capa * 10_000) if palabras_capa else 0.0
        if apariciones == 0 and rasgo.patrones:
            rasgos_nunca.append(rasgo.id)

    return PerfilVoz(
        longitudes_frase=longitudes,
        inicios_frecuentes=inicios_frecuentes,
        rasgos_por_10000=rasgos_por_10000,
        rasgos_nunca=rasgos_nunca,
        proporcion_dialogo=proporcion_dialogo,
        palabras=base.palabras(("propia",)),
    )


def muestras_propias(base: BaseReferencia, fragmento: str, n: int = 3) -> list[str]:
    """Devuelve hasta `n` párrafos (≥ 40 palabras) de la capa «propia» más cercanos por Jaccard."""
    if n <= 0:
        return []
    propios = [lb for lb in base.libros() if lb.capa == "propia"]
    if not propios:
        return []

    objetivo = _vocabulario(fragmento)
    candidatos: list[tuple[float, int, str]] = []
    vistos: set[str] = set()
    indice = 0
    for lb in propios:
        texto = _leer_libro(lb)
        if not texto:
            continue
        for parrafo in dividir_en_parrafos(texto):
            if contar_palabras(parrafo.texto) < MIN_PALABRAS_MUESTRA:
                continue
            if parrafo.texto in vistos:
                continue
            vistos.add(parrafo.texto)
            sim = _jaccard(objetivo, _vocabulario(parrafo.texto))
            candidatos.append((sim, indice, parrafo.texto))
            indice += 1

    candidatos.sort(key=lambda item: (-item[0], item[1]))
    return [texto for _, _, texto in candidatos[:n]]
