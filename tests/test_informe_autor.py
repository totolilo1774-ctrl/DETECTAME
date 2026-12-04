"""PDF: margen y zona gris en el veredicto, variedad del español y el «Informe para el autor»."""

import re

import pytest

from detectame.informe_pdf import generar_pdf
from detectame.metricas import cargar_rasgos
from detectame.vista import vista_informe
from tests.test_informe_pdf import extraer_texto_pdf, informe_ejemplo

RASGOS = cargar_rasgos()


def _dict(porcentaje=0.82, fuente="propio", margen=None, variedad=None, **kw):
    d = vista_informe(informe_ejemplo(porcentaje=porcentaje, fuente=fuente, **kw), RASGOS)
    d["veredicto"]["margen"] = margen
    d["veredicto"]["margen_palabras"] = 500 if margen is not None else None
    if variedad:
        d["variedad"] = variedad
    return d


def _plano(pdf: bytes) -> str:
    return " ".join(extraer_texto_pdf(pdf).split())


def test_veredicto_en_palabras_con_margen_al_lado():
    t = _plano(generar_pdf(_dict(margen=6.0)))
    assert "Muchas señales de IA" in t
    assert "82 % de IA, ± 6 puntos" in t
    assert "9 de cada 10" in t


def test_margen_sin_medir_y_zona_gris():
    t = _plano(generar_pdf(_dict(porcentaje=0.55, margen=None)))
    assert "Sin conclusión clara" in t and "margen sin medir" in t
    assert "no se puede concluir nada" in t


def test_variedad_en_el_pdf():
    t = _plano(generar_pdf(_dict(variedad="rioplatense")))
    assert "Variedad del español: Argentina y Río de la Plata" in t
    # Un valor desconocido no se pinta tal cual.
    assert "marciano" not in _plano(generar_pdf(_dict(variedad="marciano")))


def test_variedad_invalida_no_rompe_y_tipo_incorrecto_se_rechaza():
    d = _dict()
    d["variedad"] = ["es"]
    with pytest.raises(ValueError):
        generar_pdf(d)


# --- Informe para el autor ---------------------------------------------------------------

PALABRAS_QUE_ACUSAN = ("Veredicto", "Pruebas", "Indicios", "sospech", "detectad", "probablemente IA", "culpa",
                       "trampa", "pillar", "desenmascar", "fraude", "plagio")


def test_informe_para_el_autor_tono_neutro_y_contenido():
    d = _dict(margen=6.0, variedad="mx", discrepancia="El detector propio da un 88 % de IA y Pangram un 15 %. "
              "No coinciden: mira las pruebas antes de fiarte de ninguno.", segunda_opinion=0.15)
    t = _plano(generar_pdf(d, para="autor"))
    assert "Informe para el autor" in t
    # Qué se midió, con cifras, margen y fiabilidad.
    assert "Qué se ha medido" in t and "82 % de IA, ± 6 puntos" in t
    assert "Fiabilidad" in t
    # Cada pasaje, con su motivo y sus cifras.
    assert "Pasajes señalados y por qué" in t
    assert "Solo el 0,8 %" in t and "Abre el párrafo con una muletilla" in t
    # Límites y cómo responder.
    assert "Qué significa y qué no" in t
    assert "Cómo puedes responder" in t and "borradores" in t and "versiones" in t
    assert "Variedad del español: México" in t
    for palabra in PALABRAS_QUE_ACUSAN:
        assert not re.search(palabra, t, re.IGNORECASE), palabra


def test_informe_para_el_autor_sin_cifra():
    d = _dict(porcentaje=None, fuente="respaldo", categoria="sin veredicto", hallazgos=[], evidencias=[])
    t = _plano(generar_pdf(d, para="autor"))
    assert "Cómo puedes responder" in t
    assert "No se ha señalado ningún pasaje" in t


def test_destinatario_desconocido():
    with pytest.raises(ValueError):
        generar_pdf(_dict(), para="vecino")


def test_informe_para_el_autor_muestra_avisos_y_jurado_no_contradice_zona_gris():
    d = _dict(porcentaje=0.75, margen=30.0)
    d["avisos"] = ["Base de referencia pequeña: las comparaciones aún no son fiables."]
    t_autor = _plano(generar_pdf(d, para="autor"))
    assert "Base de referencia pequeña" in t_autor
    t_jurado = _plano(generar_pdf(d, para="jurado"))
    assert "Sin conclusión clara" in t_jurado
    assert "Categoría: probablemente IA" not in t_jurado
