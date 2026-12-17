"""Tests del humanizador con control de calidad (spec §7.8)."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from detectame.analisis import Dependencias
from detectame.claude_lector import LecturaFallida
from detectame.comparador import Evidencia
from detectame.config import Ajustes
from detectame.detector import Prediccion
from detectame.humanizador import (
    AVISO_SIN_ALTERNATIVAS,
    Alternativa,
    ResultadoHumanizar,
    _en_contexto,
    cargar_diccionario,
    juzgar_sentido,
    pasa_cifras,
    pasa_trampas,
    proponer,
)
from detectame.metricas import cargar_rasgos
from detectame.referencia import BaseReferencia
from detectame.textos import Tramo
from tests.test_comparador import _libro

RASGOS = cargar_rasgos()
AJUSTES = Ajustes(clave_anthropic="x", clave_pangram=None, modelo="claude-opus-5-5", palabras_bloque=3000)

PARRAFO_PREVIO = "Marta cerró la persiana del salón y dejó las llaves sobre la mesa de madera."
FRAGMENTO_ORIGINAL = (
    "El viento soplaba fuerte por la calle estrecha mientras la lluvia mojaba los cristales. "
    "El agua bajaba deprisa por la acera vacía hasta el borde del parque."
)
PARRAFO_SIGUIENTE = "Al cabo de un rato volvió el silencio y solo se oyó el reloj del pasillo."
TEXTO = f"{PARRAFO_PREVIO}\n\n{FRAGMENTO_ORIGINAL}\n\n{PARRAFO_SIGUIENTE}"


def tramo_sospechoso() -> Tramo:
    ini = TEXTO.index(FRAGMENTO_ORIGINAL)
    return Tramo(ini, ini + len(FRAGMENTO_ORIGINAL), FRAGMENTO_ORIGINAL)


class _ClaudeHumanizadorFalso:
    """Simula las dos llamadas a Claude: redactor de alternativas y juez independiente."""

    def __init__(self, alternativas: list[str], juez: dict[str, bool] | None = None):
        self.alternativas = alternativas
        self.juez = {
            "significado": True,
            "espanol_natural": True,
            "sin_rebuscadas": True,
            "registro_y_humor": True,
        }
        if juez:
            self.juez.update(juez)
        self.llamadas = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.llamadas.append(kwargs)
        contenido = kwargs["messages"][0]["content"]
        if "<original>" in contenido and "<alternativa>" in contenido:
            cuerpo = self.juez
        else:
            cuerpo = {"alternativas": self.alternativas}
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=json.dumps(cuerpo, ensure_ascii=False))],
        )


class _DetectorMejora:
    """Devuelve `prob_inicial` sobre el original y `prob_inicial - mejora` sobre cualquier alternativa."""

    def __init__(self, original: str, prob_inicial: float = 0.85, mejora: float = 0.50, por_texto: dict[str, float] | None = None):
        self.original = original
        self.prob_inicial = prob_inicial
        self.mejora = mejora
        self.por_texto = por_texto or {}

    def predecir(self, metricas, coincidencias, rasgos):
        salida = []
        for m in metricas:
            if m.tramo.texto == self.original:
                p = self.prob_inicial
            elif m.tramo.texto in self.por_texto:
                p = self.por_texto[m.tramo.texto]
            else:
                p = max(0.01, self.prob_inicial - self.mejora)
            salida.append(Prediccion(m.tramo, p, [], f"{round(100 * p)} % IA."))
        return salida


@pytest.fixture
def deps_falsas_detector(tmp_path):
    base = BaseReferencia(tmp_path / "datos" / "base.sqlite")

    def construir(alternativas: list[str], mejora: float = 0.5, juez: dict[str, bool] | None = None, por_texto: dict[str, float] | None = None):
        claude = _ClaudeHumanizadorFalso(alternativas, juez=juez)
        detector = _DetectorMejora(FRAGMENTO_ORIGINAL, prob_inicial=0.85, mejora=mejora, por_texto=por_texto)
        return Dependencias(pangram=None, claude=claude, ajustes=AJUSTES, base=base, rasgos=RASGOS, detector=detector)

    return construir


@pytest.fixture
def cliente_espia():
    cliente = MagicMock()
    cuerpo = json.dumps({
        "significado": True,
        "espanol_natural": True,
        "sin_rebuscadas": True,
        "registro_y_humor": True,
    })
    cliente.beta.messages.create.return_value = SimpleNamespace(
        stop_reason="end_turn",
        content=[SimpleNamespace(type="text", text=cuerpo)],
    )
    return cliente


# --- Filtro de trampas -------------------------------------------------------------------

def test_trampas_palabra_inventada():
    ok, motivo = pasa_trampas("Era un día esplendoroficante.", "Era un día espléndido.", {"era", "un", "día", "espléndido"})
    assert not ok and "diccionario" in motivo


def test_trampas_respeta_nombres_y_palabras_del_original():
    dic = {"llegó", "tarde"}
    assert pasa_trampas("Antonio llegó tarde.", "Antonio llegó tarde otra vez.", dic)[0]


def test_trampas_respeta_nombre_propio_en_medio_de_frase():
    dic = {"viajó", "a", "ayer"}
    assert pasa_trampas("Ayer viajó a Albacete.", "Ayer viajó lejos.", dic)[0]
    # Pero una palabra inventada al inicio de frase NO pasa como nombre propio
    assert not pasa_trampas("Zorropatín viajó ayer.", "Ayer viajó lejos.", dic)[0]


def test_trampas_homoglifos_y_signos():
    assert not pasa_trampas("Hоla", "Hola", {"hola"})[0]          # 'о' cirílica
    assert not pasa_trampas("¿Vienes", "¿Vienes?", {"vienes"})[0]
    assert not pasa_trampas("Hola\u200bmundo", "Hola mundo", {"hola", "mundo"})[0]  # zero-width space
    assert not pasa_trampas("«Cita sin cerrar", "Cita", {"cita", "sin", "cerrar"})[0]
    assert not pasa_trampas("¡Qué susto", "¡Qué susto!", {"qué", "susto"})[0]
    assert not pasa_trampas("Texto (sin cerrar", "Texto", {"texto", "sin", "cerrar"})[0]


def test_cargar_diccionario_real():
    dic = cargar_diccionario()
    assert len(dic) > 500_000
    assert "casa" in dic and "espléndido" in dic
    assert "esplendoroficante" not in dic


# --- Filtro de cifras --------------------------------------------------------------------

def test_filtro_cifras_descarta_si_no_mejora(deps_falsas_detector):
    alt = (
        "El viento corría fuerte por la calle estrecha mientras la lluvia empapaba los cristales. "
        "El agua bajaba deprisa por la acera vacía hasta el parque."
    )
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=[alt], mejora=0.05))
    assert r.alternativas == [] and r.descartadas["cifras"] == 1
    assert r.aviso == AVISO_SIN_ALTERNATIVAS


def test_filtro_cifras_descarta_si_introduce_rasgo(deps_falsas_detector):
    alt = (
        "En definitiva, cabe destacar que el viento soplaba fuerte por la calle estrecha. "
        "El agua bajaba deprisa por la acera vacía hasta el borde del parque."
    )
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=[alt], mejora=0.5))
    assert r.alternativas == [] and r.descartadas["cifras"] == 1


def test_filtro_cifras_descarta_variacion_longitud_excesiva(deps_falsas_detector):
    deps = deps_falsas_detector(alternativas=[], mejora=0.5)
    ok, _, _ = pasa_cifras("Llovía mucho.", FRAGMENTO_ORIGINAL, "", "", deps)
    assert not ok


def test_filtro_cifras_sin_detector_entrenado(tmp_path):
    base = BaseReferencia(tmp_path / "datos" / "base.sqlite")
    deps = Dependencias(pangram=None, claude=None, ajustes=AJUSTES, base=base, rasgos=RASGOS, detector=None)
    alt = (
        "Soplaba viento recio por la calle estrecha. La lluvia golpeaba los cristales "
        "y el agua corría deprisa por la acera hasta el borde del parque."
    )
    evidencia_orig = Evidencia(
        tramo=tramo_sospechoso(),
        tipo="metrica",
        clave="variacion_frases",
        valor=0.05,
        percentil=0.5,
        percentil_por_capa={},
        frecuencia_texto=None,
        frecuencia_base=None,
        parecido_control=True,
        texto="Variación de la longitud de las frases: 0,05.",
    )
    ok, prob, resumen = pasa_cifras(alt, FRAGMENTO_ORIGINAL, "", "", deps, evidencias_original=[evidencia_orig])
    assert ok and prob is None
    assert "sin probabilidad: detector no entrenado" in resumen


# --- Filtro de sentido y orquestación ----------------------------------------------------

def test_filtro_sentido_descarta(deps_falsas_detector):
    alt = (
        "Soplaba el viento fuerte por la calle estrecha. La lluvia mojaba los cristales "
        "mientras el agua bajaba deprisa por la acera vacía hasta el parque."
    )
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=[alt], mejora=0.5, juez={"significado": False}))
    assert r.alternativas == [] and r.descartadas["sentido"] == 1


def test_como_mucho_tres_y_con_cifras(deps_falsas_detector):
    alts = [
        "Soplaba fuerte el viento por la calle estrecha. La lluvia mojaba los cristales y el agua bajaba deprisa por la acera hasta el parque.",
        "El viento pegaba fuerte en la calle estrecha. Mientras la lluvia mojaba los cristales, el agua corría deprisa por la acera hasta el borde del parque.",
        "Hacía viento fuerte en la calle estrecha. Llovía sobre los cristales y el agua bajaba deprisa por la acera vacía hacia el borde del parque.",
        "Corría el viento por la calle estrecha y la lluvia mojaba los cristales. El agua bajaba deprisa por la acera hasta el parque.",
    ]
    por_texto = {alts[0]: 0.30, alts[1]: 0.15, alts[2]: 0.40, alts[3]: 0.22}
    r = proponer(tramo_sospechoso(), TEXTO, [], deps_falsas_detector(alternativas=alts, mejora=0.5, por_texto=por_texto))
    assert len(r.alternativas) == 3
    assert all("% de IA" in a.resumen_cifras for a in r.alternativas)
    # Ordenadas por menor prob_despues
    assert [a.prob_despues for a in r.alternativas] == [0.15, 0.22, 0.30]
    assert r.aviso is None


def test_proponer_sin_detector_avisa(tmp_path):
    base = BaseReferencia(tmp_path / "datos" / "base.sqlite")
    alt = (
        "Soplaba fuerte el viento por la calle estrecha. La lluvia mojaba los cristales "
        "y el agua bajaba deprisa por la acera vacía hasta el parque."
    )
    claude = _ClaudeHumanizadorFalso([alt])
    deps = Dependencias(pangram=None, claude=claude, ajustes=AJUSTES, base=base, rasgos=RASGOS, detector=None)
    r = proponer(tramo_sospechoso(), TEXTO, [], deps)
    assert len(r.alternativas) == 1
    assert "sin probabilidad: detector no entrenado" in r.alternativas[0].resumen_cifras
    assert r.aviso is not None and "sin detector propio entrenado" in r.aviso.lower()


def test_juez_es_llamada_independiente(cliente_espia):
    veredicto = juzgar_sentido("orig", "alt", cliente_espia, "claude-opus-5-5")
    kw = cliente_espia.beta.messages.create.call_args.kwargs
    assert "Humanizar" not in kw["system"]
    assert "detector" not in kw["system"].lower()
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["fallbacks"] == "default"
    assert "thinking" not in kw
    assert veredicto == {
        "significado": True,
        "espanol_natural": True,
        "sin_rebuscadas": True,
        "registro_y_humor": True,
    }


def test_resumen_cifras_menos_del_0_1_sin_agramaticalidad(deps_falsas_detector):
    alt = (
        "Soplaba fuerte el viento por la calle estrecha. La lluvia mojaba los cristales "
        "y el agua bajaba deprisa por la acera vacía hasta el parque."
    )
    deps = deps_falsas_detector(alternativas=[alt], por_texto={alt: 0.0003})
    ok, prob, resumen = pasa_cifras(alt, FRAGMENTO_ORIGINAL, "", "", deps, prob_antes=0.84)
    assert ok and prob == 0.0003
    assert "del 84 % a menos del 0,1 % de IA" in resumen
    assert "al menos" not in resumen
    # También si el punto de partida fuera < 0,1 %
    ok2, _, motivo2 = pasa_cifras(alt, FRAGMENTO_ORIGINAL, "", "", deps, prob_antes=0.0003)
    assert not ok2
    assert "de menos del 0,1 % a menos del 0,1 % de IA" in motivo2
    assert "del menos" not in motivo2


def test_redactor_recibe_contexto_inmediato_del_parrafo(deps_falsas_detector):
    mitad = "mientras la lluvia mojaba los cristales."
    ini = TEXTO.index(mitad)
    tramo = Tramo(ini, ini + len(mitad), mitad)
    deps = deps_falsas_detector(alternativas=["mientras caía lluvia sobre el cristal."])
    proponer(tramo, TEXTO, [], deps)
    prompt_redactor = deps.claude.llamadas[0]["messages"][0]["content"]
    assert "<contexto_anterior>" in prompt_redactor
    assert "El viento soplaba fuerte por la calle estrecha" in prompt_redactor
    assert PARRAFO_PREVIO in prompt_redactor
    assert "<contexto_siguiente>" in prompt_redactor
    assert "El agua bajaba deprisa por la acera vacía" in prompt_redactor
    assert PARRAFO_SIGUIENTE in prompt_redactor


def test_filtro_cifras_sin_detector_con_base_real(tmp_path):
    base = BaseReferencia(tmp_path / "datos" / "grande.sqlite")
    _libro(base, "clasicos", 120_000)
    _libro(base, "moderna", 100_000)
    deps = Dependencias(pangram=None, claude=None, ajustes=AJUSTES, base=base, rasgos=RASGOS, detector=None)

    # Frases completamente uniformes (variacion_frases = 0.0 -> percentil <= 1 en base grande)
    orig = (
        "El perro corre por el prado verde hoy. "
        "El gato mira desde la tapia alta allá. "
        "La niña canta bajo el árbol seco aquí. "
        "El niño salta sobre la piedra lisa ahí."
    )
    alt_uniforme = (
        "La perra corre por el campo verde hoy. "
        "La gata mira desde la pared alta allá. "
        "La chica canta bajo el pino seco aquí. "
        "El chico salta sobre la losa lisa ahí."
    )
    alt_variada = (
        "Llovió. El perro cruzó corriendo el prado verde y húmedo de la loma mientras el gato observaba "
        "inmóvil desde la tapia alta de ladrillo. Luego la niña cantó despacio bajo el árbol y su hermano saltó."
    )
    ok_mala, _, _ = pasa_cifras(alt_uniforme, orig, "", "", deps)
    ok_buena, prob_buena, resumen_buena = pasa_cifras(alt_variada, orig, "", "", deps)
    assert not ok_mala
    assert ok_buena and prob_buena is None
    assert "sin probabilidad: detector no entrenado" in resumen_buena


def test_en_contexto_signos_apertura_y_cierre():
    texto, ini = _en_contexto("Dijo «", "hola mundo", "».")
    assert texto == "Dijo «hola mundo»."
    assert texto[ini:ini + len("hola mundo")] == "hola mundo"

    texto2, ini2 = _en_contexto("¿", "Vienes hoy", "?")
    assert texto2 == "¿Vienes hoy?"
    assert ini2 == 1

    texto3, ini3 = _en_contexto("Antes.", "Centro", "Después.")
    assert texto3 == "Antes. Centro Después."
    assert texto3[ini3:ini3 + len("Centro")] == "Centro"


def test_trampas_homoglifos_latinos_griego_y_nfd():
    dic = {"hola", "casa", "día", "árbol"}
    assert not pasa_trampas("d\u0131a", "día", dic)[0]            # dotless-i (ı)
    assert not pasa_trampas("c\uff41sa", "casa", dic)[0]          # fullwidth 'ａ'
    assert not pasa_trampas("h\u03bfla", "hola", dic)[0]          # omicron griega 'ο'
    assert not pasa_trampas("a\u0301rbol", "árbol", dic)[0]       # NFD marca combinante
    # Pero una letra extranjera ya presente en el original se respeta
    assert pasa_trampas("Llegó François.", "Vino François.", {"llegó"})[0]


def test_tolerancia_ieee754_mejora_exacta(deps_falsas_detector):
    alt = (
        "Soplaba fuerte el viento por la calle estrecha. La lluvia mojaba los cristales "
        "y el agua bajaba deprisa por la acera vacía hasta el parque."
    )
    deps = deps_falsas_detector(alternativas=[alt], por_texto={alt: 0.55})
    # En IEEE 754, 0.70 - 0.55 == 0.1499999999999999 < 0.15
    ok, prob, _ = pasa_cifras(alt, FRAGMENTO_ORIGINAL, "", "", deps, prob_antes=0.70)
    assert ok and prob == 0.55


def test_rasgo_cruzando_borde_del_contexto(deps_falsas_detector):
    orig = "mencionar la escena entera con calma y sin ruido alguno."
    alt = "destacar la escena entera con calma y sin ruido alguno."
    deps = deps_falsas_detector(alternativas=[alt], mejora=0.5)
    # "Cabe " + "destacar ..." forma el rasgo `cabe_destacar` cruzando el borde
    ok, _, _ = pasa_cifras(alt, orig, "Cabe ", "", deps, prob_antes=0.85)
    assert not ok


def test_deduplicacion_y_descarte_de_original(deps_falsas_detector):
    alt = (
        "Soplaba fuerte el viento por la calle estrecha. La lluvia mojaba los cristales "
        "y el agua bajaba deprisa por la acera vacía hasta el parque."
    )
    r = proponer(
        tramo_sospechoso(),
        TEXTO,
        [],
        deps_falsas_detector(alternativas=[FRAGMENTO_ORIGINAL, alt, alt], mejora=0.5),
    )
    assert len(r.alternativas) == 1
    assert r.alternativas[0].texto == alt


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_stop_reason_refusal_y_max_tokens(stop_reason, tmp_path):
    cliente = MagicMock()
    cliente.beta.messages.create.return_value = SimpleNamespace(stop_reason=stop_reason, content=[])
    with pytest.raises(LecturaFallida):
        juzgar_sentido("orig", "alt", cliente, "claude-opus-5-5")

    base = BaseReferencia(tmp_path / "datos" / "stop.sqlite")
    deps = Dependencias(pangram=None, claude=cliente, ajustes=AJUSTES, base=base, rasgos=RASGOS, detector=None)
    with pytest.raises(LecturaFallida):
        proponer(tramo_sospechoso(), TEXTO, [], deps)
