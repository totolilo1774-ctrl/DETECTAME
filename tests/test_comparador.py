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
    assert e.clave == "variacion_frases" and e.percentil <= 5 and "%" in e.texto and "clásicos" in e.texto
    assert "uniforme" in e.texto and "tus libros" in e.texto and e.texto.startswith("Variación de la longitud")
    assert e.parecido_control is None  # sin capa de control


def test_metrica_alta_usa_el_complemento(base_grande):
    [e] = comparar(_metricas(base_grande, riqueza_lexica=5.0), [], [], 300, base_grande)[0]
    assert e.percentil == 100.0 and "variado" not in e.texto and "rico en vocabulario" in e.texto
    assert "Solo el 0 %" in e.texto


def test_formato_espanol(base_grande):
    [e] = comparar(_metricas(base_grande, longitud_media_frase=0.1), [], [], 300, base_grande)[0]
    assert "0,1 palabras" in e.texto and "de frases cortas" in e.texto
    [e] = comparar(_metricas(base_grande, inicios_repetidos=0.0), [], [], 300, base_grande)[0]
    assert "Solo el 0 %" in e.texto and "inicios" not in e.texto.lower() or "Frases que empiezan" in e.texto


def test_capa_vacia_no_aparece_en_el_texto(base_sin_propia):
    [e] = [e for e in comparar(metricas_uniformes(), [], cargar_rasgos(), 300, base_sin_propia)[0] if e.tipo == "metrica"]
    assert "tus libros" not in e.texto and "moderna" in e.texto and e.percentil_por_capa["propia"] is None


def test_parecido_control(base_grande):
    _libro(base_grande, "ia_control", 5_000, valores={"variacion_frases": 0.01})
    [e] = comparar(metricas_uniformes(), [], [], 300, base_grande)[0]
    assert e.parecido_control is True and e.texto.endswith(" Se parece más a la capa de IA de control que a la humana.")


def test_no_parecido_control(base_grande):
    _libro(base_grande, "ia_control", 5_000, valores={"variacion_frases": 0.9})
    [e] = comparar(metricas_uniformes(), [], [], 300, base_grande)[0]
    assert e.parecido_control is False and "control" not in e.texto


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
