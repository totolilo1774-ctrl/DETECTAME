from detectame.analisis import Informe, Presupuesto, ResumenCapitulo
from detectame.claude_lector import HallazgoVerificado
from detectame.comparador import Evidencia
from detectame.detector import Prediccion
from detectame.metricas import cargar_rasgos
from detectame.pangram_cliente import VentanaPangram
from detectame.textos import Tramo
from detectame.veredicto import Veredicto
from detectame.formato import entre_comillas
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
    assert m["pangram_texto"] == "30 %"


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
    v2 = vista_informe(informe(v=veredicto(fuente="propio", porcentaje_ia=0.82, segunda_opinion=0.4, pangram_parcial=True, pangram_bloques=(12_000, 15_000))), RASGOS)["veredicto"]
    assert v2["segunda_opinion_texto"] == "Pangram: 40 % de IA (sobre 12.000 de 15.000 bloques)"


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


def rasgo(a, b, clave, f_texto, f_base, texto):
    return Evidencia(tramo(a, b), "rasgo", clave, 1.0, None, {}, f_texto, f_base, None, texto)


def test_resumen_del_libro():
    caps = [ResumenCapitulo(tramo(0, 20), "Uno", 0.2, 0), ResumenCapitulo(tramo(20, 40), "Dos", 0.9, 0),
            ResumenCapitulo(tramo(40, 60), "Tres", None, 0), ResumenCapitulo(tramo(60, 70), "Cuatro", 0.5, 0),
            ResumenCapitulo(tramo(70, 85), "Cinco", 0.7, 0)]
    evs = [rasgo(0, 5, "a", 10.0, 1.0, "A x10"), rasgo(6, 9, "b", 5.0, 0.0, "B nunca"),
           rasgo(30, 35, "a", 40.0, 1.0, "A x40"), rasgo(40, 45, "c", 4.0, 2.0, "C x2"), rasgo(50, 55, "d", 9.0, 3.0, "D x3"),
           evidencia(0, 20)]
    r = vista_informe(informe(capitulos=caps, evidencias=evs), RASGOS)["resumen_libro"]
    assert [(c["titulo"], c["porcentaje_texto"], c["indice"]) for c in r["capitulos_sospechosos"]] == [
        ("Dos", "90 %", 1), ("Cinco", "70 %", 4), ("Cuatro", "50 %", 3)]
    assert r["rasgos_frecuentes"] == ["B nunca", "A x40", "D x3"]
    assert r["veredicto_texto"] == "Muchas señales de IA · 82 % de IA, margen sin medir · Pangram"


def test_resumen_sin_porcentaje():
    v = veredicto(fuente="respaldo", porcentaje_ia=None, categoria="sin veredicto")
    r = vista_informe(informe(v=v), RASGOS)["resumen_libro"]
    assert r["veredicto_texto"] == "Sin veredicto" and r["capitulos_sospechosos"] == []
    assert vista_informe(informe(v=v), RASGOS)["veredicto"]["fuente_texto"] is None


def test_respaldo_se_nombra_como_lectura_de_claude():
    v = veredicto(fuente="respaldo", porcentaje_ia=None, categoria="mixto")
    assert vista_informe(informe(v=v), RASGOS)["veredicto"]["fuente_texto"] == "lectura de Claude"


def test_lectura_de_claude_natural():
    assert vista_informe(informe(), RASGOS)["veredicto"]["lectura_claude_texto"] == "Claude, por su parte, lo ve mixto."
    v = veredicto(lectura_claude="probablemente IA")
    assert vista_informe(informe(v=v), RASGOS)["veredicto"]["lectura_claude_texto"] == "Claude, por su parte, cree que probablemente es IA."
    assert vista_informe(informe(v=veredicto(lectura_claude="")), RASGOS)["veredicto"]["lectura_claude_texto"] is None


def test_entre_comillas_no_anida():
    assert entre_comillas("Tríos de adjetivos") == "«Tríos de adjetivos»"
    assert entre_comillas("Muletilla «hoy en día»") == "Muletilla «hoy en día»"
    assert all('"' not in r.nombre for r in RASGOS)


# --- Recomponer las cifras tras aplicar una reescritura (las cuenta el servidor, no la página) ---

LIBRO = "Capítulo 1\n\ncanción también pequeño camión\n\nCapítulo 2\n\ncasa mesa luna sol río"


def _tramo_de(trozo):
    a = LIBRO.index(trozo)
    return a, a + len(trozo)


def _datos_libro():
    a1, b1 = _tramo_de("canción también pequeño camión")
    a2, b2 = _tramo_de("casa mesa luna sol río")
    c2 = LIBRO.index("Capítulo 2")
    capitulos = [
        {"inicio": 0, "fin": b1, "titulo": "Capítulo 1"},
        {"inicio": c2, "fin": len(LIBRO), "titulo": "Capítulo 2"},
    ]
    grupos = [{"inicio": a1, "fin": b1, "probabilidad": 0.95}, {"inicio": a2, "fin": b2, "probabilidad": 0.3}]
    return capitulos, grupos


def test_recomponer_cuenta_palabras_con_tildes_como_el_servidor():
    from detectame.vista import recomponer

    capitulos, grupos = _datos_libro()
    v = {"fuente": "propio", "porcentaje_ia": 0.9, "categoria": "probablemente IA", "fuente_texto": "detector propio"}
    r = recomponer(LIBRO, capitulos, grupos, v)
    # 4 palabras al 95 % y 5 al 30 %: 59 %. Contando «canción» como dos palabras saldría 70 % («probablemente IA»).
    nuevo = {k: r["veredicto"][k] for k in ("porcentaje_ia", "porcentaje_texto", "categoria", "etiqueta", "zona_gris")}
    assert nuevo == {"porcentaje_ia": (0.95 * 4 + 0.3 * 5) / 9, "porcentaje_texto": "59 %", "categoria": "mixto",
                     "etiqueta": "Sin conclusión clara", "zona_gris": True}
    assert [(c["porcentaje_texto"], c["intensidad"]) for c in r["capitulos"]] == [("95 %", 3), ("30 %", 0)]
    assert r["resumen_libro"]["veredicto_texto"] == "Sin conclusión clara · 59 % de IA, margen sin medir · detector propio"
    assert r["resumen_libro"]["capitulos_sospechosos"] == [
        {"indice": 0, "titulo": "Capítulo 1", "porcentaje_texto": "95 %"},
        {"indice": 1, "titulo": "Capítulo 2", "porcentaje_texto": "30 %"},
    ]


def test_recomponer_sin_grupos_y_con_otra_fuente():
    from detectame.vista import SIN_CIFRA, recomponer

    capitulos, _ = _datos_libro()
    v = {"fuente": "pangram", "porcentaje_ia": 0.82, "categoria": "probablemente IA", "fuente_texto": "Pangram"}
    r = recomponer(LIBRO, capitulos, [], v)
    assert r["veredicto"] is None  # el de Pangram no depende de los grupos: no se toca
    assert all(c == {"porcentaje_ia": None, "porcentaje_texto": SIN_CIFRA, "intensidad": 0} for c in r["capitulos"])
    assert r["resumen_libro"]["veredicto_texto"] == "Muchas señales de IA · 82 % de IA, margen sin medir · Pangram"
    assert r["resumen_libro"]["capitulos_sospechosos"] == []


# --- Informe para la página: sin el texto repetido -----------------------------------------


def test_informe_no_repite_el_texto_del_libro():
    from detectame.metricas import MetricasParrafo

    e = evidencia(0, 54)
    p = Prediccion(tramo(0, 54), 0.87, [], "87 % IA.")
    inf = informe([hallazgo(0, 24, evidencias=[e])], predicciones=[p], evidencias=[e])
    inf.metricas = [MetricasParrafo(tramo(0, 54), 9, {"variacion_frases": 0.1})]
    d = vista_informe(inf, RASGOS)
    assert "metricas" not in d and d["texto"] == TEXTO
    for lista in (d["predicciones"], d["capitulos"], d["evidencias"], d["hallazgos"][0]["evidencias"]):
        for x in lista:
            assert set(x["tramo"]) == {"inicio", "fin"}
    # La cita de Claude sí se queda: es corta y sirve para conservar el hallazgo si se reanaliza el tramo.
    assert d["hallazgos"][0]["tramo"] == {"inicio": 0, "fin": 24, "texto": TEXTO[0:24]}
    assert d["grupos"][0]["texto"] == "87 % IA." and d["marcas"]


def test_bloque_reanalizado_tampoco_repite_el_texto():
    from detectame.vista import vista_bloque

    e = evidencia(0, 54)
    p = Prediccion(tramo(0, 54), 0.87, [], "87 % IA.")
    d = vista_bloque(TEXTO, [hallazgo(0, 24, evidencias=[e])], [e], [p], [], RASGOS)
    assert set(d["evidencias"][0]["tramo"]) == set(d["predicciones"][0]["tramo"]) == {"inicio", "fin"}
    assert d["hallazgos"][0]["tramo"]["texto"] == TEXTO[0:24]