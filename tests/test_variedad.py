"""La variedad del español del autor llega a Claude: lectura, propuestas de reescritura y juez de sentido."""

from detectame.analisis import Dependencias
from detectame.claude_lector import construir_system, leer_con_claude
from detectame.config import Ajustes
from detectame.humanizador import _system_juez, _system_redactor, juzgar_sentido, proponer
from detectame.metricas import cargar_rasgos
from tests.test_claude_lector import cliente_falso
from tests.test_humanizador import TEXTO, _ClaudeHumanizadorFalso, tramo_sospechoso

RASGOS = cargar_rasgos()


def test_por_defecto_es_espanol_de_espana():
    assert "español de España" in construir_system(RASGOS)
    assert "español de España" in _system_redactor(RASGOS)
    assert "español de España" in _system_juez()
    assert Ajustes("x", None, "m", 3000).variedad == "es"


def test_lector_conoce_la_variedad_y_no_la_castiga():
    s = construir_system(RASGOS, "rioplatense")
    assert "rioplatense" in s and "voseo" in s
    assert "España" not in s
    assert "no son señales de IA" in s


def test_redactor_y_juez_respetan_la_variedad():
    r = _system_redactor(RASGOS, "mx")
    j = _system_juez("mx")
    assert "español de México" in r and "España" not in r
    assert "español de México natural" in j and "España" not in j


def test_la_variedad_llega_en_las_llamadas():
    cliente = cliente_falso()
    leer_con_claude("Un texto.", [], [], "corrector", RASGOS, cliente, "m", variedad="cl")
    system = cliente.beta.messages.create.call_args.kwargs["system"][0]["text"]
    assert "español de Chile" in system

    alt = (
        "Soplaba fuerte el viento por la calle estrecha. La lluvia mojaba los cristales "
        "y el agua bajaba deprisa por la acera vacía hasta el parque."
    )
    claude = _ClaudeHumanizadorFalso([alt])
    ajustes = Ajustes("x", None, "claude-opus-5-5", 3000, variedad="caribe")
    deps = Dependencias(pangram=None, claude=claude, ajustes=ajustes, base=None, rasgos=RASGOS, detector=None)
    proponer(tramo_sospechoso(), TEXTO, [], deps)
    sistemas = [ll["system"] for ll in claude.llamadas]
    assert all("español del Caribe" in s for s in sistemas) and len(sistemas) >= 2


def test_juez_de_sentido_con_variedad():
    cliente = _ClaudeHumanizadorFalso([])
    juzgar_sentido("orig", "alt", cliente, "m", variedad="neutro")
    assert "español general" in cliente.llamadas[0]["system"]
