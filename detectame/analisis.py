"""Orquestación de un análisis: trocea el texto, analiza cada bloque y recompone el resultado
sobre el texto completo (spec §7.1, §7.6 y §7.7).

Por bloque, en el hilo principal (la base SQLite no se comparte entre hilos): métricas, rasgos,
comparación con la base y detector propio. En el nivel «completo», además y en paralelo (hasta
4 bloques a la vez): Pangram, Claude y la verificación de sus citas. Todas las posiciones se
calculan sobre el bloque y se desplazan al final al texto completo.
"""

import logging
import threading
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from detectame.claude_lector import HallazgoVerificado, LecturaFallida, LecturaVerificada, leer_con_claude, verificar
from detectame.comparador import Evidencia, comparar
from detectame.config import Ajustes
from detectame.detector import Detector, Prediccion
from detectame.formato import num
from detectame.metricas import Coincidencia, MetricasParrafo, Rasgo, buscar_rasgos, calcular_metricas
from detectame.pangram_cliente import PangramNoDisponible, ResultadoPangram, VentanaPangram, analizar_con_pangram
from detectame.referencia import BaseReferencia
from detectame.textos import Tramo, contar_palabras, detectar_capitulos, encontrar_encabezados, trocear
from detectame.veredicto import Veredicto, componer_veredicto, motivo_no_fiable

if TYPE_CHECKING:  # el SDK de Anthropic tarda segundos en importarse: solo se carga al usar Claude
    import anthropic

log = logging.getLogger(__name__)

PALABRAS_MINIMAS = 80
PALABRAS_AVISO_CORTO = 300  # por debajo, el margen ni siquiera se ha podido medir (el menor es de 500)
AVISO_TEXTO_CORTO = (
    "Texto corto ({palabras} palabras): con menos de {minimo} palabras, las cifras de este análisis dicen poco. "
    "Tómalas como una pista, no como una conclusión."
)
PALABRAS_INICIO_BLOQUE = 6
MOTIVO_INTERNO = "error interno del programa (los detalles quedan en el archivo detectame.log)"
AVISO_BLOQUE_CLAUDE = (
    "El bloque {n} de {total}, que empieza por «{inicio}…», no lo ha podido leer Claude: {motivo}. "
    "De ese bloque se ven las cifras, sin las explicaciones de Claude."
)
AVISO_BLOQUE_PANGRAM = (
    "El bloque {n} de {total}, que empieza por «{inicio}…», no lo ha podido leer Pangram: {motivo}. "
    "La cifra de Pangram sale de los demás bloques."
)
HILOS = 4
TOKENS_POR_PALABRA = 1.6
TOKENS_SALIDA_POR_BLOQUE = 1500
# Dólares por millón de tokens (entrada, salida), tarifa estándar de la API de Anthropic.
PRECIOS_USD_POR_MTOK = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
EUR_POR_USD = 0.92  # cambio aproximado, fijo
AVISO_PRESUPUESTO = "Coste aproximado: depende del texto, del tipo de cambio y de la tarifa de tu plan."
AVISO_RAPIDO = "Análisis rápido sin detector entrenado: solo hay cifras de comparación."
AVISO_RAPIDO_NO_FIABLE = "Análisis rápido: solo hay cifras de comparación."
AVISO_SIN_LECTURAS_NO_FIABLE = "Sin Pangram, y Claude no pudo leer ningún bloque: solo hay cifras de comparación."
AVISO_SIN_LECTURAS = "Sin detector entrenado ni Pangram, y Claude no pudo leer ningún bloque: solo hay cifras de comparación."
AVISO_REENTRENO = "La base ha crecido más de un 10 % desde el último entrenamiento: conviene reentrenar el detector."
CLAVE_ANTHROPIC_INVALIDA = "La clave de Anthropic no es válida: revísala en Ajustes."
TITULO_SIN_CAPITULOS = "Texto completo"
TITULO_INICIO = "Inicio"


class ClaveInvalida(Exception):
    """Claude rechaza la clave (401/403): no tiene sentido seguir bloque a bloque."""

    def __init__(self, mensaje: str = CLAVE_ANTHROPIC_INVALIDA):
        super().__init__(mensaje)


class TextoCorto(ValueError):
    """El texto no llega al mínimo de palabras para juzgarlo."""


def comprobar_longitud(texto: str) -> int:
    """Palabras del texto; `TextoCorto` si no llega al mínimo."""
    palabras = contar_palabras(texto)
    if palabras < PALABRAS_MINIMAS:
        raise TextoCorto(f"Texto demasiado corto para juzgarlo con fundamento (mínimo {PALABRAS_MINIMAS} palabras).")
    return palabras


@dataclass
class Presupuesto:
    palabras: int
    bloques: int
    usa_pangram: bool
    coste_claude_estimado_eur: float
    aviso: str = AVISO_PRESUPUESTO


@dataclass
class ResumenCapitulo:
    tramo: Tramo
    titulo: str
    porcentaje_ia: float | None
    hallazgos: int


@dataclass
class BloqueFallido:
    """Un bloque que Claude o Pangram no pudo leer: el resto del análisis sigue adelante sin él."""

    bloque: int  # desde 1
    inicio: int  # posiciones en el texto completo
    fin: int
    servicio: Literal["Claude", "Pangram"]
    motivo: str


@dataclass
class Informe:
    modo: str
    texto: str
    palabras: int
    veredicto: Veredicto
    ventanas: list[VentanaPangram]
    hallazgos: list[HallazgoVerificado]
    evidencias: list[Evidencia]
    metricas: list[MetricasParrafo]
    avisos: list[str]
    fecha: str
    predicciones: list[Prediccion] = field(default_factory=list)
    capitulos: list[ResumenCapitulo] = field(default_factory=list)
    nivel: Literal["rapido", "completo"] = "completo"
    bloques_fallidos: list[BloqueFallido] = field(default_factory=list)

    def a_dict(self) -> dict:
        """Diccionario de tipos básicos, listo para `json.dumps`."""
        return asdict(self)


@dataclass
class Dependencias:
    pangram: object | None  # PangramText
    claude: "anthropic.Anthropic | None"
    ajustes: Ajustes
    base: BaseReferencia
    rasgos: list[Rasgo]
    detector: Detector | None = None


@dataclass
class _Bloque:
    """Resultado de un bloque, con posiciones relativas al bloque hasta `_desplazar`."""

    numero: int  # desde 1
    tramo: Tramo
    palabras: int
    metricas: list[MetricasParrafo]
    coincidencias: list[Coincidencia]
    evidencias: list[Evidencia]
    avisos_base: list[str]
    predicciones: list[Prediccion] = field(default_factory=list)
    pangram: ResultadoPangram | None = None
    pangram_error: str | None = None
    lectura: LecturaVerificada | None = None
    aviso_claude: str | None = None
    aviso_pangram: str | None = None  # un fallo de Pangram solo en este bloque (no «sin saldo»)
    fallidos: list[BloqueFallido] = field(default_factory=list)


# --- Presupuesto ---------------------------------------------------------------------------


def presupuestar(texto: str, ajustes: Ajustes, nivel: Literal["rapido", "completo"] = "completo") -> Presupuesto:
    palabras = contar_palabras(texto)
    bloques = len(trocear(texto, ajustes.palabras_bloque))
    if nivel == "rapido":
        return Presupuesto(palabras, bloques, False, 0.0)
    entrada, salida = PRECIOS_USD_POR_MTOK.get(ajustes.modelo, PRECIOS_USD_POR_MTOK["claude-opus-5-5"])
    usd = (palabras * TOKENS_POR_PALABRA * entrada + bloques * TOKENS_SALIDA_POR_BLOQUE * salida) / 1e6
    return Presupuesto(palabras, bloques, ajustes.clave_pangram is not None, usd * EUR_POR_USD)


# --- Etapas por bloque -----------------------------------------------------------------------


def _local(numero: int, tramo: Tramo, deps: Dependencias) -> _Bloque:
    metricas = calcular_metricas(tramo.texto)
    coincidencias = buscar_rasgos(tramo.texto, deps.rasgos)
    palabras = contar_palabras(tramo.texto)
    evidencias, avisos = comparar(metricas, coincidencias, deps.rasgos, palabras, deps.base)
    bloque = _Bloque(numero, tramo, palabras, metricas, coincidencias, evidencias, avisos)
    if deps.detector is not None:
        bloque.predicciones = deps.detector.predecir(metricas, coincidencias, deps.rasgos)
    return bloque


def es_error_de_clave(error: Exception) -> bool:
    """Claude ha rechazado la clave (401 o 403)."""
    if not _de_modulo(error, "anthropic"):
        return False
    import anthropic  # ya está cargado: el error viene de él

    return isinstance(error, anthropic.APIStatusError) and error.status_code in (401, 403)


def _motivo_api(error: Exception) -> str:
    import anthropic  # ya está cargado: el error viene de él

    if es_error_de_clave(error):
        return "la clave de Anthropic no es válida: revísala en Ajustes"
    if isinstance(error, anthropic.APIConnectionError):
        return "no hay conexión con Claude"
    if isinstance(error, anthropic.RateLimitError):
        return "se ha alcanzado el límite de uso de Claude"
    if isinstance(error, anthropic.APIStatusError) and error.status_code == 529:
        return "Claude está saturado en este momento: prueba dentro de unos minutos"
    if isinstance(error, anthropic.APIStatusError):
        return f"la API de Claude ha respondido con un error {error.status_code}"
    return "error de la API de Claude"


def _de_modulo(error: Exception, *modulos: str) -> bool:
    return any(type(error).__module__.split(".")[0] == m for m in modulos)


def motivo_claude(error: Exception) -> str:
    """Por qué falló Claude, en español y sin texto interno (en inglés, o con trozos del libro)."""
    if isinstance(error, LecturaFallida):
        return str(error)
    if isinstance(error, ImportError):
        return "no se ha podido cargar el componente de Claude: puede que la instalación esté incompleta"
    if _de_modulo(error, "anthropic"):
        return _motivo_api(error)
    if isinstance(error, (TimeoutError, ConnectionError)) or _de_modulo(error, "httpx", "httpcore"):
        return "no hay conexión con Claude"
    return MOTIVO_INTERNO


def _inicio(texto: str) -> str:
    return " ".join(texto.split()[:PALABRAS_INICIO_BLOQUE]).rstrip(".,;:")


def _remoto(
    bloque: _Bloque, modo: str, deps: Dependencias, sin_pangram: threading.Event, total: int = 0,
    clave_mala: threading.Event | None = None,
) -> _Bloque:
    """Pangram y Claude para un bloque. Nunca lanza: un fallo deja el bloque marcado y el resto sigue.
    Si Claude rechaza la clave, se marca `clave_mala` y los bloques que quedan ya no llaman a nadie."""
    if clave_mala is not None and clave_mala.is_set():
        return bloque
    texto = bloque.tramo.texto
    datos = {"n": bloque.numero, "total": total or bloque.numero, "inicio": _inicio(texto)}

    def fallo(servicio: str, motivo: str) -> None:
        bloque.fallidos.append(BloqueFallido(bloque.numero, bloque.tramo.inicio, bloque.tramo.fin, servicio, motivo))

    if deps.pangram is not None and not sin_pangram.is_set():
        try:
            bloque.pangram = analizar_con_pangram(texto, deps.pangram)
        except PangramNoDisponible as error:
            # Sin saldo, sin red o clave errónea: se deja de llamar a Pangram; si analizó algún bloque,
            # la nota «Pangram analizó N de M bloques» ya lo cuenta.
            sin_pangram.set()
            bloque.pangram_error = str(error)
        except Exception:
            log.exception("Respuesta de Pangram no prevista en el bloque %s", bloque.numero)
            motivo = "su respuesta no tiene el formato esperado"
            bloque.aviso_pangram = AVISO_BLOQUE_PANGRAM.format(**datos, motivo=motivo)
            fallo("Pangram", motivo)
    ventanas = bloque.pangram.ventanas if bloque.pangram else []
    contexto = [{"fragmento": texto[v.inicio:v.fin], "puntuacion": v.puntuacion} for v in ventanas]
    try:
        lectura = leer_con_claude(
            texto, bloque.evidencias, contexto, modo, deps.rasgos, deps.claude, deps.ajustes.modelo,
            variedad=deps.ajustes.variedad,
        )
        bloque.lectura = verificar(
            texto, lectura, {r.id for r in deps.rasgos}, bloque.evidencias, modo,
            ventanas=[Tramo(v.inicio, v.fin, texto[v.inicio:v.fin]) for v in ventanas],
        )
    except Exception as error:
        if clave_mala is not None and es_error_de_clave(error):
            log.warning("Claude ha rechazado la clave en el bloque %s: se corta el análisis", bloque.numero)
            clave_mala.set()
            return bloque
        motivo = motivo_claude(error)
        if motivo == MOTIVO_INTERNO:
            log.exception("Fallo no previsto al leer con Claude el bloque %s", bloque.numero)
        else:
            log.warning("Claude no ha podido leer el bloque %s: %s", bloque.numero, motivo)
        bloque.lectura = None
        bloque.aviso_claude = AVISO_BLOQUE_CLAUDE.format(**datos, motivo=motivo)
        fallo("Claude", motivo)
    return bloque


# --- Desplazamiento al texto completo -----------------------------------------------------


def _mover(t: Tramo, d: int) -> Tramo:
    return Tramo(t.inicio + d, t.fin + d, t.texto)


def _desplazar(b: _Bloque) -> None:
    d = b.tramo.inicio
    b.metricas = [replace(m, tramo=_mover(m.tramo, d)) for m in b.metricas]
    b.predicciones = [replace(p, tramo=_mover(p.tramo, d)) for p in b.predicciones]
    movidas = {id(e): replace(e, tramo=_mover(e.tramo, d)) for e in b.evidencias}
    b.evidencias = list(movidas.values())
    if b.pangram is not None:
        b.pangram = replace(b.pangram, ventanas=[replace(v, inicio=v.inicio + d, fin=v.fin + d) for v in b.pangram.ventanas])
    if b.lectura is not None:
        b.lectura.hallazgos = [
            replace(h, tramo=_mover(h.tramo, d), evidencias=[movidas.get(id(e)) or replace(e, tramo=_mover(e.tramo, d)) for e in h.evidencias])
            for h in b.lectura.hallazgos
        ]


# --- Composición ---------------------------------------------------------------------------


def _media_ponderada(pares: list[tuple[float, int]]) -> float | None:
    total = sum(w for _, w in pares)
    if not pares:
        return None
    if total == 0:
        return sum(v for v, _ in pares) / len(pares)
    return sum(v * w for v, w in pares) / total


def _pangram_global(bloques: list[_Bloque]) -> tuple[ResultadoPangram | None, str | None, tuple[int, int] | None]:
    """Resultado conjunto sobre los bloques que Pangram analizó, con la nota y la cobertura si no fueron todos."""
    hechos = [b for b in bloques if b.pangram is not None]
    if not hechos:
        return None, None, None
    parcial = len(hechos) < len(bloques)
    nota = f"Pangram analizó {len(hechos)} de {len(bloques)} bloques" if parcial else None
    cobertura = (len(hechos), len(bloques)) if parcial else None
    if len(hechos) == 1 and not parcial:
        return hechos[0].pangram, None, None

    def media(campo: str) -> float:
        return _media_ponderada([(getattr(b.pangram, campo), b.palabras) for b in hechos])

    # Sin `prediccion` conjunta: el veredicto clasifica por la cifra ponderada.
    return ResultadoPangram(media("fraccion_ia"), media("fraccion_asistida"), media("fraccion_humana"), ""), nota, cobertura


def _lectura_global(bloques: list[_Bloque]) -> LecturaVerificada | None:
    leidos = [b for b in bloques if b.lectura is not None]
    if not leidos:
        return None
    pesos: Counter[str] = Counter()
    for b in leidos:
        pesos[b.lectura.lectura_global] += b.palabras
    return LecturaVerificada(
        lectura_global=pesos.most_common(1)[0][0],  # en empate, la que aparece antes en el texto
        resumen=next((b.lectura.resumen for b in leidos if b.lectura.resumen), ""),
        hallazgos=[h for b in leidos for h in b.lectura.hallazgos],
        descartados=sum(b.lectura.descartados for b in leidos),
    )


def _capitulos(texto: str, predicciones: list[Prediccion], hallazgos: list[HallazgoVerificado]) -> list[ResumenCapitulo]:
    titulos = {e.inicio: e.texto for e in encontrar_encabezados(texto)}
    capitulos = detectar_capitulos(texto)
    resumen = []
    for cap in capitulos:
        if len(capitulos) == 1 and cap.inicio not in titulos:
            titulo = TITULO_SIN_CAPITULOS
        else:
            titulo = titulos.get(cap.inicio, TITULO_INICIO)
        # Cada grupo pesa por las palabras que caen dentro del capítulo.
        dentro = [(p.probabilidad_ia, contar_palabras(texto[max(p.tramo.inicio, cap.inicio):min(p.tramo.fin, cap.fin)]))
                  for p in predicciones if p.tramo.inicio < cap.fin and cap.inicio < p.tramo.fin]
        n = sum(1 for h in hallazgos if cap.inicio <= h.tramo.inicio < cap.fin)
        resumen.append(ResumenCapitulo(cap, titulo, _media_ponderada(dentro), n))
    return resumen


def _sin_repetir(avisos: list[str]) -> list[str]:
    return list(dict.fromkeys(a for a in avisos if a))


# --- Punto de entrada ----------------------------------------------------------------------


def analizar(
    texto: str,
    modo: Literal["corrector", "juez"],
    deps: Dependencias,
    nivel: Literal["rapido", "completo"] = "completo",
    progreso: Callable[[int, int], None] | None = None,
) -> Informe:
    palabras = comprobar_longitud(texto)
    tramos = trocear(texto, deps.ajustes.palabras_bloque)
    total = len(tramos)
    avisar = progreso or (lambda hechos, total: None)

    bloques = []
    for n, tramo in enumerate(tramos, start=1):
        bloques.append(_local(n, tramo, deps))
        if nivel == "rapido":
            avisar(n, total)
    if nivel == "completo":
        sin_pangram = threading.Event()
        clave_mala = threading.Event()
        with ThreadPoolExecutor(max_workers=HILOS) as hilos:
            futuros = [hilos.submit(_remoto, b, modo, deps, sin_pangram, total, clave_mala) for b in bloques]
            for hechos, _ in enumerate(as_completed(futuros), start=1):
                avisar(hechos, total)
        if clave_mala.is_set():
            raise ClaveInvalida()
        bloques = [f.result() for f in futuros]  # orden del texto, acaben como acaben
    for b in bloques:
        _desplazar(b)

    predicciones = [p for b in bloques for p in b.predicciones]
    no_fiable = motivo_no_fiable(deps.detector.medicion, palabras) if deps.detector is not None else None
    if no_fiable:  # sin cifra del detector: ni la del texto, ni la de los capítulos, ni la de cada fragmento
        predicciones = []
    pangram, nota_parcial, cobertura = _pangram_global(bloques)
    lectura = _lectura_global(bloques)
    avisos = []
    if palabras < PALABRAS_AVISO_CORTO:
        avisos.append(AVISO_TEXTO_CORTO.format(palabras=num(palabras), minimo=num(PALABRAS_AVISO_CORTO)))
    avisos += [a for b in bloques for a in b.avisos_base]
    if pangram is None:  # el error de Pangram solo se avisa si no analizó ningún bloque
        avisos += [b.pangram_error for b in bloques]
    avisos += [b.aviso_pangram for b in bloques]
    avisos += [b.aviso_claude for b in bloques]
    if deps.detector is not None and deps.detector.necesita_reentreno(deps.base):
        avisos.append(AVISO_REENTRENO)
    sin_claude = None
    if lectura is None:
        if nivel == "rapido":
            sin_claude = AVISO_RAPIDO_NO_FIABLE if no_fiable else AVISO_RAPIDO
        else:
            sin_claude = AVISO_SIN_LECTURAS_NO_FIABLE if no_fiable else AVISO_SIN_LECTURAS
        lectura = LecturaVerificada(lectura_global="mixto", resumen="", hallazgos=[], descartados=0)
    veredicto = componer_veredicto(
        predicciones or None, pangram, lectura, deps.detector.medicion if deps.detector else None, nota_parcial,
        sin_claude=sin_claude, pangram_cobertura=cobertura, palabras=palabras, no_fiable=no_fiable,
    )
    return Informe(
        modo=modo,
        texto=texto,
        palabras=palabras,
        veredicto=veredicto,
        ventanas=[v for b in bloques if b.pangram for v in b.pangram.ventanas],
        hallazgos=lectura.hallazgos,
        evidencias=[e for b in bloques for e in b.evidencias],
        metricas=[m for b in bloques for m in b.metricas],
        avisos=_sin_repetir(avisos),
        fecha=datetime.now().isoformat(timespec="seconds"),
        predicciones=predicciones,
        capitulos=_capitulos(texto, predicciones, lectura.hallazgos),
        nivel=nivel,
        bloques_fallidos=[f for b in bloques for f in b.fallidos],
    )
