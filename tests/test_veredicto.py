from detectame.claude_lector import LecturaVerificada
from detectame.detector import Medicion, Prediccion
from detectame.pangram_cliente import ResultadoPangram
from detectame.textos import Tramo
from detectame.veredicto import FIABILIDAD_SIN_MEDIR, componer_veredicto


def pangram(f, pred=None):
    pred = pred or ("AI" if f >= 0.7 else "Human" if f <= 0.3 else "Mixed")
    return ResultadoPangram(fraccion_ia=f, fraccion_asistida=0.0, fraccion_humana=1 - f, prediccion=pred)


def lectura(g):
    return LecturaVerificada(lectura_global=g, resumen="r", hallazgos=[], descartados=0)


def pred(p, palabras):
    t = " ".join(["palabra"] * palabras)
    return Prediccion(tramo=Tramo(0, len(t), t), probabilidad_ia=p, contribuciones=[], texto=t)


def medicion(fp_h=0.03, fp_p=0.05):
    return Medicion(0.9, fp_h, fp_p, 0.85, 100, "2026-01-01", 300000)


def test_propio_manda_y_pondera_por_palabras():
    v = componer_veredicto([pred(0.9, 30), pred(0.3, 10)], None, lectura("probablemente humano"), None)
    assert v.fuente == "propio"
    assert abs(v.porcentaje_ia - 0.75) < 1e-9
    assert v.categoria == "probablemente IA"
    assert v.segunda_opinion is None and v.discrepancia is None


def test_categorias_del_propio():
    assert componer_veredicto([pred(0.3, 5)], None, lectura("x"), None).categoria == "probablemente humano"
    assert componer_veredicto([pred(0.5, 5)], None, lectura("x"), None).categoria == "mixto"


def test_pangram_solo_segunda_opinion():
    v = componer_veredicto([pred(0.5, 10)], pangram(0.6), lectura("x"), None)
    assert v.fuente == "propio" and v.segunda_opinion == 0.6 and v.discrepancia is None


def test_discrepancia_en_extremos():
    assert componer_veredicto([pred(0.70, 10)], pangram(0.30), lectura("x"), None).discrepancia
    assert componer_veredicto([pred(0.30, 10)], pangram(0.70), lectura("x"), None).discrepancia
    assert componer_veredicto([pred(0.69, 10)], pangram(0.30), lectura("x"), None).discrepancia is None


def test_claude_no_fija_ni_discrepa():
    v = componer_veredicto([pred(0.8, 10)], None, lectura("probablemente humano"), None)
    assert v.discrepancia is None and v.lectura_claude == "probablemente humano"


def test_sin_propio_manda_pangram():
    v = componer_veredicto(None, pangram(0.82, "AI"), lectura("probablemente humano"), None)
    assert v.fuente == "pangram" and v.porcentaje_ia == 0.82
    assert v.categoria == "probablemente IA" and v.segunda_opinion is None and v.discrepancia is None
    assert componer_veredicto([], pangram(0.5, "Mixed"), lectura("x"), None).categoria == "mixto"
    assert componer_veredicto(None, pangram(0.1, "Human"), lectura("x"), None).categoria == "probablemente humano"


def test_respaldo_sin_nada():
    for propio in (None, []):
        v = componer_veredicto(propio, None, lectura("mixto"), None)
        assert v.fuente == "respaldo" and v.porcentaje_ia is None and v.categoria == "mixto"
        assert "fiabilidad" in v.aviso


def test_nota_parcial_va_en_el_aviso():
    v = componer_veredicto(None, None, lectura("mixto"), None, nota_parcial="Pangram analizó 4 de 10 bloques")
    assert "4 de 10" in v.aviso
    v = componer_veredicto(None, pangram(0.5), lectura("mixto"), None, nota_parcial="Pangram analizó 4 de 10 bloques")
    assert "4 de 10" in v.aviso


def test_fiabilidad():
    v = componer_veredicto([pred(0.5, 5)], None, lectura("x"), medicion())
    assert v.fiabilidad == "Este detector confunde el 3 % de los párrafos humanos con IA (el 5 % de los tuyos)."
    v = componer_veredicto([pred(0.5, 5)], None, lectura("x"), medicion(fp_p=None))
    assert v.fiabilidad == "Este detector confunde el 3 % de los párrafos humanos con IA."
    v = componer_veredicto([pred(0.5, 5)], None, lectura("x"), medicion(fp_h=None))
    assert v.fiabilidad == "Este detector todavía no tiene una medición de fiabilidad."
    # Sin detector entrenado no hay medición: se dice claramente en vez de callarlo.
    assert componer_veredicto([pred(0.5, 5)], None, lectura("x"), None).fiabilidad == FIABILIDAD_SIN_MEDIR
    assert "aún no está entrenado" in FIABILIDAD_SIN_MEDIR


def test_fiabilidad_casi_cero_sin_articulo():
    v = componer_veredicto([pred(0.5, 5)], None, lectura("x"), medicion(fp_h=0.0005, fp_p=0.0005))
    assert v.fiabilidad == (
        "Este detector confunde menos del 0,1 % de los párrafos humanos con IA (menos del 0,1 % de los tuyos)."
    )


def test_nota_parcial_no_duplica_puntuacion():
    for nota in ("Pangram analizó 4 de 10 bloques.", "Pangram analizó 4 de 10…", "¿Parcial?", "Aviso!"):
        v = componer_veredicto(None, None, lectura("x"), None, nota_parcial=nota)
        assert v.aviso.endswith(nota) and not v.aviso.endswith(nota[-1] * 2) and ".." not in v.aviso


def test_discrepancia_etiqueta_cifras():
    v = componer_veredicto([pred(0.8, 5)], pangram(0.2), lectura("x"), None)
    assert v.discrepancia == (
        "El detector propio da un 80 % de IA y Pangram un 20 %. No coinciden: mira las pruebas antes de fiarte de ninguno."
    )
    v = componer_veredicto([pred(0.8, 5)], pangram(0.0005), lectura("x"), None)
    assert "Pangram menos del 0,1 %." in v.discrepancia


def test_categoria_coherente_con_la_cifra_mostrada():
    assert componer_veredicto([pred(0.696, 5)], None, lectura("x"), None).categoria == "probablemente IA"
    assert componer_veredicto([pred(0.304, 5)], None, lectura("x"), None).categoria == "probablemente humano"
    assert componer_veredicto([pred(0.696, 5)], pangram(0.304), lectura("x"), None).discrepancia


def test_sin_lectura_de_claude_no_dice_que_claude_leyo():
    aviso = "Análisis rápido sin detector entrenado: solo hay cifras de comparación."
    v = componer_veredicto(None, None, lectura("mixto"), None, sin_claude=aviso)
    assert v.fuente == "respaldo" and v.porcentaje_ia is None
    assert v.aviso == aviso and "Claude" not in v.aviso
    assert v.categoria == "sin veredicto" and v.lectura_claude == ""


def test_sin_lectura_de_claude_con_propio_no_cambia_el_veredicto():
    v = componer_veredicto([pred(0.9, 10)], None, lectura("mixto"), None, sin_claude="x")
    assert v.fuente == "propio" and v.aviso is None and v.lectura_claude == ""


def test_pangram_parcial_como_segunda_opinion():
    v = componer_veredicto([pred(0.9, 10)], pangram(0.1), lectura("x"), None,
                           nota_parcial="Pangram analizó 2 de 3 bloques", pangram_cobertura=(2, 3))
    assert v.fuente == "propio" and v.segunda_opinion == 0.1 and v.pangram_parcial
    assert "Pangram (sobre 2 de 3 bloques)" in v.discrepancia
    assert v.aviso == "Pangram analizó 2 de 3 bloques."


def test_pangram_parcial_como_fuente():
    v = componer_veredicto(None, pangram(0.8, ""), lectura("x"), None,
                           nota_parcial="Pangram analizó 1 de 2 bloques", pangram_cobertura=(1, 2))
    assert v.fuente == "pangram" and v.pangram_parcial and v.categoria == "probablemente IA"


def test_pangram_completo_no_es_parcial():
    v = componer_veredicto([pred(0.9, 10)], pangram(0.1), lectura("x"), None)
    assert not v.pangram_parcial and "de IA y Pangram un 10 %" in v.discrepancia
