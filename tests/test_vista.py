from detectame.analisis import Informe, Presupuesto, ResumenCapitulo
from detectame.claude_lector import HallazgoVerificado
from detectame.comparador import Evidencia
from detectame.detector import Prediccion
from detectame.metricas import cargar_rasgos
from detectame.pangram_cliente import VentanaPangram
from detectame.textos import Tramo
from detectame.veredicto import Veredicto
from detectame.vista import intensidad, vista_informe, vista_presupuesto

RASGOS = cargar_rasgos()
TEXTO = "Primera frase del texto. Segunda frase algo más larga.\n\nTercera frase en otro párrafo."


def tramo(a, b):
    return Tramo(a, b, TEXTO[a:b])


def hallazgo(a, b, intensidad=1, evidencias=None, rasgos=None):
    return HallazgoVerificado(tramo(a, b), rasgos or [], False, "Suena plano.", "Rompe el trío.", intensidad, evidencias or [])


def evidencia(a, b, clave="variacion_frases", texto="Solo el 1 % de los párrafos humanos es tan uniforme."):
    return Evidencia(tramo(a, b), "metrica", clave, 1.0, 1.0, {}, None, None, None, texto)


def veredicto(**cambios):
    datos = dict(fuente="pangram", porcentaje_ia=0.82, categoria="probablemente IA", aviso=None, discrepancia=None, lectura_claude="mixto")
    datos.update(cambios)
    return Veredicto(**datos)


def informe(hallazgos=(), ventanas=(), predicciones=(), evidencias=(), v=None, capitulos=None):
    return Informe(
        modo="corrector", texto=TEXTO, palabras=14, veredicto=v or veredicto(), ventanas=list(ventanas),
        hallazgos=list(hallazgos), evidencias=list(evidencias), metricas=[], avisos=[], fecha="2026-11-28T14:03:00",
        predicciones=list(predicciones), capitulos=capitulos or [ResumenCapitulo(tramo(0, len(TEXTO)), "Texto completo", None, 0)],
    )


def test_intensidad_por_umbral():
    assert [intensidad(x) for x in (0.2, 0.5, 0.79, 0.8)] == [1, 2, 2, 3]


def test_solo_claude_si_pangram_bajo():
    inf = informe([hallazgo(0, 24, intensidad=3)], ventanas=[VentanaPangram(0, 54, 0.3, "x", "High")])
    m = vista_informe(inf, RASGOS)["marcas"][0]
    assert m["tipo"] == "hallazgo" and m["solo_claude"] and m["intensidad"] == 1 and m["estilo"] == "discontinuo"
    assert m["pangram_texto"] == "0,30"


def test_intensidad_es_el_maximo_con_la_ventana():
    inf = informe([hallazgo(0, 24, intensidad=1)], ventanas=[VentanaPangram(0, 54, 0.9, "x", "High")])
    m = vista_informe(inf, RASGOS)["marcas"][0]
    assert not m["solo_claude"] and m["intensidad"] == 3 and m["estilo"] == "solido"


def test_sin_pangram_la_prediccion_respalda():
    p = Prediccion(tramo(0, 54), 0.6, [], "60 % IA. El 50 % del peso viene de la uniformidad de las frases.")
    inf = informe([hallazgo(0, 24, intensidad=1)], predicciones=[p])
    m = vista_informe(inf, RASGOS)["marcas"][0]
    assert not m["solo_claude"] and m["intensidad"] == 2
    assert m["predicciones_texto"] == [p.texto]


def test_sin_respaldo_es_solo_claude():
    m = vista_informe(informe([hallazgo(0, 24, intensidad=3)]), RASGOS)["marcas"][0]
    assert m["solo_claude"] and m["intensidad"] == 1


def test_panel_trae_cifras_y_explicacion():
    e = evidencia(0, 54)
    r = RASGOS[0]
    m = vista_informe(informe([hallazgo(0, 24, evidencias=[e], rasgos=[r.id])], evidencias=[e]), RASGOS)["marcas"]
    assert len(m) == 1  # la evidencia del hallazgo no se repite suelta
    assert m[0]["evidencias_texto"] == [e.texto] and m[0]["explicacion"] == "Suena plano."
    assert m[0]["rasgos"] == [r.nombre] and m[0]["sugerencia"] == "Rompe el trío."


def test_evidencia_suelta_punteada():
    e1, e2 = evidencia(56, 85), evidencia(56, 85, clave="riqueza_lexica", texto="Vocabulario pobre.")
    marcas = vista_informe(informe([hallazgo(0, 24)], evidencias=[e1, e2]), RASGOS)["marcas"]
    suelta = [m for m in marcas if m["tipo"] == "evidencia"]
    assert len(suelta) == 1 and suelta[0]["estilo"] == "punteado"
    assert suelta[0]["evidencias_texto"] == [e1.texto, e2.texto]
    assert [m["inicio"] for m in marcas] == sorted(m["inicio"] for m in marcas)


def test_grupos_del_detector():
    p = Prediccion(tramo(0, 54), 0.87, [], "87 % IA.")
    g = vista_informe(informe(predicciones=[p]), RASGOS)["grupos"][0]
    assert g["porcentaje_texto"] == "87 %" and g["intensidad"] == 3 and g["texto"] == "87 % IA."


def test_veredicto_con_textos_hechos():
    v = vista_informe(informe(v=veredicto(fuente="propio", porcentaje_ia=0.82, segunda_opinion=0.4, pangram_parcial=True, pangram_bloques=(4, 6))), RASGOS)["veredicto"]
    assert v["porcentaje_texto"] == "82 %" and v["fuente_texto"] == "detector propio"
    assert v["segunda_opinion_texto"] == "Pangram: 40 % de IA (sobre 4 de 6 bloques)"


def test_sin_veredicto_explica():
    v = vista_informe(informe(v=veredicto(fuente="respaldo", porcentaje_ia=None, categoria="sin veredicto")), RASGOS)["veredicto"]
    assert v["porcentaje_texto"] is None and "detector" in v["sin_veredicto_texto"]


def test_fecha_y_palabras_en_espanol():
    d = vista_informe(informe(), RASGOS)
    assert d["fecha_texto"] == "28 de noviembre de 2026, 14:03" and d["palabras_texto"] == "14"


def test_capitulos_con_porcentaje():
    caps = [ResumenCapitulo(tramo(0, 54), "Uno", 0.25, 1), ResumenCapitulo(tramo(56, 85), "Dos", None, 0)]
    c = vista_informe(informe(capitulos=caps), RASGOS)["capitulos"]
    assert c[0]["porcentaje_texto"] == "25 %" and c[1]["porcentaje_texto"] == "—"
    assert c[0]["intensidad"] == 0 and c[1]["intensidad"] == 0


def test_presupuesto_en_una_linea():
    assert vista_presupuesto(Presupuesto(1240, 1, False, 0.04))["resumen"] == "1240 palabras · 1 bloque · ~0,04 € de Claude"
    assert vista_presupuesto(Presupuesto(12400, 5, True, 0.4))["resumen"] == "12.400 palabras · 5 bloques · ~0,40 € de Claude · Pangram si hay saldo"
    assert vista_presupuesto(Presupuesto(300, 1, False, 0.0), nivel="rapido")["resumen"] == "300 palabras · 1 bloque · gratis"
