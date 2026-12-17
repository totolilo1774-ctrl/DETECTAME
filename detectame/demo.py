"""Modo demostración (`DETECTAME_FALSO=1`): Claude, Pangram y detector de mentira.

Sirven para recorrer la página de punta a punta sin claves ni red. Las cifras y explicaciones
son de prueba, pero tienen la forma exacta de las reales: Claude cita frases que existen en el
texto, Pangram devuelve ventanas por párrafo y el detector explica con sus rasgos.
"""

import json
import re
import statistics
from datetime import datetime
from types import SimpleNamespace

from detectame.detector import Contribucion, Medicion, Prediccion, _redactar, _redactar_humano
from detectame.formato import entre_comillas
from detectame.metricas import buscar_rasgos, cargar_rasgos
from detectame.textos import contar_palabras, dividir_en_frases, dividir_en_parrafos

MAX_HALLAZGOS = 4
MAX_RASGOS = 2  # deja sitio a hallazgos sin rasgo de la lista (opinión del modelo)


def _minuscula(t: str) -> str:
    return t if t.startswith("«") else t[:1].lower() + t[1:]


def _bloque_del_mensaje(contenido: str) -> str:
    return contenido.split("<texto_a_analizar>\n", 1)[1].split("\n</texto_a_analizar>", 1)[0]


def _etiqueta_del_mensaje(contenido: str, etiqueta: str) -> str:
    return contenido.split(f"<{etiqueta}>\n", 1)[1].split(f"\n</{etiqueta}>", 1)[0]


def _cap(palabras: list[str]) -> str:
    if not palabras:
        return ""
    primera = palabras[0]
    primera = primera[0].upper() + primera[1:] if primera else primera
    return " ".join([primera, *palabras[1:]])


def _quitar_rasgos(texto: str, rasgos) -> str:
    coinc = buscar_rasgos(texto, rasgos)
    if not coinc:
        return texto
    partes, pos = [], 0
    for c in coinc:
        if c.tramo.inicio >= pos:
            partes.append(texto[pos:c.tramo.inicio])
            pos = c.tramo.fin
    partes.append(texto[pos:])
    return " ".join("".join(partes).split())


def _alternativas_demo(fragmento: str, rasgos) -> list[str]:
    """Genera 4 variantes naturales con ritmo variado (frases cortas y largas) y sin rasgos de IA."""
    limpio = _quitar_rasgos(fragmento, rasgos) or fragmento
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+", limpio)
    if len(palabras) < 5:
        base = _cap(palabras) if palabras else "Así ocurrió"
        return [f"Sí. {base}.", f"Fue así. {base}.", f"Cierto. {base}.", f"{base}. Tal cual."]

    def unir_cortes(cortes: list[int]) -> str:
        frases = []
        ant = 0
        for idx in cortes:
            if ant < idx < len(palabras):
                frases.append(_cap(palabras[ant:idx]) + ".")
                ant = idx
        if ant < len(palabras):
            frases.append(_cap(palabras[ant:]) + ".")
        return " ".join(frases)

    n = len(palabras)
    candidatas = [
        unir_cortes([2]),
        unir_cortes([1, n - 2]) if n >= 6 else unir_cortes([1]),
        unir_cortes([3]),
        unir_cortes([n - 2]),
    ]
    # Asegurar que ninguna quede con algún rasgo tras la recomposición.
    return [_quitar_rasgos(c, rasgos) or c for c in candidatas]


def _uniformidad(texto: str) -> float:
    """0 = frases de longitudes muy distintas; 1 = todas iguales."""
    longitudes = [contar_palabras(f.texto) for f in dividir_en_frases(texto)]
    if len(longitudes) < 2 or not statistics.mean(longitudes):
        return 0.5
    cv = statistics.pstdev(longitudes) / statistics.mean(longitudes)
    return max(0.05, min(0.95, 1 - cv))


class ClaudeDemo:
    """Forma de `anthropic.Anthropic` (solo `beta.messages.create`)."""

    def __init__(self):
        self._rasgos = cargar_rasgos()
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        contenido = kwargs["messages"][0]["content"]
        if "<texto_a_analizar>" not in contenido:
            if "<original>" in contenido and "<alternativa>" in contenido:
                cuerpo = {
                    "significado": True,
                    "espanol_natural": True,
                    "sin_rebuscadas": True,
                    "registro_y_humor": True,
                }
                return SimpleNamespace(
                    stop_reason="end_turn",
                    content=[SimpleNamespace(type="text", text=json.dumps(cuerpo, ensure_ascii=False))],
                )
            if "<fragmento>" in contenido:
                fragmento = _etiqueta_del_mensaje(contenido, "fragmento")
                cuerpo = {"alternativas": _alternativas_demo(fragmento, self._rasgos)}
                return SimpleNamespace(
                    stop_reason="end_turn",
                    content=[SimpleNamespace(type="text", text=json.dumps(cuerpo, ensure_ascii=False))],
                )
        texto = _bloque_del_mensaje(contenido)
        juez = "Modo: juez" in contenido
        frases = [f for f in dividir_en_frases(texto) if contar_palabras(f.texto) >= 4]
        nombres = {r.id: r.nombre for r in self._rasgos}
        hallazgos, citadas = [], set()

        def frase_de(posicion: int):
            return next((f for f in frases if f.inicio <= posicion < f.fin), None)

        for c in buscar_rasgos(texto, self._rasgos):
            f = frase_de(c.tramo.inicio)
            if f is None or f.inicio in citadas or len(hallazgos) >= MAX_RASGOS:
                continue
            citadas.add(f.inicio)
            hallazgos.append({
                "cita": f.texto, "rasgos": [c.rasgo_id], "intensidad": 2,
                "explicacion": f"La frase tira de un rasgo de la lista ({_minuscula(entre_comillas(nombres[c.rasgo_id]))}), "
                               "un giro que las máquinas repiten sin necesidad.",
                "sugerencia": None if juez else "Quita el giro y di lo mismo con tus palabras.",
            })
        largas = sorted((f for f in frases if f.inicio not in citadas), key=lambda f: -contar_palabras(f.texto))
        if largas:
            f = largas[0]
            citadas.add(f.inicio)
            hallazgos.append({
                "cita": f.texto, "rasgos": [], "intensidad": 3,
                "explicacion": "Encadena subordinadas con un ritmo demasiado regular, sin un tropiezo ni un cambio de tono.",
                "sugerencia": None if juez else "Parte la frase y deja que alguna quede coja.",
            })
        if len(largas) > 2:
            f = largas[len(largas) // 2]
            hallazgos.append({
                "cita": f.texto, "rasgos": [], "intensidad": 1,
                "explicacion": "Suena correcta pero intercambiable: podría estar en cualquier otro texto.",
                "sugerencia": None if juez else "Busca un detalle concreto que solo pondrías tú.",
            })
        cuerpo = {
            "lectura_global": "mixto",
            "resumen": "Lectura de demostración: las explicaciones no vienen de Claude.",
            "hallazgos": hallazgos[:MAX_HALLAZGOS],
        }
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(cuerpo, ensure_ascii=False))])


class PangramDemo:
    """Forma de `PangramText`: una ventana por párrafo, puntuada por la uniformidad de sus frases."""

    def predict(self, texto: str, model: str = "default") -> dict:
        ventanas, total, pesado = [], 0, 0.0
        for p in dividir_en_parrafos(texto):
            puntuacion = round(_uniformidad(p.texto), 2)
            palabras = contar_palabras(p.texto)
            total += palabras
            pesado += puntuacion * palabras
            ventanas.append({"start_index": p.inicio, "end_index": p.fin, "ai_assistance_score": puntuacion,
                             "label": "demo", "confidence": "Medium"})
        f = pesado / total if total else 0.5
        corta = "AI" if f >= 0.7 else "Human" if f <= 0.3 else "Mixed"
        return {"text": texto, "fraction_ai": f, "fraction_ai_assisted": 0.0, "fraction_human": 1 - f,
                "prediction_short": corta, "windows": ventanas}


class DetectorDemo:
    """Forma de `Detector`: la probabilidad sale de la uniformidad de las frases."""

    def __init__(self):
        self.medicion = Medicion(0.91, 0.04, 0.02, 0.88, 120, datetime.now().isoformat(timespec="seconds"), 250_000)

    def necesita_reentreno(self, base) -> bool:
        return False

    def predecir(self, metricas, coincidencias, rasgos):
        resultado = []
        for m in metricas:
            p = _uniformidad(m.tramo.texto)
            if p < 0.5:  # como el detector de verdad: por debajo de la mitad, lo que lo aleja de la IA
                contribuciones = [Contribucion("variacion_frases", "la variedad de las frases", 70.0)]
                resultado.append(Prediccion(m.tramo, p, contribuciones, _redactar_humano(p, contribuciones)))
                continue
            contribuciones = [
                Contribucion("variacion_frases", "la uniformidad de las frases", 60.0),
                Contribucion("riqueza_lexica", "la pobreza de vocabulario", 25.0),
            ]
            resultado.append(Prediccion(m.tramo, p, contribuciones, _redactar(p, contribuciones)))
        return resultado
