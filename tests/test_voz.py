"""Tests del perfil de voz y muestras propias (spec §7.8)."""

import pytest

from detectame.referencia import BaseReferencia
from detectame.voz import PerfilVoz, muestras_propias, perfil_de_voz
from tests.conftest import texto_de_prueba


@pytest.fixture
def base_sin_propia(tmp_path):
    base = BaseReferencia(tmp_path / "datos" / "base.sqlite")
    ruta = tmp_path / "clasico.txt"
    ruta.write_text(texto_de_prueba(1, parrafos=6), encoding="utf-8")
    base.alimentar(ruta, "Galdós", "Miau", 1888, "clasicos")
    return base


@pytest.fixture
def base_con_propia_en_biblioteca(tmp_path):
    base = BaseReferencia(tmp_path / "datos" / "base.sqlite")
    bib = tmp_path / "biblioteca"
    bib.mkdir()
    p_despacho = (
        "Antonio subió las escaleras despacio y llamó a la puerta del despacho del jefe. "
        "Nadie contestó al principio, pero luego se oyó arrastrar una silla metálica sobre el suelo frío. "
        "El jefe levantó la vista de la carpeta azul y señaló el asiento vacío frente a su escritorio "
        "sin decir una sola palabra de bienvenida."
    )
    p_mar = (
        "Las olas rompían contra el espigón viejo mientras los barcos regresaban al puerto con las redes vacías. "
        "El viento salado levantaba espuma blanca sobre las piedras húmedas y las gaviotas daban vueltas "
        "buscando restos de pescado cerca de la lonja cerrada desde la madrugada."
    )
    p_dialogo = (
        "—No pienso firmar ese papel —dijo Marta sin apartar la mirada de la ventana abierta.\n\n"
        "—Pues tendrás que explicárselo tú misma al inspector cuando venga esta tarde a revisar el archivo."
    )
    p_corto = "Antonio fue al despacho del jefe."  # menos de 40 palabras: debe ignorarse en muestras
    texto = "\n\n".join([p_mar, p_corto, p_despacho, p_dialogo])
    ruta = bib / "novela_propia.txt"
    ruta.write_text(texto, encoding="utf-8")
    base.alimentar(ruta, "Óscar", "Mi novela", 2024, "propia")
    return base


def test_perfil_de_voz_sin_libros_propios(base_sin_propia):
    assert perfil_de_voz(base_sin_propia) is None


def test_perfil_de_voz_con_libros_propios(base_con_propia_en_biblioteca):
    perfil = perfil_de_voz(base_con_propia_en_biblioteca)
    assert isinstance(perfil, PerfilVoz)
    assert perfil.palabras > 100
    assert perfil.longitudes_frase and all(n > 0 for n in perfil.longitudes_frase)
    assert perfil.inicios_frecuentes
    assert 0.0 < perfil.proporcion_dialogo < 1.0
    assert "cabe_destacar" in perfil.rasgos_nunca
    assert perfil.rasgos_por_10000["cabe_destacar"] == 0.0


def test_perfil_de_voz_no_rompe_si_falta_archivo(tmp_path):
    base = BaseReferencia(tmp_path / "datos" / "base.sqlite")
    ruta1 = tmp_path / "borrado.txt"
    ruta1.write_text(texto_de_prueba(10, parrafos=4), encoding="utf-8")
    base.alimentar(ruta1, "Óscar", "Borrado", 2023, "propia")
    ruta1.unlink()

    perfil = perfil_de_voz(base)
    assert perfil is not None
    assert perfil.palabras > 0
    assert perfil.longitudes_frase == []
    assert perfil.proporcion_dialogo == 0.0
    assert "cabe_destacar" in perfil.rasgos_nunca


def test_muestras_propias_por_vocabulario(base_con_propia_en_biblioteca):
    [m] = muestras_propias(base_con_propia_en_biblioteca, "El jefe llamó a Antonio a su despacho", n=1)
    assert "despacho" in m
    assert len(m.split()) >= 40


def test_muestras_propias_ignora_parrafos_cortos_y_sin_propios(base_sin_propia, tmp_path):
    assert muestras_propias(base_sin_propia, "cualquier texto", n=3) == []

    base = BaseReferencia(tmp_path / "datos" / "corta.sqlite")
    ruta = tmp_path / "cortos.txt"
    ruta.write_text("Un párrafo muy corto.\n\nOtro párrafo corto también.", encoding="utf-8")
    base.alimentar(ruta, "Óscar", "Cortos", 2024, "propia")
    assert muestras_propias(base, "párrafo corto", n=3) == []


def test_muestras_propias_tolera_archivo_borrado(base_con_propia_en_biblioteca):
    for lb in base_con_propia_en_biblioteca.libros():
        if lb.capa == "propia":
            from pathlib import Path

            Path(lb.ruta).unlink()
    assert muestras_propias(base_con_propia_en_biblioteca, "Antonio despacho jefe", n=2) == []
