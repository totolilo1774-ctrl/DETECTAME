import json
import random
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from sklearn.model_selection import GroupKFold

from detectame import detector as det
from detectame.detector import (
    Contribucion,
    Detector,
    Medicion,
    Prediccion,
    entrenar,
    puede_entrenar,
)
from detectame.metricas import METRICAS, Coincidencia, MetricasParrafo, cargar_rasgos
from detectame.textos import Tramo

# --- fixtures: bases construidas por SQL, sin pasar por texto ---------------------------


def _libro(base, autor, capa, palabras, n_parrafos=0, humano=True, rng=None, anio=1900):
    """Inserta un libro y, si n_parrafos > 0, sus grupos de párrafos con cifras sintéticas."""
    con = base._con
    rng = rng or random.Random(1)
    with con:
        cur = con.execute(
            "INSERT INTO libros (autor, titulo, anio, capa, ruta, palabras, huella) VALUES (?,?,?,?,?,?,?)",
            (autor, f"t{autor}{capa}{palabras}{rng.random()}", anio, capa, "x", palabras, f"h{autor}{capa}{rng.random()}"),
        )
        lid = cur.lastrowid
        for _ in range(n_parrafos):
            if humano:
                v = {
                    "variacion_frases": max(0.05, rng.gauss(0.7, 0.2)),
                    "riqueza_lexica": rng.gauss(0.8, 0.05),
                    "inicios_repetidos": max(0.0, rng.gauss(0.1, 0.08)),
                    "longitud_media_frase": max(4.0, rng.gauss(15, 6)),
                }
            else:
                v = {
                    "variacion_frases": max(0.05, rng.gauss(0.25, 0.05)),
                    "riqueza_lexica": rng.gauss(0.65, 0.04),
                    "inicios_repetidos": max(0.0, rng.gauss(0.4, 0.08)),
                    "longitud_media_frase": rng.gauss(20, 1.5),
                }
            pid = con.execute(
                f"INSERT INTO parrafos (libro_id, palabras, {', '.join(METRICAS)}) VALUES (?, 50, ?, ?, ?, ?)",
                (lid, *(v[m] for m in METRICAS)),
            ).lastrowid
            n = rng.randint(1, 3) if not humano else (1 if rng.random() < 0.03 else 0)
            if n:
                con.execute(
                    "INSERT INTO parrafos_rasgos (libro_id, parrafo_id, rasgo_id, apariciones) VALUES (?,?,?,?)",
                    (lid, pid, "cabe_destacar", n),
                )
    base._cache.clear()


@pytest.fixture
def base_pequena(base):
    _libro(base, "Ana", "clasicos", 50_000)
    return base


@pytest.fixture
def base_grande_dos_fuentes(base):
    _libro(base, "Ana", "clasicos", 120_000)
    _libro(base, "Beto", "moderna", 120_000)
    _libro(base, "ChatGPT", "ia_control", 20_000, humano=False)
    _libro(base, "Gemini", "ia_control", 20_000, humano=False)
    return base


@pytest.fixture
def base_sintetica(base):
    rng = random.Random(7)
    for i, capa in enumerate(["clasicos", "clasicos", "moderna", "moderna", "propia", "propia"]):
        _libro(base, f"H{i}", capa, 34_000, 40, True, rng, anio=1900 if capa == "clasicos" else 2010)
    for fuente in ("ChatGPT", "Gemini", "Claude"):
        _libro(base, fuente, "ia_control", 10_000, 40, False, rng, anio=2024)
    return base  # 204.000 palabras humanas, 30.000 de control


@pytest.fixture
def detector_entrenado(base_sintetica, tmp_path):
    entrenar(base_sintetica, tmp_path / "modelo.joblib")
    return Detector.cargar(tmp_path / "modelo.joblib")


@pytest.fixture
def libro_extra(tmp_path):
    rng = random.Random(3)
    vocab = [f"palabra{i}" for i in range(400)]
    parrafos = [" ".join(rng.choice(vocab) for _ in range(60)) + "." for _ in range(600)]  # 36.000 palabras
    ruta = tmp_path / "extra.txt"
    ruta.write_text("\n\n".join(parrafos), encoding="utf-8")
    return ruta


@pytest.fixture
def espiar_particiones(monkeypatch):
    def espiar(mp):
        vistos = SimpleNamespace(libros_por_particion=[])

        class Espia(GroupKFold):
            def split(self, X, y=None, groups=None):
                g = np.asarray(groups)
                for tr, te in super().split(X, y, groups):
                    vistos.libros_por_particion.append((set(g[tr]), set(g[te])))
                    yield tr, te

        mp.setattr("sklearn.model_selection.GroupKFold", Espia)
        return vistos

    return lambda mp=monkeypatch: espiar(mp)


def _grupo(valores, inicio=0, palabras=50):
    return MetricasParrafo(Tramo(inicio, inicio + 100, "x" * 100), palabras, dict(valores))


def metricas_uniformes():
    return [_grupo({"variacion_frases": 0.2, "riqueza_lexica": 0.64, "inicios_repetidos": 0.45, "longitud_media_frase": 20.0})]


# --- puede_entrenar -------------------------------------------------------------------


def test_no_entrena_sin_datos(base_pequena):
    ok, motivo = puede_entrenar(base_pequena)
    assert not ok and "palabras" in motivo
    assert "150.000" in motivo  # faltan 150.000 palabras humanas


def test_motivo_de_control_con_formato_espanol(base):
    _libro(base, "Ana", "clasicos", 250_000)
    _libro(base, "ChatGPT", "ia_control", 18_000, humano=False)
    ok, motivo = puede_entrenar(base)
    assert not ok and motivo == "Faltan 12.000 palabras de IA de control."


def test_exige_tres_fuentes(base_grande_dos_fuentes):
    ok, motivo = puede_entrenar(base_grande_dos_fuentes)
    assert not ok and "3 IA distintas" in motivo
    assert motivo.startswith("Hacen falta textos de al menos 3 IA distintas; hay 2. ") and "«Editar»" in motivo


def test_exige_dos_libros_por_clase(base):
    _libro(base, "Ana", "clasicos", 250_000)
    for f in ("ChatGPT", "Gemini", "Claude"):
        _libro(base, f, "ia_control", 12_000, humano=False)
    ok, motivo = puede_entrenar(base)
    assert not ok and "al menos 2 libros humanos" in motivo and "hay 1" in motivo


def test_aviso_de_apertura_impide_entrenar(base_sintetica):
    base_sintetica.avisos_apertura.append("Pulsa «Recalcular».")
    ok, motivo = puede_entrenar(base_sintetica)
    assert not ok and "Recalcular" in motivo


def test_base_sintetica_puede_entrenar(base_sintetica):
    assert puede_entrenar(base_sintetica) == (True, "")


def test_entrenar_rechaza_si_no_puede(base_pequena, tmp_path):
    with pytest.raises(ValueError, match="palabras"):
        entrenar(base_pequena, tmp_path / "m.joblib")


# --- entrenamiento y medición ------------------------------------------------------------


def test_separa_textos_sinteticos_y_mide(base_sintetica, tmp_path):
    m = entrenar(base_sintetica, tmp_path / "modelo.joblib")
    assert m.aciertos > 0.9 and 0 <= m.falsos_positivos_humanos < 0.1
    assert m.aciertos_ia > 0.9
    assert m.falsos_positivos_propios is not None and m.falsos_positivos_propios < 0.1
    assert m.grupos == 9 * 40
    assert m.palabras_base == 204_000 + 30_000
    assert (tmp_path / "modelo.json").exists()
    datos = json.loads((tmp_path / "modelo.json").read_text(encoding="utf-8"))
    assert datos["palabras_base"] == 234_000
    assert datos["features"][: len(METRICAS)] == list(METRICAS)
    assert any(f.startswith("rasgo:") for f in datos["features"])
    assert datos["version_sklearn"] and datos["medicion"]["fecha"] == m.fecha


def test_sin_capa_propia_no_hay_tasa_propia(base, tmp_path):
    rng = random.Random(2)
    for i, capa in enumerate(["clasicos", "clasicos", "moderna", "moderna"]):
        _libro(base, f"H{i}", capa, 51_000, 30, True, rng)
    for f in ("ChatGPT", "Gemini", "Claude"):
        _libro(base, f, "ia_control", 10_000, 30, False, rng)
    m = entrenar(base, tmp_path / "m.joblib")
    assert m.falsos_positivos_propios is None


def test_validacion_separa_por_libro(base_sintetica, tmp_path, espiar_particiones):
    vistos = espiar_particiones()
    entrenar(base_sintetica, tmp_path / "m.joblib")
    assert len(vistos.libros_por_particion) == 5
    assert all(not (set(tr) & set(te)) for tr, te in vistos.libros_por_particion)


def test_pesos_equilibran_capas_y_clases():
    capas = ["clasicos"] * 6 + ["moderna"] * 2 + ["ia_control"] * 4
    w = det._pesos_muestra(capas)
    por_capa = {c: sum(x for x, k in zip(w, capas) if k == c) for c in set(capas)}
    assert por_capa["clasicos"] == pytest.approx(por_capa["moderna"])
    assert por_capa["ia_control"] == pytest.approx(por_capa["clasicos"] + por_capa["moderna"])
    assert w.mean() == pytest.approx(1.0)


def test_entrenamiento_determinista(base_sintetica, tmp_path):
    a = entrenar(base_sintetica, tmp_path / "a" / "m.joblib")
    b = entrenar(base_sintetica, tmp_path / "b" / "m.joblib")
    assert (a.aciertos, a.falsos_positivos_humanos) == (b.aciertos, b.falsos_positivos_humanos)


# --- predicción -----------------------------------------------------------------------------


def test_prediccion_explica_con_porcentajes(detector_entrenado):
    [p] = detector_entrenado.predecir(metricas_uniformes(), [], cargar_rasgos())
    assert isinstance(p, Prediccion) and p.probabilidad_ia > 0.5
    assert 1 <= len(p.contribuciones) <= 3
    pesos = [c.peso for c in p.contribuciones]
    assert all(w > 0 for w in pesos)
    assert pesos == sorted(pesos, reverse=True)
    assert sum(pesos) <= 100 + 1e-6
    assert "% IA" in p.texto and "del peso viene de" in p.texto
    assert p.tramo is not None


def test_cabe_destacar_aparece_con_nombre_legible(detector_entrenado):
    rasgos = cargar_rasgos()
    coincidencias = [Coincidencia("cabe_destacar", Tramo(10 + 8 * i, 18 + 8 * i, "cabe")) for i in range(3)]
    [p] = detector_entrenado.predecir(metricas_uniformes(), coincidencias, rasgos)
    nombre = next(r.nombre for r in rasgos if r.id == "cabe_destacar")
    [c] = [c for c in p.contribuciones if c.clave == "rasgo:cabe_destacar"]
    assert nombre == "Fórmulas de énfasis «cabe destacar»"  # comillas latinas, sin anidar
    assert c.nombre == nombre and nombre in p.texto and "««" not in p.texto


def test_prediccion_humana_es_baja(detector_entrenado):
    humano = _grupo({"variacion_frases": 0.9, "riqueza_lexica": 0.85, "inicios_repetidos": 0.02, "longitud_media_frase": 12.0})
    [p] = detector_entrenado.predecir([humano], [], cargar_rasgos())
    assert p.probabilidad_ia < 0.2


def test_features_igual_que_en_entrenamiento(detector_entrenado, base_sintetica):
    """Un grupo y su fila de entrenamiento dan exactamente el mismo vector."""
    X, _, _, _ = base_sintetica.filas_entrenamiento()
    fila = X[0]
    g = _grupo({m: fila[m] for m in METRICAS}, palabras=50)
    # 2 apariciones de cabe_destacar en 50 palabras -> 40 por 1.000
    cs = [Coincidencia("cabe_destacar", Tramo(5, 10, "c")), Coincidencia("cabe_destacar", Tramo(20, 25, "c"))]
    vec = detector_entrenado._vector([g], cs)[0]
    nombres = detector_entrenado._features
    assert nombres == list(X[0].keys())
    assert vec[nombres.index("rasgo:cabe_destacar")] == pytest.approx(40.0)
    assert vec[nombres.index("rasgo:hoy_en_dia")] == 0.0


def test_asigna_coincidencias_al_grupo_donde_empiezan(detector_entrenado):
    g1 = MetricasParrafo(Tramo(0, 100, ""), 50, dict.fromkeys(METRICAS, 0.5))
    g2 = MetricasParrafo(Tramo(110, 200, ""), 50, dict.fromkeys(METRICAS, 0.5))
    cs = [
        Coincidencia("cabe_destacar", Tramo(95, 120, "")),  # empieza en g1
        Coincidencia("cabe_destacar", Tramo(104, 106, "")),  # entre grupos -> siguiente (g2)
        Coincidencia("rasgo_que_no_existe", Tramo(150, 155, "")),  # se ignora
    ]
    v = detector_entrenado._vector([g1, g2], cs)
    i = detector_entrenado._features.index("rasgo:cabe_destacar")
    assert v[0][i] == pytest.approx(20.0) and v[1][i] == pytest.approx(20.0)


def test_sin_empuje_hacia_ia_no_hay_contribuciones(detector_entrenado):
    humano = _grupo({"variacion_frases": 0.9, "riqueza_lexica": 0.85, "inicios_repetidos": 0.0, "longitud_media_frase": 10.0})
    # Con todos los coeficientes a cero ningún rasgo empuja hacia la IA
    detector_entrenado._coef = np.zeros_like(detector_entrenado._coef)
    detector_entrenado._intercepto = 1.0  # por encima del 50 % (por debajo se explica lo que lo aleja de la IA)
    [p] = detector_entrenado.predecir([humano], [], cargar_rasgos())
    assert p.contribuciones == []
    assert p.texto.endswith("IA. Ningún rasgo empuja hacia la IA en este fragmento.")


@pytest.mark.parametrize(
    "contribs, esperado",
    [
        ([("a", "la uniformidad de las frases", 40.0)], "El 40 % del peso viene de la uniformidad de las frases."),
        (
            [("a", "la uniformidad de las frases", 40.0), ("b", "«cabe destacar»", 25.0)],
            "El 40 % del peso viene de la uniformidad de las frases y el 25 % de «cabe destacar».",
        ),
        (
            [("a", "X", 40.0), ("b", "Y", 25.0), ("c", "Z", 15.4)],
            "El 40 % del peso viene de X, el 25 % de Y y el 15 % de Z.",
        ),
    ],
)
def test_gramatica_de_la_frase(contribs, esperado):
    cs = [Contribucion(*c) for c in contribs]
    texto = det._redactar(0.87, cs)
    assert texto == f"87 % IA. {esperado}"


def test_nombre_de_metrica_segun_signo():
    assert det.NOMBRES_METRICAS["variacion_frases"] == ("la variedad de las frases", "la uniformidad de las frases")
    assert det.NOMBRES_METRICAS["riqueza_lexica"][1] == "la pobreza de vocabulario"
    assert det.NOMBRES_METRICAS["inicios_repetidos"][0] == "la abundancia de inicios repetidos"


def _fijar_modelo(detector, coefs, medias=None):
    """Sustituye coeficientes y estandarizador para forzar un caso concreto."""
    detector._coef = np.array([coefs.get(f, 0.0) for f in detector._features])
    detector._intercepto = 0.0
    detector._media = np.array([(medias or {}).get(f, 0.0) for f in detector._features])
    detector._escala = np.ones(len(detector._features))


def test_rasgo_con_coeficiente_negativo_y_sin_coincidencias_no_se_cita(detector_entrenado):
    _fijar_modelo(
        detector_entrenado,
        {"rasgo:cabe_destacar": -2.0, "longitud_media_frase": 0.1},
        {"rasgo:cabe_destacar": 5.0, "longitud_media_frase": 10.0},
    )
    g = _grupo({"variacion_frases": 0, "riqueza_lexica": 0, "inicios_repetidos": 0, "longitud_media_frase": 20.0})
    [p] = detector_entrenado.predecir([g], [], cargar_rasgos())
    assert [c.clave for c in p.contribuciones] == ["longitud_media_frase"]
    assert "cabe destacar" not in p.texto
    assert p.contribuciones[0].nombre == "las frases largas"
    print(p.texto)


def test_metrica_se_nombra_por_el_signo_del_valor(detector_entrenado):
    _fijar_modelo(
        detector_entrenado,
        {"variacion_frases": -1.0, "riqueza_lexica": -1.0},
        {"variacion_frases": 0.5, "riqueza_lexica": 0.5},
    )
    # variación por encima de la media y riqueza por debajo, ambas con coeficiente negativo
    detector_entrenado._intercepto = 1.0  # por encima del 50 %: se explica lo que empuja hacia la IA
    g = _grupo({"variacion_frases": 0.9, "riqueza_lexica": 0.3, "inicios_repetidos": 0, "longitud_media_frase": 0})
    [p] = detector_entrenado.predecir([g], [], cargar_rasgos())
    nombres = {c.clave: c.nombre for c in p.contribuciones}
    # variación alta con coef < 0 empuja hacia lo humano (no se cita); riqueza baja con coef < 0 sí
    assert nombres == {"riqueza_lexica": "la pobreza de vocabulario"}
    assert "uniformidad" not in p.texto
    print(p.texto)


def test_metrica_con_valor_alto_usa_el_nombre_de_alto(detector_entrenado):
    _fijar_modelo(detector_entrenado, {"inicios_repetidos": 1.0}, {"inicios_repetidos": 0.1})
    g = _grupo({"variacion_frases": 0, "riqueza_lexica": 0, "inicios_repetidos": 0.5, "longitud_media_frase": 0})
    [p] = detector_entrenado.predecir([g], [], cargar_rasgos())
    assert [c.nombre for c in p.contribuciones] == ["la abundancia de inicios repetidos"]
    print(p.texto)


@pytest.mark.parametrize(
    "prob, esperado",
    [(0.996, "Más del 99 % IA."), (0.99, "Más del 99 % IA."), (0.004, "Menos del 1 % IA."), (0.0, "Menos del 1 % IA."),
     (0.87, "87 % IA."), (0.985, "99 % IA."), (0.01, "1 % IA."), (0.5, "50 % IA.")],
)
def test_cabeza_acotada(prob, esperado):
    assert det._cabeza(prob) == esperado
    assert not det._redactar(prob, [])[0].islower()


def test_medicion_sin_medir():
    m = Medicion(None, None, None, None, 0, "2026-01-01T00:00:00", 1)
    assert set(m.resumen().values()) == {"sin medir"}
    m2 = Medicion(0.9, 0.03, None, 0.95, 10, "x", 1)
    assert m2.resumen() == {"aciertos": "90 %", "falsos_positivos_humanos": "3 %",
                            "falsos_positivos_propios": "sin medir", "aciertos_ia": "95 %"}


# --- carga y reentreno ------------------------------------------------------------------


def test_cargar_sin_modelo_da_none(tmp_path):
    assert Detector.cargar(tmp_path / "no_existe.joblib") is None


def test_cargar_conserva_la_medicion(detector_entrenado, base_sintetica, tmp_path):
    assert isinstance(detector_entrenado.medicion, Medicion)
    assert detector_entrenado.medicion.aciertos > 0.9


def _pipe_guardado(ruta):
    import joblib

    return joblib.load(ruta)["pipe"]


def test_json_guarda_lo_que_necesita_la_prediccion(base_sintetica, tmp_path):
    import sklearn

    entrenar(base_sintetica, tmp_path / "modelo.joblib")
    datos = json.loads((tmp_path / "modelo.json").read_text(encoding="utf-8"))
    inf = datos["inferencia"]
    n = len(datos["features"])
    assert inf["features"] == datos["features"] and inf["formato"] == det.FORMATO_INFERENCIA
    assert len(inf["media"]) == len(inf["escala"]) == len(inf["coef"]) == n
    assert isinstance(inf["intercepto"], float) and inf["version_sklearn"] == sklearn.__version__


def test_probabilidades_numpy_iguales_a_sklearn(base_sintetica, tmp_path):
    entrenar(base_sintetica, tmp_path / "modelo.joblib")
    detector = Detector.cargar(tmp_path / "modelo.joblib")
    pipe = _pipe_guardado(tmp_path / "modelo.joblib")
    X, _, _, _ = base_sintetica.filas_entrenamiento()
    matriz = np.array([[f[k] for k in detector._features] for f in X])
    rng = np.random.default_rng(0)
    extremos = matriz[:50] * rng.uniform(-30, 30, size=(50, matriz.shape[1]))  # colas: z muy grandes
    for M in (matriz, extremos):
        np.testing.assert_allclose(detector.probabilidades(M), pipe.predict_proba(M)[:, 1], rtol=0, atol=1e-12)


def test_predecir_usa_las_mismas_probabilidades(detector_entrenado):
    g = metricas_uniformes()
    [p] = detector_entrenado.predecir(g, [], cargar_rasgos())
    assert p.probabilidad_ia == pytest.approx(float(detector_entrenado.probabilidades(detector_entrenado._vector(g, []))[0]), abs=1e-15)


def test_cargar_no_importa_sklearn(base_sintetica, tmp_path):
    import subprocess
    import sys

    entrenar(base_sintetica, tmp_path / "modelo.joblib")
    codigo = (
        "import sys; from detectame.detector import Detector; "
        f"d = Detector.cargar(r'{tmp_path / 'modelo.joblib'}'); "
        "print(d is not None, [m for m in ('sklearn', 'scipy', 'joblib') if m in sys.modules])"
    )
    raiz = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=300, cwd=raiz)
    assert r.stdout.strip() == "True []", r.stderr


def _modelo_antiguo(base, tmp_path):
    """Como lo dejaba la versión anterior: joblib + un JSON solo con la medición."""
    entrenar(base, tmp_path / "modelo.joblib")
    ruta_json = tmp_path / "modelo.json"
    datos = json.loads(ruta_json.read_text(encoding="utf-8"))
    del datos["inferencia"]
    ruta_json.write_text(json.dumps(datos), encoding="utf-8")
    return tmp_path / "modelo.joblib"


def test_migra_un_modelo_antiguo_y_escribe_el_json(base_sintetica, tmp_path):
    ruta = _modelo_antiguo(base_sintetica, tmp_path)
    detector, aviso = Detector.abrir(ruta)
    assert aviso is None and detector is not None and detector.medicion.aciertos > 0.9
    assert "inferencia" in json.loads((tmp_path / "modelo.json").read_text(encoding="utf-8"))
    X = np.zeros((3, len(detector._features)))
    np.testing.assert_allclose(detector.probabilidades(X), _pipe_guardado(ruta).predict_proba(X)[:, 1], atol=1e-12)


def test_migra_sin_json(base_sintetica, tmp_path):
    ruta = _modelo_antiguo(base_sintetica, tmp_path)
    (tmp_path / "modelo.json").unlink()
    detector, aviso = Detector.abrir(ruta)
    assert detector is not None and aviso is None and (tmp_path / "modelo.json").exists()


def test_modelo_ilegible_lo_dice(tmp_path):
    (tmp_path / "modelo.joblib").write_bytes(b"esto no es un modelo")
    detector, aviso = Detector.abrir(tmp_path / "modelo.joblib")
    assert detector is None
    assert aviso.startswith("Hay que volver a entrenar el detector: el modelo guardado no se puede leer")
    assert "Entrenar" in aviso


def test_json_danado_sin_joblib_lo_dice(base_sintetica, tmp_path):
    entrenar(base_sintetica, tmp_path / "modelo.joblib")
    (tmp_path / "modelo.joblib").unlink()
    ruta_json = tmp_path / "modelo.json"
    datos = json.loads(ruta_json.read_text(encoding="utf-8"))
    datos["inferencia"]["coef"] = datos["inferencia"]["coef"][:-1]
    ruta_json.write_text(json.dumps(datos), encoding="utf-8")
    detector, aviso = Detector.abrir(tmp_path / "modelo.joblib")
    assert detector is None and "dañado" in aviso


def test_solo_json_basta(base_sintetica, tmp_path):
    """Sin el joblib (o sin scikit-learn), el JSON sigue sirviendo para predecir."""
    entrenar(base_sintetica, tmp_path / "modelo.joblib")
    (tmp_path / "modelo.joblib").unlink()
    detector, aviso = Detector.abrir(tmp_path / "modelo.joblib")
    assert detector is not None and aviso is None


def test_migrar_sin_sklearn_lo_dice(base_sintetica, tmp_path, monkeypatch):
    import builtins

    ruta = _modelo_antiguo(base_sintetica, tmp_path)
    original = builtins.__import__

    def sin_sklearn(nombre, *a, **k):
        if nombre.split(".")[0] in ("sklearn", "joblib"):
            raise ImportError(nombre)
        return original(nombre, *a, **k)

    monkeypatch.setattr(builtins, "__import__", sin_sklearn)
    detector, aviso = Detector.abrir(ruta)
    assert detector is None and "no trae lo necesario" in aviso


def test_sin_modelo_no_hay_aviso(tmp_path):
    assert Detector.abrir(tmp_path / "modelo.joblib") == (None, None)


def test_reentreno_tras_crecer(detector_entrenado, base_sintetica, libro_extra):
    assert not detector_entrenado.necesita_reentreno(base_sintetica)
    base_sintetica.alimentar(libro_extra, "X", "Z", 1950, "clasicos")  # +15 %
    assert detector_entrenado.necesita_reentreno(base_sintetica)


def _cambiar_inferencia(tmp_path, base, **cambios):
    entrenar(base, tmp_path / "modelo.joblib")
    ruta_json = tmp_path / "modelo.json"
    datos = json.loads(ruta_json.read_text(encoding="utf-8"))
    for clave, valor in cambios.items():
        if callable(valor):
            valor(datos["inferencia"])
        else:
            datos["inferencia"][clave] = valor
    ruta_json.write_text(json.dumps(datos), encoding="utf-8")


def test_otra_version_de_medida_obliga_a_reentrenar(base_sintetica, tmp_path):
    from detectame.referencia import VERSION_MEDIDA

    _cambiar_inferencia(tmp_path, base_sintetica, version_medida="1/40")
    assert json.loads((tmp_path / "modelo.json").read_text(encoding="utf-8"))["inferencia"]["version_medida"] != VERSION_MEDIDA
    detector, aviso = Detector.abrir(tmp_path / "modelo.joblib")  # aunque esté el joblib: no se «convierte»
    assert detector is None
    assert aviso.startswith("Hay que volver a entrenar el detector: se entrenó con otra forma de medir")


def test_columna_que_ya_no_existe_obliga_a_reentrenar(base_sintetica, tmp_path):
    def renombrar(inf):
        inf["features"][0] = "metrica_retirada"

    _cambiar_inferencia(tmp_path, base_sintetica, _f=renombrar)
    (tmp_path / "modelo.joblib").unlink()
    detector, aviso = Detector.abrir(tmp_path / "modelo.joblib")
    assert detector is None and "otra forma de medir" in aviso


def test_json_guarda_la_version_de_medida(base_sintetica, tmp_path):
    from detectame.metricas import METRICAS as LISTA
    from detectame.referencia import VERSION_MEDIDA

    entrenar(base_sintetica, tmp_path / "modelo.joblib")
    inf = json.loads((tmp_path / "modelo.json").read_text(encoding="utf-8"))["inferencia"]
    assert inf["version_medida"] == VERSION_MEDIDA and inf["metricas"] == list(LISTA)

# --- Fragmentos con poca probabilidad: lo que lo aleja de la IA (revisión 3, F10) ----------


def test_resultado_humano_explica_lo_que_lo_aleja_de_la_ia(detector_entrenado):
    _fijar_modelo(
        detector_entrenado,
        {"inicios_repetidos": 1.0, "variacion_frases": -1.0},
        {"inicios_repetidos": 0.3, "variacion_frases": 0.5},
    )
    g = _grupo({"variacion_frases": 0.9, "riqueza_lexica": 0, "inicios_repetidos": 0.0, "longitud_media_frase": 0})
    [p] = detector_entrenado.predecir([g], [], cargar_rasgos())
    assert p.probabilidad_ia < 0.5
    assert p.texto == (
        "33 % IA. Lo que más lo aleja de la IA: la variedad de las frases (el 57 % del peso) "
        "y la variedad al empezar las frases (el 43 %)."
    )
    assert "viene de" not in p.texto


def test_resultado_humano_no_cita_lo_que_empuja_hacia_la_ia(detector_entrenado):
    # El caso de la revisión: «Menos del 1 % IA. El 100 % del peso viene de la variedad al empezar las frases».
    _fijar_modelo(detector_entrenado, {"inicios_repetidos": -1.0}, {"inicios_repetidos": 0.3})
    detector_entrenado._intercepto = -5.0
    g = _grupo({"variacion_frases": 0, "riqueza_lexica": 0, "inicios_repetidos": 0.0, "longitud_media_frase": 0})
    [p] = detector_entrenado.predecir([g], [], cargar_rasgos())
    assert p.texto == "Menos del 1 % IA."
    assert p.contribuciones == []


def test_resultado_humano_no_atribuye_a_un_rasgo_de_ia_lo_humano(detector_entrenado):
    # Si el detector aprendió «cabe destacar = humano», no se dice que «cabe destacar» lo aleja de la IA.
    _fijar_modelo(detector_entrenado, {"rasgo:cabe_destacar": -2.0})
    cs = [Coincidencia("cabe_destacar", Tramo(5, 10, "c"))]
    g = _grupo({"variacion_frases": 0, "riqueza_lexica": 0, "inicios_repetidos": 0, "longitud_media_frase": 0})
    [p] = detector_entrenado.predecir([g], cs, cargar_rasgos())
    assert p.probabilidad_ia < 0.5 and "cabe destacar" not in p.texto


def test_detector_de_demostracion_no_se_lee_al_reves():
    from detectame.demo import DetectorDemo
    variado = "Sí. Luego, cuando cayó la tarde sobre el pueblo, salimos todos a la plaza a esperar. No vino nadie."
    [p] = DetectorDemo().predecir([MetricasParrafo(Tramo(0, len(variado), variado), 20, {})], [], [])
    assert p.probabilidad_ia < 0.5
    assert "viene de" not in p.texto and "uniformidad" not in p.texto
    assert "Lo que más lo aleja de la IA: la variedad de las frases" in p.texto
