import pytest

from detectame.metricas import cargar_rasgos
from detectame.voz import PerfilVoz, muestras_propias, perfil_de_voz, textos_propios, vocabulario

RASGOS = cargar_rasgos()

_PROPIOS = [
    "El jefe llamó a Antonio a su despacho a las nueve en punto, y Antonio fue arrastrando los pies por el pasillo "
    "como quien va al dentista sin cita. En el despacho olía a café recalentado y a ambición de segunda mano, "
    "y el jefe tenía la cara de los lunes aunque era jueves.",
    "—¿Sabe usted por qué le he llamado? —preguntó el jefe, que siempre preguntaba lo que ya sabía para ver si "
    "los demás también lo sabían, una costumbre que había heredado de su padre, notario, y de su abuelo, que fue "
    "inquisidor a media jornada.",
    "Mi tía Remedios criaba gallinas en el balcón de un sexto piso y les leía a Machado por las tardes, porque "
    "decía que así ponían huevos con más sentimiento. Las vecinas no estaban de acuerdo, pero las gallinas sí, "
    "y eso en mi familia siempre ha sido lo importante.",
    "Despacho jefe Antonio.",  # menos de 40 palabras: no cuenta como muestra
    "La tarde no solo era larga, sino también calurosa, y en el pueblo no quedaba nadie con ganas de hablar de "
    "nada que no fuera el calor, que es el único tema en el que todo el mundo está de acuerdo sin haberlo "
    "pensado nunca demasiado.",
]


@pytest.fixture
def base_sin_propia(base_con_dos_capas):
    return base_con_dos_capas


@pytest.fixture
def base_con_propia_en_biblioteca(base_con_dos_capas, tmp_path):
    biblioteca = tmp_path / "biblioteca"
    biblioteca.mkdir(exist_ok=True)
    ruta = biblioteca / "mi novela.txt"
    ruta.write_text("\n\n".join(_PROPIOS), encoding="utf-8")
    base_con_dos_capas.alimentar(ruta, "Yo", "Mi novela", 2024, "propia")
    return base_con_dos_capas


def test_perfil_de_voz_sin_libros_propios(base_sin_propia):
    assert perfil_de_voz(base_sin_propia, RASGOS) is None


def test_perfil_de_voz_con_libros_propios(base_con_propia_en_biblioteca):
    p = perfil_de_voz(base_con_propia_en_biblioteca, RASGOS)
    assert isinstance(p, PerfilVoz)
    assert p.palabras > 150
    assert len(p.longitudes_frase) == 5 and p.longitudes_frase == sorted(p.longitudes_frase)
    assert p.rasgos_por_10000["no_solo_sino"] > 0
    assert "cabe_destacar" in p.rasgos_nunca and "no_solo_sino" not in p.rasgos_nunca
    assert 0 < p.proporcion_dialogo < 1  # un párrafo de diálogo de cinco
    assert p.inicios_frecuentes and all(i == i.lower() for i in p.inicios_frecuentes)


def test_perfil_sin_archivo_usa_solo_lo_de_la_base(base_con_propia_en_biblioteca, tmp_path):
    (tmp_path / "biblioteca" / "mi novela.txt").unlink()
    p = perfil_de_voz(base_con_propia_en_biblioteca, RASGOS)
    assert p is not None and p.longitudes_frase == [] and p.rasgos_por_10000["no_solo_sino"] > 0
    assert muestras_propias(base_con_propia_en_biblioteca, "El jefe llamó a Antonio") == []


def test_muestras_propias_por_vocabulario(base_con_propia_en_biblioteca):
    [m] = muestras_propias(base_con_propia_en_biblioteca, "El jefe llamó a Antonio a su despacho", n=1)
    assert "despacho" in m and len(m.split()) >= 40


def test_muestras_propias_orden_y_numero(base_con_propia_en_biblioteca):
    muestras = muestras_propias(base_con_propia_en_biblioteca, "Las gallinas del balcón de mi tía", n=3)
    assert len(muestras) == 3 and "gallinas" in muestras[0]
    assert all("Despacho jefe Antonio." != m for m in muestras)


def test_muestras_sin_libros_propios(base_sin_propia):
    assert muestras_propias(base_sin_propia, "El jefe llamó a Antonio") == []


def test_textos_propios_y_vocabulario(base_con_propia_en_biblioteca):
    textos = textos_propios(base_con_propia_en_biblioteca)
    assert len(textos) == 1 and "Remedios" in textos[0]
    assert {"remedios", "gallinas", "inquisidor"} <= vocabulario(textos)
