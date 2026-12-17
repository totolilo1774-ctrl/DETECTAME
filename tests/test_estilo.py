"""«Esto es mi estilo»: las marcas de lo que el autor reconoce como suyo se ocultan; las cifras no cambian."""

from detectame.vista import vista_bloque, vista_informe
from tests.test_vista import RASGOS, TEXTO, evidencia, hallazgo, informe

ESTILO_RASGO = [{"id": "a", "tipo": "rasgo", "clave": "variacion_frases", "nombre": "x"}]


def test_sin_estilo_no_se_oculta_nada():
    d = vista_informe(informe([hallazgo(0, 24, rasgos=["no_solo_sino"])], evidencias=[evidencia(25, 54)]), RASGOS)
    assert len(d["marcas"]) == 2 and d["marcas_ocultas"] == 0
    assert d["marcas"][0]["claves"] == ["no_solo_sino"]


def test_se_oculta_la_marca_si_todos_sus_motivos_son_estilo():
    inf = informe([hallazgo(0, 24, rasgos=["no_solo_sino"])], evidencias=[evidencia(25, 54)])
    d = vista_informe(inf, RASGOS, estilo=ESTILO_RASGO)
    assert [m["tipo"] for m in d["marcas"]] == ["hallazgo"] and d["marcas_ocultas"] == 1
    assert [m["id"] for m in d["marcas"]] == [0]  # ids seguidos tras quitar
    # El veredicto (las cifras) no cambia.
    assert d["veredicto"]["porcentaje_ia"] == vista_informe(inf, RASGOS)["veredicto"]["porcentaje_ia"]


def test_un_hallazgo_con_otro_motivo_sigue_a_la_vista():
    e = evidencia(0, 24)
    inf = informe([hallazgo(0, 24, evidencias=[e], rasgos=["no_solo_sino"])], evidencias=[e])
    d = vista_informe(inf, RASGOS, estilo=ESTILO_RASGO)
    assert len(d["marcas"]) == 1 and d["marcas_ocultas"] == 0


def test_por_expresion_literal():
    expresion = [{"id": "b", "tipo": "expresion", "texto": TEXTO[0:24].lower()}]
    d = vista_informe(informe([hallazgo(0, 24)]), RASGOS, estilo=expresion)
    assert d["marcas"] == [] and d["marcas_ocultas"] == 1


def test_en_el_bloque_reanalizado():
    d = vista_bloque(TEXTO, [], [evidencia(25, 54)], [], [], RASGOS, estilo=ESTILO_RASGO)
    assert d["marcas"] == [] and d["marcas_ocultas"] == 1
