"""Freno al detector propio: con un margen enorme o muchos falsos positivos no da cifra (revisión 3, F2 y F12)."""

from detectame.analisis import analizar
from detectame.detector import Medicion
from detectame.veredicto import FALSOS_POSITIVOS_MAXIMOS, MARGEN_MAXIMO, motivo_no_fiable
from detectame.vista import _veredicto
from tests.test_analisis import DetectorFalso, deps_falsas, parrafos


def _medicion(fp=0.03, margenes=None):
    return Medicion(0.9, fp, None, 0.85, 100, "2026-01-01", 300_000, margenes=margenes)


def _malo():
    d = DetectorFalso(0.15)
    d.medicion = _medicion(0.3498, [[500, 53.5], [1000, 51.3], [2000, 52.6], [5000, 50.4]])
    return d


def test_umbrales():
    assert MARGEN_MAXIMO == 25.0 and FALSOS_POSITIVOS_MAXIMOS == 0.10


def test_detector_con_margen_enorme_y_muchos_falsos_positivos():
    m = _medicion(0.3498, [[500, 53.5], [1000, 51.3]])
    assert motivo_no_fiable(m, 700) == (
        "Tu detector propio aún no es fiable, así que no da cifra: al ponerlo a prueba con tu biblioteca, "
        "tomó por IA el 35 % de los párrafos escritos por personas y, en 1 de cada 10 pruebas, "
        "su cifra se desvió más de 54 puntos."
    )


def test_solo_margen():
    assert motivo_no_fiable(_medicion(0.03, [[500, 30.0]]), 600) == (
        "Tu detector propio aún no es fiable, así que no da cifra: al ponerlo a prueba con tu biblioteca, "
        "en 1 de cada 10 pruebas, su cifra se desvió más de 30 puntos."
    )


def test_solo_falsos_positivos():
    assert motivo_no_fiable(_medicion(0.12, [[500, 20.0]]), 600) == (
        "Tu detector propio aún no es fiable, así que no da cifra: al ponerlo a prueba con tu biblioteca, "
        "tomó por IA el 12 % de los párrafos escritos por personas."
    )


def test_el_margen_que_cuenta_es_el_del_tamano_del_texto():
    m = _medicion(0.03, [[500, 40.0], [5000, 10.0]])
    assert motivo_no_fiable(m, 6000) is None
    assert motivo_no_fiable(m, 700) is not None


def test_detector_fiable_o_sin_medir_no_frena():
    assert motivo_no_fiable(_medicion(0.10, [[500, 25.0]]), 600) is None  # justo en el límite
    assert motivo_no_fiable(_medicion(None, None), 600) is None
    assert motivo_no_fiable(None, 600) is None


def test_rapido_con_detector_no_fiable_no_da_cifra_y_dice_por_que():
    texto = parrafos(n=8, palabras=90)
    inf = analizar(texto, "juez", deps_falsas(texto, detector=_malo()), nivel="rapido")
    v = inf.veredicto
    assert v.porcentaje_ia is None and v.margen is None and inf.predicciones == []
    assert v.detector_no_fiable.startswith("Tu detector propio aún no es fiable")
    assert inf.capitulos[0].porcentaje_ia is None
    vista = _veredicto(v.__dict__)
    assert vista["porcentaje_texto"] is None and vista["margen_texto"] is None
    assert vista["sin_veredicto_texto"] == v.detector_no_fiable
    assert "sin detector entrenado" not in (vista["aviso"] or "")
    assert "±" not in str(vista)


def test_completo_con_pangram_y_detector_no_fiable_manda_pangram_y_lo_avisa():
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "juez", deps_falsas(texto, detector=_malo()))
    assert inf.veredicto.fuente == "pangram" and inf.veredicto.margen is None
    assert inf.veredicto.aviso.startswith("Tu detector propio aún no es fiable")


def test_detector_fiable_sigue_dando_cifra():
    texto = parrafos(n=3, palabras=60)
    d = DetectorFalso(0.8)
    d.medicion = _medicion(0.03, [[500, 12.0]])
    inf = analizar(texto, "juez", deps_falsas(texto, detector=d), nivel="rapido")
    assert inf.veredicto.fuente == "propio" and inf.veredicto.detector_no_fiable is None


def test_pdf_conserva_el_motivo():
    from detectame.informe_pdf import _normalizar_veredicto
    v = _normalizar_veredicto({"fuente": "respaldo", "porcentaje_ia": None, "categoria": "sin veredicto",
                               "detector_no_fiable": "Tu detector propio aún no es fiable."})
    assert v["sin_veredicto_texto"] == "Tu detector propio aún no es fiable."
