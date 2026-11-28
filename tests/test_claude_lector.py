from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from detectame.claude_lector import (
    Hallazgo,
    LecturaClaude,
    LecturaFallida,
    esquema_json,
    leer_con_claude,
    verificar,
)
from detectame.comparador import Evidencia
from detectame.metricas import cargar_rasgos
from detectame.normalizacion import normalizar_con_indices
from detectame.textos import Tramo

LECTURA_JSON_VALIDA = (
    '{"lectura_global": "mixto", "resumen": "Nada raro.", "hallazgos": '
    '[{"cita": "texto", "rasgos": [], "explicacion": "Hola.", "sugerencia": null, "intensidad": 1}]}'
)


def hallazgo(cita, rasgos=("no_solo_sino",), explicacion="Suena a plantilla.", sugerencia="Prueba con algo más corto.", intensidad=2):
    return Hallazgo(cita=cita, rasgos=list(rasgos), explicacion=explicacion, sugerencia=sugerencia, intensidad=intensidad)


def lectura(hallazgos, resumen="Resumen."):
    return LecturaClaude(lectura_global="mixto", resumen=resumen, hallazgos=hallazgos)


def evidencia(tramo, texto_cifras="Solo el 2 % de los párrafos humanos."):
    return Evidencia(tramo, "metrica", "variacion_frases", 0.1, 2.0, {}, None, None, None, texto_cifras)


def cliente_falso(stop_reason="end_turn", texto=LECTURA_JSON_VALIDA, bloques=None):
    contenido = bloques if bloques is not None else [SimpleNamespace(type="text", text=texto)]
    respuesta = SimpleNamespace(stop_reason=stop_reason, content=contenido)
    cliente = MagicMock()
    cliente.beta.messages.create.return_value = respuesta
    return cliente


# --- verificar ---

def test_cita_inexistente_se_descarta():
    v = verificar("Otro texto distinto.", lectura([hallazgo("esto no está")]), {"no_solo_sino"}, [])
    assert v.hallazgos == [] and v.descartados == 1


def test_cita_con_comillas_distintas_se_encuentra():
    texto = "Le dijo «no vuelvas» y cerró la puerta."
    [h] = verificar(texto, lectura([hallazgo('dijo "no vuelvas"')]), {"no_solo_sino"}, []).hallazgos
    assert texto[h.tramo.inicio:h.tramo.fin] == "dijo «no vuelvas»" and h.tramo.texto == "dijo «no vuelvas»"


def test_cita_con_rayas_y_espacio_no_separable():
    texto = "Entró —despacio— y se sentó."
    [h] = verificar(texto, lectura([hallazgo("Entró -despacio- y se sentó")]), {"no_solo_sino"}, []).hallazgos
    assert texto[h.tramo.inicio:h.tramo.fin] == "Entró —despacio— y se sentó"


def test_cita_repetida_toma_la_primera_no_usada():
    texto = "Hola mundo. Hola mundo."
    v = verificar(texto, lectura([hallazgo("Hola mundo"), hallazgo("Hola mundo")]), {"no_solo_sino"}, [])
    assert [h.tramo.inicio for h in v.hallazgos] == [0, 12]


def test_rasgo_desconocido_marca_opinion():
    [h] = verificar("Hola mundo.", lectura([hallazgo("Hola", rasgos=["inventado"])]), {"no_solo_sino"}, []).hallazgos
    assert h.opinion_del_modelo and h.rasgos == []


def test_rasgo_conocido_no_es_opinion():
    [h] = verificar("Hola mundo.", lectura([hallazgo("Hola")]), {"no_solo_sino"}, []).hallazgos
    assert not h.opinion_del_modelo and h.rasgos == ["no_solo_sino"]


def test_evidencias_se_adjuntan_por_solapamiento():
    texto = "Primera frase. Segunda frase."
    ev = evidencia(Tramo(0, 14, "Primera frase."))
    ajena = evidencia(Tramo(15, 29, "Segunda frase."))
    [h] = verificar(texto, lectura([hallazgo("Primera")]), set(), [ev, ajena]).hallazgos
    assert h.evidencias == [ev]


def test_cifra_inventada_en_la_explicacion_se_quita():
    texto = "Primera frase."
    ev = evidencia(Tramo(0, 14, texto))
    h0 = hallazgo("Primera", explicacion="Solo el 7 % de los párrafos humanos es así.")
    [h] = verificar(texto, lectura([h0]), set(), [ev]).hallazgos
    assert "7 %" not in h.explicacion and h.explicacion == ""


def test_cifra_de_la_evidencia_se_conserva_y_solo_cae_la_frase_mala():
    texto = "Primera frase."
    ev = evidencia(Tramo(0, 14, texto), texto_cifras="Solo el 2 % de los párrafos y 90.000 palabras.")
    expl = "Es raro: solo el 2 % lo hace. Y el 7 % también. Cierra con 90.000 palabras. Suena a plantilla."
    [h] = verificar(texto, lectura([hallazgo("Primera", explicacion=expl)]), set(), [ev]).hallazgos
    assert h.explicacion == "Es raro: solo el 2 % lo hace. Cierra con 90.000 palabras. Suena a plantilla."


def test_cifra_sin_evidencia_adjunta_se_quita():
    texto = "Primera frase."
    h0 = hallazgo("Primera", explicacion="Pasa el 2 % de las veces. Suena a plantilla.")
    [h] = verificar(texto, lectura([h0]), set(), []).hallazgos
    assert h.explicacion == "Suena a plantilla."


def test_cifra_no_coincide_por_subcadena():
    texto = "Primera frase."
    ev = evidencia(Tramo(0, 14, texto), texto_cifras="El 12 % de los casos.")
    [h] = verificar(texto, lectura([hallazgo("Primera", explicacion="El 2 % de los casos.")]), set(), [ev]).hallazgos
    assert h.explicacion == ""


def test_sugerencia_y_resumen_pierden_frases_con_cifras():
    texto = "Primera frase."
    ev = evidencia(Tramo(0, 14, texto))
    h0 = hallazgo("Primera", sugerencia="Acorta. Quita 2 palabras.")
    v = verificar(texto, lectura([h0], resumen="Texto limpio. Un 90 % es IA."), set(), [ev])
    assert v.hallazgos[0].sugerencia == "Acorta." and v.resumen == "Texto limpio."


def test_modo_juez_fuerza_sugerencia_nula():
    [h] = verificar("Primera frase.", lectura([hallazgo("Primera")]), set(), [], modo="juez").hallazgos
    assert h.sugerencia is None


def test_modo_corrector_conserva_sugerencia():
    [h] = verificar("Primera frase.", lectura([hallazgo("Primera")]), set(), []).hallazgos
    assert h.sugerencia == "Prueba con algo más corto."


def test_verificada_copia_lectura_global_y_sin_error():
    v = verificar("Primera frase.", lectura([]), set(), [])
    assert v.lectura_global == "mixto" and v.error is None and v.descartados == 0


# --- normalización compartida ---

def test_normalizar_con_indices_a_fondo():
    norm, origen = normalizar_con_indices("a—b  c “d”", a_fondo=True)
    assert norm == 'a-b c "d"' and origen[0] == 0 and origen[-1] == len("a—b  c “d”") - 1


# --- esquema ---

def _objetos(nodo):
    if isinstance(nodo, dict):
        if nodo.get("type") == "object" or "properties" in nodo:
            yield nodo
        for v in nodo.values():
            yield from _objetos(v)
    elif isinstance(nodo, list):
        for v in nodo:
            yield from _objetos(v)


def test_esquema_estricto():
    esquema = esquema_json(LecturaClaude)
    assert "$defs" not in esquema and "$ref" not in str(esquema)
    objetos = list(_objetos(esquema))
    assert len(objetos) == 2
    for o in objetos:
        assert o["additionalProperties"] is False
        assert sorted(o["required"]) == sorted(o["properties"])
    sug = esquema["properties"]["hallazgos"]["items"]["properties"]["sugerencia"]
    assert {"type": "null"} in sug["anyOf"]


# --- leer_con_claude ---

def test_refusal_lanza_lectura_fallida():
    with pytest.raises(LecturaFallida, match="rechaz"):
        leer_con_claude("texto", [], [], "corrector", cargar_rasgos(), cliente_falso(stop_reason="refusal"), "claude-opus-5-5")


def test_max_tokens_lanza_lectura_fallida():
    with pytest.raises(LecturaFallida, match="cortada"):
        leer_con_claude("texto", [], [], "corrector", cargar_rasgos(), cliente_falso(stop_reason="max_tokens", bloques=[]), "claude-opus-5-5")


def test_json_invalido_lanza_lectura_fallida():
    with pytest.raises(LecturaFallida):
        leer_con_claude("texto", [], [], "corrector", cargar_rasgos(), cliente_falso(texto="{no es json"), "claude-opus-5-5")
    with pytest.raises(LecturaFallida):
        leer_con_claude("texto", [], [], "corrector", cargar_rasgos(), cliente_falso(texto='{"lectura_global": "x"}'), "claude-opus-5-5")


def test_sin_bloque_de_texto_lanza_lectura_fallida():
    with pytest.raises(LecturaFallida):
        leer_con_claude("texto", [], [], "corrector", cargar_rasgos(), cliente_falso(bloques=[]), "claude-opus-5-5")


def test_peticion_usa_salida_estructurada_y_fallbacks():
    cliente = cliente_falso(stop_reason="end_turn", texto=LECTURA_JSON_VALIDA)
    r = leer_con_claude("texto", [], [], "juez", cargar_rasgos(), cliente, "claude-opus-5-5")
    kw = cliente.beta.messages.create.call_args.kwargs
    assert r.lectura_global == "mixto"
    assert kw["output_config"]["format"]["type"] == "json_schema" and kw["fallbacks"] == "default"
    assert kw["output_config"]["effort"] == "high" and kw["max_tokens"] == 16000
    assert kw["betas"] == ["server-side-fallback-2026-07-01"] and kw["cache_control"] == {"type": "ephemeral"}
    assert "thinking" not in kw and kw["model"] == "claude-opus-5-5"


def test_system_prompt_estable_entre_modos_y_con_rasgos():
    c1, c2 = cliente_falso(), cliente_falso()
    rasgos = cargar_rasgos()
    leer_con_claude("texto", [], [], "juez", rasgos, c1, "m")
    leer_con_claude("texto", [], [], "corrector", rasgos, c2, "m")
    s1, s2 = (c.beta.messages.create.call_args.kwargs["system"] for c in (c1, c2))
    assert s1 == s2 and rasgos[0].id in s1 and rasgos[0].descripcion in s1
    u1 = c1.beta.messages.create.call_args.kwargs["messages"][0]["content"]
    u2 = c2.beta.messages.create.call_args.kwargs["messages"][0]["content"]
    assert u1 != u2


def test_mensaje_de_usuario_lleva_texto_evidencias_y_pangram():
    cliente = cliente_falso()
    ev = evidencia(Tramo(0, 5, "Hola."), texto_cifras="Solo el 2 % de los párrafos.")
    leer_con_claude("Hola. Adiós.", [ev], [{"fragmento": "Adiós.", "puntuacion": 0.93}], "corrector", cargar_rasgos(), cliente, "m")
    u = cliente.beta.messages.create.call_args.kwargs["messages"][0]["content"]
    assert "Hola. Adiós." in u and "Solo el 2 % de los párrafos." in u and "Adiós." in u and "0,93" in u
