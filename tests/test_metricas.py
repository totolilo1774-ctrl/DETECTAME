import pytest

from detectame.metricas import (
    METRICAS,
    buscar_rasgos,
    calcular_metricas,
    cargar_rasgos,
    Rasgo,
)


def test_variacion_baja_en_frases_uniformes():
    uniforme = "Esta frase tiene seis palabras exactas. " * 8
    variado = "Corta. Esta otra se alarga bastante más de lo razonable para una frase. Sí. " * 3
    v = lambda t: calcular_metricas(t, min_palabras=1)[0].valores["variacion_frases"]
    assert v(uniforme) < v(variado)


def test_parrafos_cortos_se_agrupan():
    t = "Hola.\n\nAdiós.\n\n" + "Palabra suelta aquí. " * 20
    ms = calcular_metricas(t, min_palabras=40)
    assert len(ms) == 1 and t[ms[0].tramo.inicio:ms[0].tramo.fin].startswith("Hola.")


def test_todas_las_metricas_presentes():
    assert set(calcular_metricas("Una frase. " * 30)[0].valores) == set(METRICAS)


def test_rasgo_no_solo_sino_tambien():
    c = buscar_rasgos("No solo es útil, sino también necesario.", cargar_rasgos())
    assert "no_solo_sino" in {x.rasgo_id for x in c}


def test_rasgos_yaml_tiene_los_basicos():
    ids = {r.id for r in cargar_rasgos()}
    assert {"no_solo_sino", "trio_adjetivos", "cierre_moralizante", "muletillas_conectores",
            "tapiz_y_metaforas_huecas", "inicios_repetidos"} <= ids


def test_grupo_final_corto_se_une_al_anterior():
    t = "Palabra suelta aquí. " * 20 + "\n\nFin.\n\nOtro."
    ms = calcular_metricas(t, min_palabras=40)
    assert len(ms) == 1 and ms[0].tramo.texto.endswith("Otro.")
    assert ms[0].palabras == 62


def test_texto_corto_da_un_grupo_y_vacio_ninguno():
    assert len(calcular_metricas("Hola. Adiós.", min_palabras=40)) == 1
    assert calcular_metricas("") == []


def test_tramo_es_corte_del_original():
    t = "Uno dos tres.\n\nCuatro cinco seis siete.\n\nOcho nueve diez."
    for m in calcular_metricas(t, min_palabras=4):
        assert t[m.tramo.inicio:m.tramo.fin] == m.tramo.texto


def test_una_sola_frase_variacion_cero():
    assert calcular_metricas("Una sola frase larga sin más.", 1)[0].valores["variacion_frases"] == 0.0


def test_longitud_media_frase():
    m = calcular_metricas("Una dos tres. Cuatro cinco.", 1)[0]
    assert m.valores["longitud_media_frase"] == 2.5


def test_inicios_repetidos_proporcion():
    rep = "Ella corría. Ella saltaba. Ella reía. Ella cantaba."
    var = "Ella corría. Él saltaba. Nadie reía. Todos cantaban."
    v = lambda t: calcular_metricas(t, 1)[0].valores["inicios_repetidos"]
    assert v(rep) == 1.0 and v(var) == 0.0
    # Signos iniciales no cuentan; mayúsculas tampoco.
    assert v("Ella corría. «ella saltaba. ¡Ella reía! Ella cantaba.") == 1.0


def test_riqueza_lexica_distingue_repeticion():
    pobre = "casa casa casa casa. " * 20
    rica = " ".join(f"palabra{chr(97 + i % 26)}{chr(97 + i // 26)}" for i in range(80)) + "."
    v = lambda t: calcular_metricas(t, 1)[0].valores["riqueza_lexica"]
    assert v(pobre) < 0.1
    assert v("el gato come pescado fresco en la cocina grande") > 0.9
    assert 0 < v(rica) <= 1


# Un caso positivo y una frase literaria humana plausible que NO debe saltar.
CASOS = {
    "no_solo_sino": (
        "No solo es útil, sino también necesario.",
        "No quiso ir al médico, sino a la playa.",
    ),
    "no_se_trata_de": (
        "No se trata de ganar, sino de aprender.",
        "Se trataba de un pastel, no de una bomba.",
    ),
    "trio_adjetivos": (
        "Una ciudad vibrante, dinámica y fascinante.",
        "Compró pan, leche y huevos.",
    ),
    "cierre_moralizante": (
        "Al final, esta historia nos recuerda que lo importante es disfrutar del camino.",
        "Mi madre me recordó que había que comprar pan.",
    ),
    "muletillas_conectores": (
        "El plan funciona. Además, reduce costes.",
        "Dijo que además de pan quería vino.",
    ),
    "tapiz_y_metaforas_huecas": (
        "La ciudad es un rico tapiz de culturas.",
        "Tejió un tapiz de lana para la abuela.",
    ),
    "cabe_destacar": (
        "Cabe destacar que el resultado fue excelente.",
        "Destacó entre todos por su altura.",
    ),
    "resumen_conclusion": (
        "En resumen, el proyecto fue un éxito.",
        "Hizo un resumen del capítulo y llegó a la conclusión de que mentía.",
    ),
    "en_un_mundo_donde": (
        "En un mundo cada vez más conectado, hay que adaptarse.",
        "Vivía en un mundo donde nadie hablaba. Entró en un mundo donde nadie lo esperaba.",
    ),
    "hoy_en_dia": (
        "Hoy en día todo el mundo tiene un móvil.",
        "Hoy llovía y el día se arrastraba.",
    ),
    "sumergirse_en": (
        "Es el momento de sumergirse en la historia.",
        "Se sumergió en la bañera hasta las orejas.",
    ),
    "testimonio_de": (
        "La obra es un testimonio de la resiliencia humana.",
        "El testigo prestó testimonio ante el juez. Es un ejemplo de lo que no hay que hacer. Era un símbolo.",
    ),
    "papel_crucial": (
        "La memoria juega un papel crucial en la identidad.",
        "Hizo un papel ridículo en la fiesta. Jugó un papel importante en la boda.",
    ),
    "vocabulario_inflado": (
        "Una experiencia cautivadora e inigualable.",
        "Tenía las manos frías y un sombrero ridículo.",
    ),
    "gerundio_de_relleno": (
        "Se publicó la ley, destacando la importancia de la igualdad.",
        "Salió corriendo, gritando su nombre.",
    ),
    "ofrece_vision": (
        "El libro ofrece una visión única de la época.",
        "Me ofreció un café y una silla.",
    ),
    "restos_de_asistente": (
        "Espero que esto te ayude, no dudes en preguntar.",
        "Me gustaría que vinieras a cenar.",
    ),
    "afirmaciones_grandilocuentes": (
        "Sin lugar a dudas, es la mejor opción.",
        "No había una sombra de duda en su cara.",
    ),
    "marcas_de_formato": (
        "Esto es **muy importante** para todos.",
        "Era importante para todos, y lo sabía.",
    ),
}


def _ids(texto):
    return {c.rasgo_id for c in buscar_rasgos(texto, cargar_rasgos())}


@pytest.mark.parametrize("rasgo_id", sorted(CASOS))
def test_rasgo_positivo(rasgo_id):
    assert rasgo_id in _ids(CASOS[rasgo_id][0])


@pytest.mark.parametrize("rasgo_id", sorted(CASOS))
def test_rasgo_no_salta_en_prosa_humana(rasgo_id):
    assert rasgo_id not in _ids(CASOS[rasgo_id][1])


def test_todos_los_rasgos_estan_cubiertos_y_documentados():
    rasgos = cargar_rasgos()
    assert 15 <= len(rasgos) <= 25
    for r in rasgos:
        assert r.nombre and len(r.descripcion) > 30
        if r.id != "inicios_repetidos":
            assert r.id in CASOS and r.patrones
    assert next(r for r in rasgos if r.id == "inicios_repetidos").patrones == []


def test_coincidencia_apunta_al_original():
    t = "Hola.\n\nEn resumen, todo bien."
    (c,) = [x for x in buscar_rasgos(t, cargar_rasgos()) if x.rasgo_id == "resumen_conclusion"]
    assert t[c.tramo.inicio:c.tramo.fin] == c.tramo.texto
    assert c.tramo.texto.lower().startswith("en resumen")


def test_ironia_y_enumeraciones_absurdas_no_son_rasgos():
    t = ("Llevaba un paraguas, un jamón y una opinión. Tres cosas. Absurdas. Necesarias. "
         "El lunes se negó a existir.")
    assert _ids(t) == set()


def test_mismo_rasgo_con_patrones_solapados_cuenta_una_vez():
    r = Rasgo("x", "X", "descripción de prueba suficientemente larga", [r"hola mundo", r"mundo cruel", r"hola"])
    cs = buscar_rasgos("Hola mundo cruel. Otro hola.", [r])
    assert [c.tramo.texto for c in cs] == ["Hola mundo", "hola"]
    otro = Rasgo("y", "Y", "otra descripción de prueba suficientemente larga", [r"hola"])
    assert len(buscar_rasgos("Hola", [r, otro])) == 2  # rasgos distintos no se fusionan


# --- Inicios repetidos sin palabras gramaticales, diálogo excluido, detalle para la redacción ---

def _uno(t):
    return calcular_metricas(t, 1000)[0]


def test_inicios_con_articulo_no_cuentan():
    m = _uno("La casa era vieja. La puerta crujía. La luz no llegaba. La calle dormía.")
    assert m.valores["inicios_repetidos"] == 0.0 and m.detalle.repeticiones == 0
    assert "inicios_repetidos" in m.detalle.medibles


def test_palabras_gramaticales_no_cuentan_y_las_de_contenido_si():
    from detectame.metricas import PALABRAS_GRAMATICALES
    assert {"el", "la", "los", "un", "de", "en", "y", "que", "pero", "se", "su", "al", "del"} <= PALABRAS_GRAMATICALES
    assert not {"era", "ella", "no", "es"} & PALABRAS_GRAMATICALES
    m = _uno("Era tarde. Era de noche. En la calle llovía. En casa no.")
    assert m.detalle.repeticiones == 1 and m.detalle.palabra_repetida == "Era"
    assert m.valores["inicios_repetidos"] == pytest.approx(1 / 3)


def test_inicios_con_menos_de_cuatro_frases_no_se_mide():
    m = _uno("Ella corría. Ella saltaba. Ella reía.")
    assert m.valores["inicios_repetidos"] == 0.0 and "inicios_repetidos" not in m.detalle.medibles


def test_detalle_de_inicios():
    m = _uno("Ella corría. Ella saltaba. Ella reía. Ella cantaba. Luego paró.")
    d = m.detalle
    assert (d.frases, d.repeticiones, d.palabra_repetida) == (5, 3, "Ella")
    assert m.valores["inicios_repetidos"] == 0.75


def test_dialogo_no_cuenta_en_inicios():
    t = "—Ella vino. Ella se fue.\n\n—Ella dijo que no. Ella calló.\n\nNadie supo nada. Todo siguió igual."
    m = _uno(t)
    assert m.valores["inicios_repetidos"] == 0.0 and "inicios_repetidos" not in m.detalle.medibles


def test_dialogo_excluido_de_la_longitud():
    t = "—Sí.\n\n—No.\n\n—Vale.\n\nEl hombre cruzó la calle despacio. Luego se sentó en el banco de siempre."
    m = _uno(t)
    assert m.valores["longitud_media_frase"] == 7.0  # 6 y 8 palabras; el diálogo no cuenta
    assert m.detalle.dialogo_excluido is True
    assert {"longitud_media_frase", "variacion_frases"} <= set(m.detalle.medibles)


@pytest.mark.parametrize("raya", ["—", "–", "-"])
def test_solo_dialogo_no_mide_longitud_ni_variacion(raya):
    t = f"{raya}Sí.\n\n{raya}No.\n\n{raya}Vale, vale. Ya voy."
    m = _uno(t)
    assert m.valores["longitud_media_frase"] == 0.0 and m.valores["variacion_frases"] == 0.0
    assert not {"longitud_media_frase", "variacion_frases", "inicios_repetidos"} & set(m.detalle.medibles)
    assert m.valores["riqueza_lexica"] > 0  # la riqueza léxica no cambia


def test_guion_sin_texto_no_es_dialogo():
    m = _uno("- \n\nUna frase normal aquí. Otra frase normal.")
    assert m.detalle.dialogo_excluido is False


def test_detalle_rango_de_longitudes_y_parrafos():
    m = _uno("Uno dos tres.\n\nCuatro cinco seis. Siete ocho nueve diez.")
    assert (m.detalle.min_palabras, m.detalle.max_palabras, m.detalle.parrafos) == (3, 4, 2)


def test_metricas_parrafo_sin_detalle_sigue_funcionando():
    from detectame.metricas import MetricasParrafo
    from detectame.textos import Tramo
    m = MetricasParrafo(Tramo(0, 1, "x"), 1, {})
    assert m.detalle is None


@pytest.mark.parametrize("linea", [
    "—¿Cómo?",
    "—¡Cierto, cierto!",
    "—«Vuelva usted mañana», me dijo.",
    "—…y entonces se fue.",
    "—...y entonces se fue.",
    "— ¿Os burláis?",
    "―Pase usted.",
    "―¿Pase?",
    "– Pase usted.",
    "– ¿Pase?",
    "-¡Vaya!",
    "—(Calla) Ya voy.",
    "—“Nunca”, dijo.",
])
def test_dialogo_que_empieza_por_signo_o_barra(linea):
    from detectame.metricas import es_dialogo
    assert es_dialogo(linea)


@pytest.mark.parametrize("linea", ["- ", "—", "– ", "Una frase normal.", "¿Cómo?", "—, dijo"])
def test_no_es_dialogo(linea):
    from detectame.metricas import es_dialogo
    assert not es_dialogo(linea)


def test_preguntas_de_dialogo_no_cuentan_como_frases_cortas():
    t = "—¿Cómo?\n\n—¿Os burláis?\n\n—¡Cierto!\n\nEl hombre cruzó la calle despacio. Luego se sentó en el banco de siempre."
    m = _uno(t)
    assert m.valores["longitud_media_frase"] == 7.0 and m.detalle.frases == 2


def test_subrayado_del_conector_empieza_en_la_palabra():
    from detectame.metricas import buscar_rasgos, cargar_rasgos
    texto = "Llegó tarde a casa.\n\nAdemás, no traía el pan. Fue un día largo! Asimismo, llovía."
    cs = [c for c in buscar_rasgos(texto, cargar_rasgos()) if c.rasgo_id == "muletillas_conectores"]
    assert [c.tramo.texto for c in cs] == ["Además,", "Asimismo,"]
    assert all(texto[c.tramo.inicio:c.tramo.fin] == c.tramo.texto for c in cs)
