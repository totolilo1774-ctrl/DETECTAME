import json
import random
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import anthropic
import httpx2
import pytest

from detectame import analisis
from detectame.analisis import Dependencias, TextoCorto, analizar, presupuestar
from detectame.comparador import Evidencia
from detectame.config import Ajustes
from detectame.detector import Medicion, Prediccion
from detectame.metricas import cargar_rasgos
from detectame.textos import Tramo, contar_palabras, trocear

_VOCES = (
    "casa pueblo camino sombra tarde mujer hombre silencio puerta ventana río monte viejo lento oscuro "
    "claro cansado largo triste alegre humo pan vino agua piedra calle plaza niño abuelo carta noche "
    "mañana viento campo fuego libro mesa risa"
).split()

RASGOS = cargar_rasgos()


def parrafo(semilla: int, palabras: int) -> str:
    azar = random.Random(semilla)
    frases, quedan = [], palabras
    while quedan:
        n = min(quedan, azar.choice([6, 9, 12]))
        frases.append(" ".join(azar.choices(_VOCES, k=n)).capitalize() + ".")
        quedan -= n
    return " ".join(frases)


def parrafos(n: int, palabras: int, primero: int = 0) -> str:
    return "\n\n".join(parrafo(primero + i, palabras) for i in range(n))


def _bloque_de(texto_mensaje: str) -> str:
    return texto_mensaje.split("<texto_a_analizar>\n", 1)[1].split("\n</texto_a_analizar>", 1)[0]


class ClaudeFalso:
    """Cliente con la forma de anthropic.Anthropic: cita las 5 primeras palabras de cada bloque."""

    def __init__(self, bloques, falla_en=None, error_api_en=None, sin_hallazgos=False, retrasos=None, lecturas=None):
        self.bloques = bloques
        self.lecturas = lecturas or {}
        self.falla_en = falla_en
        self.error_api_en = error_api_en
        self.sin_hallazgos = sin_hallazgos
        self.retrasos = retrasos or {}
        self.llamadas = 0
        self._cerrojo = threading.Lock()
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        with self._cerrojo:
            self.llamadas += 1
        texto = _bloque_de(kwargs["messages"][0]["content"])
        i = self.bloques.index(texto)
        time.sleep(self.retrasos.get(i, 0))
        if i == self.error_api_en:
            raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))
        if i == self.falla_en:
            return SimpleNamespace(stop_reason="refusal", content=[])
        hallazgos = [] if self.sin_hallazgos else [
            {"cita": " ".join(texto.split()[:5]), "rasgos": [], "explicacion": "Suena plano.", "sugerencia": None, "intensidad": 1}
        ]
        cuerpo = {"lectura_global": self.lecturas.get(i, "mixto"), "resumen": f"Resumen {i}.", "hallazgos": hallazgos}
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(cuerpo))])


class PangramFalso:
    """Falla desde el bloque `falla_desde`. Sin depender de tiempos: un fallo espera a que hayan
    empezado todos los bloques anteriores (lo que cualquier ejecución en orden garantiza) y, si todos
    fallan, a que hayan empezado las HILOS primeras llamadas (barrera)."""

    def __init__(self, bloques, fracciones=None, falla_desde=None):
        self.bloques = bloques
        self.fracciones = fracciones
        self.falla_desde = falla_desde
        self.llamadas = 0
        self._estado = threading.Condition()
        self._iniciados: set[int] = set()
        self._barrera = threading.Barrier(analisis.HILOS) if falla_desde == 0 else None

    def predict(self, texto, model="default"):
        i = self.bloques.index(texto)
        with self._estado:
            self.llamadas += 1
            self._iniciados.add(i)
            self._estado.notify_all()
        if self.falla_desde is not None and i >= self.falla_desde:
            if self._barrera is not None:
                self._barrera.wait(timeout=5)
            with self._estado:
                anteriores = set(range(self.falla_desde))
                assert self._estado.wait_for(lambda: anteriores <= self._iniciados, timeout=5)
            raise ValueError("sin saldo")
        f = self.fracciones[i] if self.fracciones else 0.5
        primera = texto.index(".") + 1
        return {
            "text": texto,
            "fraction_ai": f,
            "fraction_ai_assisted": 0.0,
            "fraction_human": 1 - f,
            "prediction_short": "Mixed",
            "windows": [{"start_index": 0, "end_index": primera, "ai_assistance_score": f, "label": "x", "confidence": "High"}],
        }


class DetectorFalso:
    """Devuelve la misma probabilidad para todos los grupos de un bloque (según la primera palabra)."""

    def __init__(self, probabilidad=0.8):
        self.probabilidad = probabilidad
        self.medicion = Medicion(0.9, 0.03, None, 0.85, 10, "2026-01-01", 300_000)

    def predecir(self, metricas, coincidencias, rasgos):
        p = self.probabilidad
        return [Prediccion(m.tramo, p(m) if callable(p) else p, [], "x") for m in metricas]

    def necesita_reentreno(self, base):
        return False


def base_falsa():
    base = MagicMock()
    base.palabras.return_value = 0
    return base


def deps_falsas(texto, palabras_bloque=100, sin_pangram=False, detector=None, **opciones):
    bloques = [b.texto for b in trocear(texto, palabras_bloque)]
    claude = ClaudeFalso(
        bloques,
        falla_en=opciones.get("claude_falla_en_bloque"),
        error_api_en=opciones.get("claude_error_api_en_bloque"),
        sin_hallazgos=opciones.get("claude_sin_hallazgos", False),
        retrasos=opciones.get("retrasos"),
        lecturas=opciones.get("lecturas"),
    )
    pangram = None if sin_pangram else PangramFalso(
        bloques, fracciones=opciones.get("fracciones"), falla_desde=opciones.get("pangram_falla_desde_bloque")
    )
    ajustes = Ajustes(clave_anthropic="x", clave_pangram=None if sin_pangram else "p", modelo="claude-opus-5-5", palabras_bloque=palabras_bloque)
    return Dependencias(pangram=pangram, claude=claude, ajustes=ajustes, base=base_falsa(), rasgos=RASGOS, detector=detector)


# --- Brief -------------------------------------------------------------------------------

def test_texto_corto():
    with pytest.raises(TextoCorto, match=r"Texto demasiado corto para juzgarlo con fundamento \(mínimo 80 palabras\)\."):
        analizar("Hola.", "corrector", deps_falsas("Hola."))


def test_bloques_y_posiciones_globales():
    texto = parrafos(n=6, palabras=60)
    inf = analizar(texto, "corrector", deps_falsas(texto))
    assert len(inf.hallazgos) == 6 and len(inf.ventanas) == 6
    for h in inf.hallazgos:
        assert texto[h.tramo.inicio:h.tramo.fin] == h.tramo.texto
    for v in inf.ventanas:
        assert texto[v.inicio:v.fin].endswith(".")
    for m in inf.metricas:
        assert texto[m.tramo.inicio:m.tramo.fin] == m.tramo.texto
    assert inf.palabras == 360 and inf.nivel == "completo"


def test_pangram_falla_a_mitad_sin_detector_manda_pangram_parcial():
    texto = parrafos(n=6, palabras=60)
    # Falla desde el bloque 5: los 4 primeros arrancan a la vez antes de cualquier fallo (resultado determinista).
    deps = deps_falsas(texto, pangram_falla_desde_bloque=4, fracciones=[0.9, 0.3, 0.9, 0.3])
    inf = analizar(texto, "juez", deps)
    v = inf.veredicto
    assert v.fuente == "pangram" and v.pangram_parcial
    assert v.porcentaje_ia == pytest.approx(0.6)  # bloques de 60 palabras cada uno
    assert "Pangram analizó 4 de 6 bloques" in v.aviso
    assert len(inf.ventanas) == 4 and inf.ventanas[0].inicio == 0
    assert not any("Pangram no está disponible" in a for a in inf.avisos)


def test_pangram_falla_a_mitad_con_detector_es_segunda_opinion_parcial():
    texto = parrafos(n=6, palabras=60)
    deps = deps_falsas(texto, pangram_falla_desde_bloque=4, fracciones=[0.1] * 4, detector=DetectorFalso(0.9))
    v = analizar(texto, "juez", deps).veredicto
    assert v.fuente == "propio" and v.segunda_opinion == pytest.approx(0.1) and v.pangram_parcial
    assert "Pangram (sobre 4 de 6 bloques)" in v.discrepancia
    assert "Pangram analizó 4 de 6 bloques" in v.aviso


def test_pangram_falla_en_todos_y_deja_de_llamarlo():
    texto = parrafos(n=6, palabras=60)
    deps = deps_falsas(texto, pangram_falla_desde_bloque=0)
    inf = analizar(texto, "juez", deps)
    assert inf.veredicto.fuente == "respaldo" and inf.ventanas == [] and not inf.veredicto.pangram_parcial
    assert any("Pangram no está disponible" in a for a in inf.avisos)
    # Las HILOS primeras ya estaban en marcha; tras el primer fallo no se llama más.
    assert deps.pangram.llamadas == analisis.HILOS


def test_claude_falla_en_un_bloque():
    texto = parrafos(n=6, palabras=60)
    inf = analizar(texto, "corrector", deps_falsas(texto, claude_falla_en_bloque=1))
    [aviso] = [a for a in inf.avisos if a.startswith("El bloque 2 de 6")]
    assert "no lo ha podido leer Claude: Claude ha rechazado analizar este bloque." in aviso
    assert len(inf.hallazgos) == 5
    [f] = inf.bloques_fallidos
    assert (f.bloque, f.servicio) == (2, "Claude") and texto[f.inicio:f.fin] == trocear(texto, 100)[1].texto


def test_error_de_api_de_claude_no_tumba_el_libro():
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "corrector", deps_falsas(texto, claude_error_api_en_bloque=0))
    total = len(trocear(texto, 100))
    assert any(a.startswith(f"El bloque 1 de {total},") and "no hay conexión con Claude" in a for a in inf.avisos)
    assert len(inf.hallazgos) == 2


def test_aviso_dice_por_donde_empieza_el_bloque():
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "corrector", deps_falsas(texto, claude_falla_en_bloque=1))
    segundo = trocear(texto, 100)[1].texto
    inicio = " ".join(segundo.split()[:6])
    assert any(f", que empieza por «{inicio.rstrip('.,;:')}…»," in a for a in inf.avisos)


def test_fallo_inesperado_de_claude_no_tumba_el_analisis(monkeypatch):
    texto = parrafos(n=6, palabras=60)
    original = analisis.verificar
    segundo = trocear(texto, 100)[1].texto

    def verificar_roto(bloque, *a, **k):
        if bloque == segundo:
            raise KeyError("x")
        return original(bloque, *a, **k)

    monkeypatch.setattr(analisis, "verificar", verificar_roto)
    inf = analizar(texto, "corrector", deps_falsas(texto))
    assert len(inf.hallazgos) == 5 and len(inf.ventanas) == 6
    [aviso] = [a for a in inf.avisos if a.startswith("El bloque 2 de 6")]
    assert "error interno del programa" in aviso and "KeyError" not in aviso
    assert [f.bloque for f in inf.bloques_fallidos] == [2]


def test_respuesta_rara_de_pangram_en_un_bloque_no_tumba_el_analisis():
    texto = parrafos(n=4, palabras=60)
    deps = deps_falsas(texto, fracciones=[0.9, 0.9, 0.9, 0.9])
    original = deps.pangram.predict
    tercero = trocear(texto, 100)[2].texto

    def predict(t, model="default"):
        r = original(t, model)
        if t == tercero:
            del r["fraction_ai"]  # respuesta incompleta
        return r

    deps.pangram.predict = predict
    inf = analizar(texto, "juez", deps)
    assert len(inf.hallazgos) == 4 and len(inf.ventanas) == 3
    assert inf.veredicto.pangram_parcial
    [aviso] = [a for a in inf.avisos if a.startswith("El bloque 3 de 4")]
    assert "no lo ha podido leer Pangram" in aviso
    assert [(f.bloque, f.servicio) for f in inf.bloques_fallidos] == [(3, "Pangram")]


def test_sin_fallos_no_hay_bloques_fallidos():
    texto = parrafos(n=3, palabras=60)
    assert analizar(texto, "corrector", deps_falsas(texto)).bloques_fallidos == []


def test_porcentaje_global_ponderado_por_palabras():
    texto = parrafos(n=3, palabras=50)  # bloques de 100 y 50 palabras
    deps = deps_falsas(texto, fracciones=[1.0, 0.0])
    v = analizar(texto, "juez", deps).veredicto
    assert v.fuente == "pangram" and v.porcentaje_ia == pytest.approx(100 / 150)


def test_aviso_de_base_pequena_llega_al_informe_una_vez():
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "corrector", deps_falsas(texto))
    assert inf.avisos.count("Base de referencia pequeña: las comparaciones aún no son fiables.") == 1


def test_evidencias_sin_hallazgo_tambien_se_muestran(monkeypatch):
    def comparar_fijo(metricas, coincidencias, rasgos, palabras, base):
        t = metricas[0].tramo
        return [Evidencia(t, "metrica", "variacion_frases", 0.1, 0.5, {}, None, None, None, "Solo el 1 %.")], []

    monkeypatch.setattr(analisis, "comparar", comparar_fijo)
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "juez", deps_falsas(texto, palabras_bloque=1000, claude_sin_hallazgos=True))
    assert len(inf.evidencias) == 1 and inf.hallazgos == []


def test_evidencias_desplazadas_al_texto_completo(monkeypatch):
    def comparar_fijo(metricas, coincidencias, rasgos, palabras, base):
        t = metricas[0].tramo
        return [Evidencia(t, "metrica", "variacion_frases", 0.1, 0.5, {}, None, None, None, "Solo el 1 %.")], []

    monkeypatch.setattr(analisis, "comparar", comparar_fijo)
    texto = parrafos(n=4, palabras=60)
    inf = analizar(texto, "corrector", deps_falsas(texto))
    assert len(inf.evidencias) == 4
    for e in inf.evidencias:
        assert texto[e.tramo.inicio:e.tramo.fin] == e.tramo.texto
    for h in inf.hallazgos:
        for e in h.evidencias:
            assert texto[e.tramo.inicio:e.tramo.fin] == e.tramo.texto


def test_sin_pangram_no_llama():
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "juez", deps_falsas(texto, sin_pangram=True))
    assert inf.veredicto.fuente == "respaldo" and inf.ventanas == []


def test_lectura_global_ponderada_y_resumen():
    texto = parrafo(0, 30) + "\n\n" + parrafo(1, 100) + "\n\n" + parrafo(2, 30)
    lecturas = {0: "probablemente IA", 1: "probablemente humano", 2: "probablemente IA"}
    inf = analizar(texto, "corrector", deps_falsas(texto, sin_pangram=True, lecturas=lecturas))
    # Dos bloques de 30 palabras dicen IA; uno de 100 dice humano: manda el peso en palabras.
    assert inf.veredicto.lectura_claude == "probablemente humano"
    assert inf.veredicto.categoria == "probablemente humano"
    assert inf.veredicto.aviso.startswith("Sin detector entrenado ni Pangram")


# --- Detector propio --------------------------------------------------------------------

def test_detector_da_el_veredicto_y_predicciones_globales():
    texto = parrafos(n=4, palabras=60)
    deps = deps_falsas(texto, sin_pangram=True, detector=DetectorFalso(0.9))
    inf = analizar(texto, "juez", deps)
    assert inf.veredicto.fuente == "propio" and inf.veredicto.porcentaje_ia == pytest.approx(0.9)
    assert inf.predicciones and all(texto[p.tramo.inicio:p.tramo.fin] == p.tramo.texto for p in inf.predicciones)
    assert inf.veredicto.fiabilidad


# --- Libros completos -----------------------------------------------------------------

def libro(capitulos=3, bloques_por_capitulo=1, palabras=60):
    romanos = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
    partes = []
    for c in range(capitulos):
        partes.append(f"Capítulo {romanos[c]}")
        partes.append(parrafos(bloques_por_capitulo, palabras, primero=100 * c))
    return "\n\n".join(partes)


def test_libro_rapido_no_llama_a_claude_ni_pangram_y_notifica_progreso():
    texto = parrafos(n=20, palabras=90)
    deps = deps_falsas(texto, palabras_bloque=100, detector=DetectorFalso(0.2))
    avances = []
    inf = analizar(texto, "corrector", deps, nivel="rapido", progreso=lambda hechos, total: avances.append((hechos, total)))
    assert deps.claude.llamadas == 0 and deps.pangram.llamadas == 0
    assert avances == [(i, 20) for i in range(1, 21)]
    assert inf.nivel == "rapido" and inf.hallazgos == [] and inf.ventanas == []
    assert inf.veredicto.fuente == "propio" and inf.veredicto.lectura_claude == ""


def test_rapido_sin_detector_lo_dice():
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "juez", deps_falsas(texto), nivel="rapido")
    assert inf.veredicto.fuente == "respaldo"
    assert inf.veredicto.aviso == "Análisis rápido sin detector entrenado: solo hay cifras de comparación."


def test_completo_notifica_progreso_por_bloque():
    texto = parrafos(n=20, palabras=90)
    avances = []
    analizar(texto, "corrector", deps_falsas(texto), progreso=lambda h, t: avances.append((h, t)))
    assert [h for h, _ in avances] == list(range(1, 21)) and {t for _, t in avances} == {20}


def test_hallazgos_en_orden_del_texto_aunque_los_bloques_acaben_desordenados():
    texto = parrafos(n=8, palabras=90)
    deps = deps_falsas(texto, sin_pangram=True, retrasos={0: 0.3, 1: 0.2, 2: 0.1})
    inf = analizar(texto, "corrector", deps)
    inicios = [h.tramo.inicio for h in inf.hallazgos]
    assert len(inicios) == 8 and inicios == sorted(inicios)


def test_capitulos_en_el_informe():
    texto = libro(capitulos=3, bloques_por_capitulo=2)
    deps = deps_falsas(texto, sin_pangram=True, detector=DetectorFalso(lambda m: 0.9 if texto.index(m.tramo.texto) < texto.index("Capítulo II") else 0.1))
    inf = analizar(texto, "corrector", deps)
    assert [c.titulo for c in inf.capitulos] == ["Capítulo I", "Capítulo II", "Capítulo III"]
    assert inf.capitulos[0].porcentaje_ia == pytest.approx(0.9)
    assert inf.capitulos[2].porcentaje_ia == pytest.approx(0.1)
    assert sum(c.hallazgos for c in inf.capitulos) == len(inf.hallazgos)


def test_capitulos_sin_detector_sin_porcentaje():
    texto = parrafos(n=3, palabras=60)
    inf = analizar(texto, "corrector", deps_falsas(texto))
    [cap] = inf.capitulos
    assert cap.porcentaje_ia is None and cap.titulo == "Texto completo" and cap.hallazgos == len(inf.hallazgos)


def test_informe_serializable():
    texto = libro(capitulos=2)
    inf = analizar(texto, "juez", deps_falsas(texto, detector=DetectorFalso(0.5)))
    datos = json.loads(json.dumps(inf.a_dict()))
    assert datos["modo"] == "juez" and datos["capitulos"][0]["titulo"] == "Capítulo I"
    assert datos["veredicto"]["fuente"] == "propio"


# --- Presupuesto ---------------------------------------------------------------------

def test_presupuesto():
    texto = parrafos(n=6, palabras=60)
    ajustes = Ajustes("x", "p", "claude-opus-5-5", 100)
    p = presupuestar(texto, ajustes)
    assert (p.palabras, p.bloques, p.usa_pangram) == (360, 6, True)
    # 360 × 1,6 tokens de entrada a 4 $/M y 6 × 1.500 de salida a 20 $/M, en euros
    esperado_usd = 360 * 1.6 * 4 / 1e6 + 6 * 1500 * 20 / 1e6
    assert p.coste_claude_estimado_eur == pytest.approx(esperado_usd * analisis.EUR_POR_USD)
    assert "aproximad" in p.aviso


def test_presupuesto_rapido_y_sin_pangram():
    texto = parrafos(n=2, palabras=60)
    p = presupuestar(texto, Ajustes("x", None, "claude-opus-5-5", 100), nivel="rapido")
    assert p.coste_claude_estimado_eur == 0 and p.usa_pangram is False


def test_presupuesto_libro_orientativo_menos_de_un_euro():
    texto = parrafos(n=556, palabras=90)  # ≈ 50.000 palabras
    assert presupuestar(texto, Ajustes("x", None, "claude-opus-5-5", 3000)).coste_claude_estimado_eur < 1


def _error_401():
    peticion = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    respuesta = httpx2.Response(401, request=peticion)
    return anthropic.AuthenticationError("invalid x-api-key", response=respuesta, body=None)


class ClaudeSinClave:
    def __init__(self):
        self.llamadas = 0
        self._cerrojo = threading.Lock()
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        with self._cerrojo:
            self.llamadas += 1
        raise _error_401()


def test_clave_de_claude_invalida_corta_el_analisis_con_un_solo_mensaje():
    texto = parrafos(n=40, palabras=60)
    d = deps_falsas(texto, sin_pangram=True)
    d.claude = ClaudeSinClave()
    total = len(trocear(texto, 100))
    with pytest.raises(analisis.ClaveInvalida) as error:
        analizar(texto, "corrector", d)
    assert str(error.value) == analisis.CLAVE_ANTHROPIC_INVALIDA
    assert "Ajustes" in str(error.value) and "401" not in str(error.value)
    assert d.claude.llamadas <= analisis.HILOS < total  # no se insiste bloque a bloque


def test_clave_de_pangram_invalida_se_explica_en_espanol():
    from detectame.pangram_cliente import PangramNoDisponible, analizar_con_pangram

    cliente = SimpleNamespace(predict=lambda *a, **k: (_ for _ in ()).throw(
        ValueError('Error returned by API: [401] {"detail":"Invalid API key"}')))
    with pytest.raises(PangramNoDisponible) as error:
        analizar_con_pangram("hola " * 100, cliente)
    assert "Invalid" not in str(error.value) and "401" not in str(error.value)
    assert "clave de Pangram no es válida" in str(error.value) and "Ajustes" in str(error.value)


# --- Textos cortos (revisión 3, F17) ---------------------------------------------------------

def test_texto_de_menos_de_300_palabras_avisa_que_las_cifras_dicen_poco():
    texto = parrafos(n=2, palabras=60)
    inf = analizar(texto, "juez", deps_falsas(texto), nivel="rapido")
    assert inf.avisos[0] == (
        "Texto corto (120 palabras): con menos de 300 palabras, las cifras de este análisis dicen poco. "
        "Tómalas como una pista, no como una conclusión."
    )


def test_texto_de_300_palabras_o_mas_no_lleva_el_aviso():
    texto = parrafos(n=5, palabras=60)
    inf = analizar(texto, "juez", deps_falsas(texto), nivel="rapido")
    assert not any(a.startswith("Texto corto") for a in inf.avisos)
