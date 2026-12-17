import pytest

from detectame.comparador import Evidencia, comparar
from detectame.metricas import METRICAS, Coincidencia, MetricasParrafo, cargar_rasgos
from detectame.referencia import BaseReferencia
from detectame.textos import Tramo

MEDIOS = {"variacion_frases": 0.6, "riqueza_lexica": 0.8, "inicios_repetidos": 0.1, "longitud_media_frase": 15.0}


def _libro(base, capa, palabras, n_parrafos=100, rasgos=None, valores=None):
    """Inserta un libro con párrafos repartidos uniformemente alrededor de MEDIOS (sin pasar por el texto)."""
    con = base._con
    with con:
        cur = con.execute(
            "INSERT INTO libros (autor, titulo, anio, capa, ruta, palabras, huella) VALUES (?,?,?,?,?,?,?)",
            (f"a{capa}", f"t{capa}", 1900 if capa != "propia" else 2024, capa, "x", palabras, f"h{capa}{palabras}"),
        )
        lid = cur.lastrowid
        for i in range(n_parrafos):
            v = {m: MEDIOS[m] * (0.5 + i / (n_parrafos - 1)) for m in METRICAS}  # de 0,5x a 1,5x
            v.update(valores or {})
            con.execute(
                f"INSERT INTO parrafos (libro_id, palabras, {', '.join(METRICAS)}) VALUES (?, 50, {', '.join('?' * 4)})",
                (lid, *(v[m] for m in METRICAS)),
            )
        for rid, n in (rasgos or {}).items():
            con.execute("INSERT INTO rasgos (libro_id, rasgo_id, apariciones) VALUES (?,?,?)", (lid, rid, n))
    base._cache.clear()


@pytest.fixture
def base_pequena(base):
    _libro(base, "clasicos", 50_000)
    return base


@pytest.fixture
def base_grande(base):
    _libro(base, "clasicos", 120_000)
    _libro(base, "moderna", 100_000)
    _libro(base, "propia", 20_000)
    return base


@pytest.fixture
def base_sin_propia(base):
    _libro(base, "clasicos", 120_000)
    _libro(base, "moderna", 100_000)
    return base


@pytest.fixture
def base_donde_no_solo_es_comun(base):
    _libro(base, "clasicos", 250_000, rasgos={"no_solo_sino": 100})  # 4 por 10.000
    return base


@pytest.fixture
def base_donde_no_solo_es_raro(base):
    _libro(base, "clasicos", 250_000, rasgos={"no_solo_sino": 5})  # 0,2 por 10.000
    return base


def metricas_uniformes():
    """Un párrafo con frases de longitud casi idéntica: variación de frases bajísima, el resto en la media."""
    valores = dict(MEDIOS, variacion_frases=0.0)
    return [MetricasParrafo(Tramo(0, 300, "x" * 300), 300, valores)]


def _metricas(base_, **cambios):
    return [MetricasParrafo(Tramo(0, 300, "x" * 300), 300, dict(MEDIOS, **cambios))]


def test_base_pequena_avisa_y_no_compara(base_pequena):
    ev, avisos = comparar(metricas_uniformes(), [], cargar_rasgos(), 300, base_pequena)
    assert ev == [] and avisos == ["Base de referencia pequeña: las comparaciones aún no son fiables."]


def test_metrica_extrema_da_evidencia_con_cifras(base_grande):
    [e] = [e for e in comparar(metricas_uniformes(), [], cargar_rasgos(), 300, base_grande)[0] if e.tipo == "metrica"]
    assert e.clave == "variacion_frases" and e.percentil <= 5 and "ningún párrafo humano tiene frases" in e.texto
    assert "frases de longitud tan uniforme" in e.texto and "Por capas" not in e.texto  # todas en cero
    assert e.texto.startswith("Frases de longitud muy uniforme.")
    assert e.parecido_control is None  # sin capa de control


def test_metrica_alta_usa_el_complemento(base_grande):
    # inicios_repetidos: la IA va hacia «alto»; el extremo alto es evidencia y se cuenta desde arriba
    [e] = comparar(_metricas(base_grande, inicios_repetidos=5.0), [], [], 300, base_grande)[0]
    assert e.percentil == 100.0
    assert "En tu base, ningún párrafo humano lo hace tanto." in e.texto
    assert "solo 0" not in e.texto and "%" not in e.texto.split("En tu base")[1]


def test_extremo_humano_no_es_evidencia(base_grande):
    assert comparar(_metricas(base_grande, riqueza_lexica=5.0), [], [], 300, base_grande)[0] == []
    assert comparar(_metricas(base_grande, variacion_frases=5.0), [], [], 300, base_grande)[0] == []
    assert comparar(_metricas(base_grande, inicios_repetidos=0.0), [], [], 300, base_grande)[0] == []
    [e] = comparar(_metricas(base_grande, riqueza_lexica=0.0), [], [], 300, base_grande)[0]
    assert e.clave == "riqueza_lexica" and "tan poco variado" in e.texto


def test_umbral_es_el_uno_por_ciento(base_grande):
    from detectame.comparador import UMBRAL_PERCENTIL
    assert UMBRAL_PERCENTIL == 1.0
    v3 = MEDIOS["riqueza_lexica"] * (0.5 + 8 / 99) + 1e-9  # 9 de 300 párrafos: 3 %
    assert comparar(_metricas(base_grande, riqueza_lexica=v3), [], [], 300, base_grande)[0] == []
    v05 = MEDIOS["riqueza_lexica"] * 0.5 + 1e-9  # 3 de 300 párrafos: 1 %
    [e] = comparar(_metricas(base_grande, riqueza_lexica=v05), [], [], 300, base_grande)[0]
    assert e.percentil <= 1


def test_direccion_fija_sin_control(base_grande):
    from detectame.comparador import DIRECCIONES_FIJAS, direccion_ia
    assert DIRECCIONES_FIJAS == {
        "variacion_frases": "bajo", "riqueza_lexica": "bajo", "inicios_repetidos": "alto", "longitud_media_frase": "ambos",
    }
    for m, d in DIRECCIONES_FIJAS.items():
        assert direccion_ia(base_grande, m) == d


def _control(base, valores, autores=("A", "B", "C"), palabras=12_000):
    con = base._con
    with con:
        for a in autores:
            cur = con.execute(
                "INSERT INTO libros (autor, titulo, anio, capa, ruta, palabras, huella) VALUES (?,?,?,?,?,?,?)",
                (a, f"t{a}", 2024, "ia_control", "x", palabras, f"hc{a}"),
            )
            for _ in range(5):
                v = dict(MEDIOS, **valores)
                con.execute(
                    f"INSERT INTO parrafos (libro_id, palabras, {', '.join(METRICAS)}) VALUES (?, 50, {', '.join('?' * 4)})",
                    (cur.lastrowid, *(v[m] for m in METRICAS)),
                )
    base._cache.clear()


def test_direccion_desde_el_control(base_grande):
    from detectame.comparador import direccion_ia
    _control(base_grande, {"riqueza_lexica": 5.0, "variacion_frases": 0.0})
    assert direccion_ia(base_grande, "riqueza_lexica") == "alto"
    assert direccion_ia(base_grande, "variacion_frases") == "bajo"
    # el extremo alto de riqueza léxica ahora sí es evidencia, y el bajo ya no
    [e] = comparar(_metricas(base_grande, riqueza_lexica=5.0), [], [], 300, base_grande)[0]
    assert "un vocabulario tan variado" in e.texto and e.texto.startswith("Vocabulario muy variado.")
    assert comparar(_metricas(base_grande, riqueza_lexica=0.0), [], [], 300, base_grande)[0] == []


def test_control_insuficiente_usa_direccion_fija(base_grande):
    from detectame.comparador import direccion_ia
    _control(base_grande, {"riqueza_lexica": 5.0}, autores=("A", "B"), palabras=20_000)  # 2 fuentes
    assert direccion_ia(base_grande, "riqueza_lexica") == "bajo"
    _control(base_grande, {"riqueza_lexica": 5.0}, autores=("C", "D", "E"), palabras=5_000)  # 15.000 + 40.000: ya basta
    assert direccion_ia(base_grande, "riqueza_lexica") == "alto"


def test_control_con_pocas_palabras_usa_direccion_fija(base):
    from detectame.comparador import direccion_ia
    _libro(base, "clasicos", 120_000)
    _control(base, {"riqueza_lexica": 5.0}, palabras=9_000)  # 27.000 < 30.000
    assert direccion_ia(base, "riqueza_lexica") == "bajo"


def test_ambos_cuenta_las_dos_colas(base_grande):
    [e] = comparar(_metricas(base_grande, longitud_media_frase=0.1), [], [], 300, base_grande)[0]
    assert "tan cortas" in e.texto
    [e] = comparar(_metricas(base_grande, longitud_media_frase=99.0), [], [], 300, base_grande)[0]
    assert "tan largas" in e.texto


def test_traducciones_se_nombra_asi(base_grande):
    _libro(base_grande, "traducida", 40_000)
    v = MEDIOS["variacion_frases"] * 0.5 + 1e-9  # 1 % en cada capa
    [e] = comparar(_metricas(base_grande, variacion_frases=v), [], [], 300, base_grande)[0]
    assert "traducciones 10 de cada 1000" in e.texto


def test_formato_espanol(base_grande):
    [e] = comparar(_metricas(base_grande, longitud_media_frase=0.1), [], [], 300, base_grande)[0]
    assert "de media 0,1 palabras por frase" in e.texto and "ningún párrafo humano las tiene tan cortas" in e.texto
    [e] = comparar(_metricas(base_grande, inicios_repetidos=1.0), [], [], 300, base_grande)[0]
    assert e.texto.startswith("Inicios repetidos. En este párrafo, el 100 % de las veces una frase empieza")


@pytest.mark.parametrize("metrica,bajo,alto", [
    ("variacion_frases", "tienen frases de longitud tan uniforme", None),
    ("riqueza_lexica", "tienen un vocabulario tan poco variado", None),
    ("inicios_repetidos", None, "lo hacen tanto"),
    ("longitud_media_frase", "las tienen tan cortas", "las tienen tan largas"),
])
def test_cada_metrica_y_direccion_es_gramatical(base_grande, metrica, bajo, alto):
    v_bajo = MEDIOS[metrica] * 0.5 + 1e-9  # 3 de 300 párrafos: 1 %
    ev = comparar(_metricas(base_grande, **{metrica: v_bajo}), [], [], 300, base_grande)[0]
    if bajo:
        assert (
            f"En tu base, solo 10 de cada 1000 párrafos humanos {bajo}. "
            "Por capas: clásicos 10 de cada 1000, moderna 10 de cada 1000, tus libros 10 de cada 1000."
        ) in ev[0].texto
    else:
        assert ev == []
    v_alto = MEDIOS[metrica] * (1.5 - 1 / 99) + 1e-9  # 297 de 300: queda el 1 %
    ev = comparar(_metricas(base_grande, **{metrica: v_alto}), [], [], 300, base_grande)[0]
    if alto:
        assert f"En tu base, solo 10 de cada 1000 párrafos humanos {alto}. Por capas:" in ev[0].texto
    else:
        assert ev == []


@pytest.mark.parametrize("p,esperado", [
    (0, "0 %"), (0.04, "menos del 0,1 %"), (0.1, "0,1 %"), (0.44, "0,4 %"), (0.96, "1 %"), (1.0, "1 %"),
    (2.5, "3 %"), (3.4, "3 %"), (96.5, "97 %"),
])
def test_porcentajes(p, esperado):
    from detectame.comparador import _pct
    assert _pct(p) == esperado


@pytest.mark.parametrize("x,dec,esperado", [
    (9, 0, "9"), (1234, 0, "1234"), (9000, 0, "9000"), (12345, 0, "12.345"), (90000, 0, "90.000"),
    (200000, 0, "200.000"), (2.5, 1, "2,5"), (0.125, 2, "0,13"), (1234.5, 1, "1234,5"),
])
def test_numeros_espanoles(x, dec, esperado):
    from detectame.comparador import _num
    assert _num(x, dec) == esperado


def test_cola_singular_plural_menos_de_uno_y_ninguno():
    from detectame.comparador import _cola
    assert _cola(0, "lo hace tanto", "lo hacen tanto") == "En tu base, ningún párrafo humano lo hace tanto."
    assert _cola(0.04, "lo hace tanto", "lo hacen tanto") == "En tu base, menos de 1 de cada 1000 párrafos humanos lo hace tanto."
    assert _cola(0.1, "lo hace tanto", "lo hacen tanto") == "En tu base, solo 1 de cada 1000 párrafos humanos lo hace tanto."
    assert _cola(0.6, "lo hace tanto", "lo hacen tanto") == "En tu base, solo 6 de cada 1000 párrafos humanos lo hacen tanto."
    assert _cola(0.25, "las tiene tan cortas", "las tienen tan cortas") == (
        "En tu base, solo 3 de cada 1000 párrafos humanos las tienen tan cortas."  # 2,5 redondea a 3
    )


def test_capa_vacia_no_aparece_en_el_texto(base_sin_propia):
    v = MEDIOS["variacion_frases"] * 0.5 + 1e-9  # 1 %: hay desglose por capas
    [e] = [e for e in comparar(_metricas(None, variacion_frases=v), [], cargar_rasgos(), 300, base_sin_propia)[0] if e.tipo == "metrica"]
    assert "tus libros" not in e.texto and "moderna" in e.texto and e.percentil_por_capa["propia"] is None


def test_parecido_control(base_grande):
    # Entre los textos de IA, un párrafo así es lo normal: se dice con la cifra de la IA.
    _libro(base_grande, "ia_control", 5_000, valores={"variacion_frases": 0.0})
    [e] = comparar(metricas_uniformes(), [], [], 300, base_grande)[0]
    assert e.parecido_control is True
    assert e.texto.endswith(
        " En cambio, en los textos de IA de tu biblioteca, todos los párrafos tienen frases de longitud tan uniforme."
    )
    assert "capa" not in e.texto.split("Por capas")[-1]


def test_no_parecido_control(base_grande):
    _libro(base_grande, "ia_control", 5_000, valores={"variacion_frases": 0.9})
    [e] = comparar(metricas_uniformes(), [], [], 300, base_grande)[0]
    assert e.parecido_control is False and "IA" not in e.texto and "control" not in e.texto


def test_frase_larguisima_no_se_parece_a_la_ia_aunque_este_mas_cerca_de_su_mediana(base_grande):
    # Cervantes, 95 palabras por frase: la mediana de la IA (18) está algo más cerca que la humana (15),
    # pero ningún párrafo de IA es así; decir que «se parece más a la IA» sería falso (revisión 3, F7).
    _libro(base_grande, "ia_control", 5_000, valores={"longitud_media_frase": 18.0})
    [e] = comparar(_metricas(None, longitud_media_frase=95.0), [], [], 300, base_grande)[0]
    assert e.parecido_control is False
    assert "IA" not in e.texto and "capa" not in e.texto.replace("Por capas", "")


def test_rasgo_habitual_en_la_base_no_es_evidencia(base_donde_no_solo_es_comun):
    c = [Coincidencia("no_solo_sino", Tramo(0, 10, "No solo..."))]
    ev, _ = comparar([], c, cargar_rasgos(), 3000, base_donde_no_solo_es_comun)
    assert ev == []


def test_rasgo_frecuente_es_evidencia(base_donde_no_solo_es_raro):
    c = [Coincidencia("no_solo_sino", Tramo(0, 10, "No solo..."))] * 2
    [e] = comparar([], c, cargar_rasgos(), 300, base_donde_no_solo_es_raro)[0]
    assert e.frecuencia_texto > 3 * e.frecuencia_base and "palabras" in e.texto
    assert "2 veces en 300 palabras" in e.texto and "una vez cada 50.000 palabras" in e.texto


def test_rasgo_ausente_de_la_base(base):
    _libro(base, "clasicos", 250_000, rasgos={"no_solo_sino": 0})
    c = [Coincidencia("no_solo_sino", Tramo(40, 50, "No solo")), Coincidencia("no_solo_sino", Tramo(5, 9, "No s"))]
    [e] = comparar([], c, cargar_rasgos(), 300, base)[0]
    assert e.tramo.inicio == 5 and e.frecuencia_base == 0.0
    assert "en tu base de 250.000 palabras no aparece ni una vez" in e.texto


def test_inicios_repetidos_no_sale_de_coincidencias(base_donde_no_solo_es_raro):
    c = [Coincidencia("inicios_repetidos", Tramo(0, 10, "x"))]
    assert comparar([], c, cargar_rasgos(), 300, base_donde_no_solo_es_raro)[0] == []


def test_traducida_grande_no_mueve_el_percentil_de_titular(base_grande):
    antes = base_grande.percentil("riqueza_lexica", 0.6), base_grande.mediana("riqueza_lexica"), base_grande.palabras()
    antes_f = base_grande.frecuencia("no_solo_sino")
    _libro(base_grande, "traducida", 1_400_000, n_parrafos=100, valores={"riqueza_lexica": 0.0}, rasgos={"no_solo_sino": 999})
    despues = base_grande.percentil("riqueza_lexica", 0.6), base_grande.mediana("riqueza_lexica"), base_grande.palabras()
    assert antes == despues
    assert base_grande.frecuencia("no_solo_sino") == antes_f
    # pero sí cuenta en su propia capa
    assert base_grande.percentil("riqueza_lexica", 0.6, "traducida") == 100.0


# --- Redacción con el detalle de las frases --------------------------------------------

from detectame.metricas import DetalleFrases  # noqa: E402


def _detalle(**cambios):
    d = dict(frases=6, repeticiones=3, palabra_repetida="Ella", dialogo_excluido=False, min_palabras=3,
             max_palabras=5, parrafos=1, medibles=tuple(METRICAS), longitudes=(3, 4, 5, 3, 4, 5))
    d.update(cambios)
    return DetalleFrases(**d)


def _con_detalle(detalle, **cambios):
    return [MetricasParrafo(Tramo(0, 300, "x" * 300), 300, dict(MEDIOS, **cambios), detalle)]


def test_inicios_con_recuento_y_palabra(base_grande):
    [e] = comparar(_con_detalle(_detalle(), inicios_repetidos=1.0), [], [], 300, base_grande)[0]
    assert e.texto.startswith(
        "Inicios repetidos. En este párrafo, 3 de sus 6 frases empiezan con la misma palabra que la anterior "
        "(«Ella…»). En tu base, ningún párrafo humano lo hace tanto."
    )


def test_inicios_una_repeticion_singular_y_fragmento(base_grande):
    d = _detalle(repeticiones=1, parrafos=3, dialogo_excluido=True)
    [e] = comparar(_con_detalle(d, inicios_repetidos=1.0), [], [], 300, base_grande)[0]
    assert "En este fragmento, sin contar el diálogo, 1 de sus 6 frases empieza con la misma palabra" in e.texto


def test_metrica_no_medible_no_da_evidencia(base_grande):
    d = _detalle(medibles=("riqueza_lexica",))
    assert comparar(_con_detalle(d, inicios_repetidos=1.0, longitud_media_frase=0.1), [], [], 300, base_grande)[0] == []


def test_longitud_corta_sin_dialogo(base_grande):
    d = _detalle(dialogo_excluido=True)
    [e] = comparar(_con_detalle(d, longitud_media_frase=4.4), [], [], 300, base_grande)[0]
    assert e.texto.startswith(
        "Frases muy cortas. Este párrafo tiene de media 4,4 palabras por frase, sin contar el diálogo. "
        "En tu base, ningún párrafo humano las tiene tan cortas."
    )


def test_variacion_uniforme_dice_el_rango(base_grande):
    [e] = comparar(_con_detalle(_detalle(), variacion_frases=0.0), [], [], 300, base_grande)[0]
    assert "En este párrafo, todas sus frases miden entre 3 y 5 palabras." in e.texto
    d = _detalle(longitudes=(8, 8, 8, 8, 8, 8, 8, 8, 8, 30))
    [e] = comparar(_con_detalle(d, variacion_frases=0.0), [], [], 300, base_grande)[0]
    assert "9 de sus 10 frases miden 8 palabras." in e.texto
    assert "0,0" not in e.texto  # no se expone el coeficiente


def test_vocabulario_sin_coeficiente(base_grande):
    [e] = comparar(_con_detalle(_detalle(), riqueza_lexica=0.0), [], [], 300, base_grande)[0]
    assert e.texto.startswith("Vocabulario poco variado. Este párrafo repite mucho las mismas palabras. En tu base,")
    assert "0,0" not in e.texto


def test_una_sola_capa_sin_desglose(base_donde_no_solo_es_comun):
    [e] = comparar(_metricas(None, riqueza_lexica=0.0), [], [], 300, base_donde_no_solo_es_comun)[0]
    assert "Por capas" not in e.texto
    assert e.texto.endswith("ningún párrafo humano tiene un vocabulario tan poco variado.")


def test_uno_de_cada_mil_en_singular(base):
    _libro(base, "clasicos", 250_000, n_parrafos=1000)
    v = MEDIOS["riqueza_lexica"] * 0.5 + 1e-9  # 1 de 1000
    [e] = comparar(_metricas(None, riqueza_lexica=v), [], [], 300, base)[0]
    assert e.texto.endswith("En tu base, solo 1 de cada 1000 párrafos humanos tiene un vocabulario tan poco variado.")


def test_menos_de_uno_de_cada_mil(base):
    _libro(base, "clasicos", 250_000, n_parrafos=2500)
    v = MEDIOS["riqueza_lexica"] * 0.5 + 1e-9  # 1 de 2500: 0,4 por mil
    [e] = comparar(_metricas(None, riqueza_lexica=v), [], [], 300, base)[0]
    assert "En tu base, menos de 1 de cada 1000 párrafos humanos tiene un vocabulario tan poco variado." in e.texto


def test_desde_el_texto_real_no_cuenta_articulos(base_grande):
    from detectame.metricas import calcular_metricas
    t = "La casa era vieja. La puerta crujía. La luz no llegaba. La calle dormía. La noche caía."
    ev = comparar(calcular_metricas(t, 1000), [], [], 300, base_grande)[0]
    assert not [e for e in ev if e.clave == "inicios_repetidos"]


# --- Empates en el lado alto (revisión 3, F11) -----------------------------------------

def _con_empate_arriba(base, valor=0.5, empatados=3):
    """1000 párrafos humanos; los `empatados` más altos de inicios_repetidos valen exactamente `valor`."""
    _libro(base, "clasicos", 250_000, n_parrafos=1000)
    with base._con:
        base._con.execute(
            "UPDATE parrafos SET inicios_repetidos = ? WHERE id IN "
            "(SELECT id FROM parrafos ORDER BY inicios_repetidos DESC LIMIT ?)", (valor, empatados),
        )
    base._cache.clear()


def test_empates_cuentan_en_el_lado_alto(base):
    _con_empate_arriba(base)
    [e] = comparar(_metricas(None, inicios_repetidos=0.5), [], [], 300, base)[0]
    assert e.texto.endswith("En tu base, solo 3 de cada 1000 párrafos humanos lo hacen tanto.")


def test_empates_en_el_lado_alto_pueden_quitar_la_rareza(base):
    _con_empate_arriba(base, empatados=20)  # 2 %: ya no es del 1 % más raro
    assert comparar(_metricas(None, inicios_repetidos=0.5), [], [], 300, base)[0] == []


def test_lado_alto_es_simetrico_al_bajo(base):
    _libro(base, "clasicos", 250_000, n_parrafos=1000)
    assert base.percentil_desde_arriba("inicios_repetidos", 1e9) == 0.0
    assert base.percentil_desde_arriba("inicios_repetidos", -1e9) == 100.0
    vals = sorted(r[0] for r in base._con.execute("SELECT inicios_repetidos FROM parrafos"))
    assert base.percentil_desde_arriba("inicios_repetidos", vals[-1]) == pytest.approx(0.1)
    assert base.percentil("inicios_repetidos", vals[0]) == pytest.approx(0.1)


# --- Una sola aparición no es indicio (revisión 3, F6) ---------------------------------

def test_una_sola_aparicion_de_un_rasgo_raro_no_es_evidencia(base):
    from detectame.comparador import MIN_APARICIONES_RASGO
    assert MIN_APARICIONES_RASGO == 2
    _libro(base, "clasicos", 2_680_000, rasgos={"afirmaciones_grandilocuentes": 19})  # «sin duda alguna»: una vez cada 141.000
    c = [Coincidencia("afirmaciones_grandilocuentes", Tramo(0, 15, "sin duda alguna"))]
    assert comparar([], c, cargar_rasgos(), 786, base)[0] == []


def test_una_sola_aparicion_de_un_rasgo_ausente_tampoco(base):
    _libro(base, "clasicos", 250_000, rasgos={"no_solo_sino": 0})
    c = [Coincidencia("no_solo_sino", Tramo(0, 7, "No solo"))]
    assert comparar([], c, cargar_rasgos(), 300, base)[0] == []


def test_dos_apariciones_siguen_necesitando_el_triple(base_donde_no_solo_es_comun):
    c = [Coincidencia("no_solo_sino", Tramo(0, 7, "No solo"))] * 2  # 2 en 30.000 palabras, menos que en la base
    assert comparar([], c, cargar_rasgos(), 30_000, base_donde_no_solo_es_comun)[0] == []


# --- Dirección desde la IA solo con una diferencia clara (revisión 3, F8) ---------------------

def test_diferencia_minima_con_el_control_usa_la_direccion_fija(base_grande):
    from detectame.comparador import direccion_ia
    # Humanos: variación de 0,3 a 0,9 (mediana 0,6; cuartiles 0,45 y 0,75). IA: 0,63, apenas por encima.
    _control(base_grande, {"variacion_frases": 0.63, "longitud_media_frase": 15.5})
    assert direccion_ia(base_grande, "variacion_frases") == "bajo"
    assert direccion_ia(base_grande, "longitud_media_frase") == "ambos"


def test_diferencia_clara_con_el_control_fija_la_direccion(base_grande):
    from detectame.comparador import DIFERENCIA_MINIMA_DIRECCION, direccion_ia
    assert DIFERENCIA_MINIMA_DIRECCION == 0.25
    _control(base_grande, {"variacion_frases": 0.7, "longitud_media_frase": 12.0})  # 0,1 > 0,3 / 4; 3 > 7,5 / 4
    assert direccion_ia(base_grande, "variacion_frases") == "alto"
    assert direccion_ia(base_grande, "longitud_media_frase") == "bajo"


def test_una_sola_aparicion_basta_si_en_una_base_grande_casi_nunca_aparece(base):
    from detectame.comparador import PALABRAS_BASE_RASGO_UNICO, RASGO_UNICO_POR_MILLON
    assert (PALABRAS_BASE_RASGO_UNICO, RASGO_UNICO_POR_MILLON) == (1_000_000, 1.0)
    _libro(base, "clasicos", 2_680_000, rasgos={"cabe_destacar": 0, "tapiz_y_metaforas_huecas": 2})
    c = [Coincidencia("cabe_destacar", Tramo(0, 13, "cabe destacar"))]
    [e] = comparar([], c, cargar_rasgos(), 609, base)[0]
    assert "aparece una vez en 609 palabras; en tu base de 2.680.000 palabras no aparece ni una vez." in e.texto
    c = [Coincidencia("tapiz_y_metaforas_huecas", Tramo(0, 5, "tapiz"))]  # 1 cada 1.340.000: también
    assert len(comparar([], c, cargar_rasgos(), 609, base)[0]) == 1
