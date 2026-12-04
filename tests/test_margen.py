"""Margen de error del veredicto (medido en la validación del detector) y zona gris «Sin conclusión clara»."""

import numpy as np

from detectame.claude_lector import LecturaVerificada
from detectame.detector import Detector, Medicion, Prediccion, _margenes, entrenar
from detectame.textos import Tramo
from detectame.veredicto import componer_veredicto, margen_para
from detectame.vista import _veredicto, recomponer
from tests.test_detector import base_sintetica  # noqa: F401  (fixture)


def lectura():
    return LecturaVerificada(lectura_global="mixto", resumen="", hallazgos=[], descartados=0)


def pred(p, palabras):
    t = " ".join(["palabra"] * palabras)
    return Prediccion(tramo=Tramo(0, len(t), t), probabilidad_ia=p, contribuciones=[], texto=t)


def medicion(margenes=None):
    return Medicion(0.9, 0.03, None, 0.85, 100, "2026-01-01", 300000, margenes=margenes)


# --- Medir el margen al entrenar -----------------------------------------------------------

def test_margenes_por_tamano_de_texto():
    # Dos libros humanos y dos de IA, 200 grupos de 50 palabras cada uno (10.000 palabras por libro).
    n = 200
    libros = np.repeat([1, 2, 3, 4], n)
    y = np.repeat([0, 0, 1, 1], n)
    palabras = np.full(4 * n, 50)
    rng = np.random.default_rng(0)
    prob = np.where(y == 1, 0.8, 0.1) + rng.normal(0, 0.05, 4 * n)
    valido = np.ones(4 * n, dtype=bool)
    m = _margenes(np.clip(prob, 0, 1), y, libros, palabras, valido, tamanos=(500, 2000, 10_000))
    tamanos = [w for w, _ in m]
    # De 10.000 palabras sale un fragmento por libro, dos por clase: no bastan y ese tamaño queda sin medir.
    assert tamanos == [500, 2000]
    # Los humanos salen hacia el 10 % (error ~10 puntos); los de IA hacia el 80 % (error ~20): manda el peor.
    for _, puntos in m:
        assert 17 <= puntos <= 25


def test_sin_ventanas_suficientes_no_hay_margen():
    y = np.array([0, 1])
    m = _margenes(np.array([0.1, 0.9]), y, np.array([1, 2]), np.array([50, 50]), np.array([True, True]))
    assert m is None


def test_entrenar_guarda_los_margenes(base_sintetica, tmp_path):  # noqa: F811
    med = entrenar(base_sintetica, tmp_path / "modelo.joblib")
    assert med.margenes, "con 30.000 palabras de IA hay ventanas de sobra para 500 palabras"
    tamanos = [w for w, _ in med.margenes]
    assert tamanos == sorted(tamanos) and tamanos[0] == 500
    assert all(0 <= p <= 100 for _, p in med.margenes)
    # Se guarda con el modelo y vuelve al cargarlo.
    assert Detector.cargar(tmp_path / "modelo.joblib").medicion.margenes == med.margenes


def test_un_modelo_antiguo_sin_margenes_se_sigue_abriendo():
    datos = {"aciertos": 0.9, "falsos_positivos_humanos": 0.03, "falsos_positivos_propios": None,
             "aciertos_ia": 0.8, "grupos": 10, "fecha": "2026-01-01", "palabras_base": 1}
    assert Medicion(**datos).margenes is None


# --- Elegir el margen para un texto -------------------------------------------------------

def test_margen_para_el_tamano_del_texto():
    m = medicion([[500, 30.0], [2000, 18.0], [10_000, 9.0]])
    assert margen_para(m, 300) == (30.0, 500)  # más corto que el menor tamaño: el de 500
    assert margen_para(m, 2500) == (18.0, 2000)
    assert margen_para(m, 80_000) == (9.0, 10_000)
    assert margen_para(medicion(None), 5000) == (None, None)
    assert margen_para(None, 5000) == (None, None)


def test_veredicto_lleva_el_margen_solo_si_es_del_detector_propio():
    m = medicion([[500, 12.0]])
    v = componer_veredicto([pred(0.9, 600)], None, lectura(), m, palabras=600)
    assert v.margen == 12.0 and v.margen_palabras == 500
    from detectame.pangram_cliente import ResultadoPangram
    v2 = componer_veredicto(None, ResultadoPangram(0.9, 0.0, 0.1, "AI"), lectura(), m, palabras=600)
    assert v2.margen is None


# --- Zona gris y palabras primero ----------------------------------------------------------

def _v(p, margen=None, fuente="propio", categoria="probablemente IA"):
    return _veredicto({"fuente": fuente, "porcentaje_ia": p, "categoria": categoria, "margen": margen,
                       "margen_palabras": 500 if margen is not None else None})


def test_palabras_y_margen_al_lado():
    v = _v(0.9, 6.0)
    assert v["etiqueta"] == "Muchas señales de IA" and v["zona_gris"] is False and v["nivel"] == "alto"
    assert v["margen_texto"] == "± 6 puntos"
    assert "9 de cada 10" in v["margen_nota"] and "500 palabras" in v["margen_nota"]
    v = _v(0.1, 4.0, categoria="probablemente humano")
    assert v["etiqueta"] == "Pocas señales de IA" and v["nivel"] == "bajo"


def test_zona_gris_entre_30_y_70():
    for p in (0.31, 0.5, 0.69):
        v = _v(p, 2.0, categoria="mixto")
        assert v["zona_gris"] and v["etiqueta"] == "Sin conclusión clara" and v["nivel"] == "medio"
    assert not _v(0.70, 2.0)["zona_gris"] and not _v(0.30, 2.0, categoria="probablemente humano")["zona_gris"]


def test_un_margen_que_cruza_la_mitad_tambien_es_zona_gris():
    v = _v(0.75, 30.0)
    assert v["zona_gris"] and v["etiqueta"] == "Sin conclusión clara"
    v = _v(0.2, 35.0, categoria="probablemente humano")
    assert v["zona_gris"]


def test_margen_sin_medir():
    v = _v(0.9, None)
    assert v["margen_texto"] == "margen sin medir"
    assert "Vuelve a entrenar" in v["margen_nota"]
    v = _v(0.9, None, fuente="pangram")
    assert v["margen_texto"] == "margen sin medir" and "Pangram" in v["margen_nota"]
    sin = _veredicto({"fuente": "respaldo", "porcentaje_ia": None, "categoria": "sin veredicto"})
    assert sin["margen_texto"] is None and sin["zona_gris"] is False and sin["etiqueta"] is None


def test_margen_de_un_punto_va_en_singular():
    v = _v(0.9, 1.0)
    assert v["margen_texto"] == "± 1 punto"
    assert "menos de 1 punto." in v["margen_nota"]
    v_chico = _v(0.9, 0.3)
    assert v_chico["margen_texto"] == "± menos de 1 punto"
    assert "menos de 1 punto." in v_chico["margen_nota"]


def test_recomponer_rehace_la_zona_gris():
    texto = "uno dos tres cuatro cinco seis siete ocho nueve diez"
    v = {"fuente": "propio", "porcentaje_ia": 0.9, "categoria": "probablemente IA", "fuente_texto": "detector propio",
         "margen": 5.0, "margen_palabras": 500}
    r = recomponer(texto, [{"inicio": 0, "fin": len(texto), "titulo": ""}],
                   [{"inicio": 0, "fin": len(texto), "probabilidad": 0.5}], v)
    assert r["veredicto"]["zona_gris"] is True and r["veredicto"]["etiqueta"] == "Sin conclusión clara"
    assert r["veredicto"]["margen_texto"] == "± 5 puntos"
    assert r["resumen_libro"]["veredicto_texto"].startswith("Sin conclusión clara · 50 % de IA, ± 5 puntos")
