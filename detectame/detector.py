"""Detector propio: regresión logística entrenada con la base de referencia.

Filas = grupos de párrafos; rasgos = las métricas y la frecuencia por 1.000 palabras de cada
rasgo de `rasgos.yaml`; etiqueta 0 para las capas humanas y 1 para la IA de control. Se valida
por libros (GroupKFold) y cada predicción se explica con los rasgos que más empujan hacia la IA.
"""

import bisect
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from detectame.formato import entre_comillas, num, pct
from detectame.metricas import METRICAS, Coincidencia, MetricasParrafo, Rasgo
from detectame.referencia import CAPA_CONTROL, CAPAS_HUMANAS, BaseReferencia
from detectame.textos import Tramo

PALABRAS_HUMANAS_MIN = 200_000
PALABRAS_CONTROL_MIN = 30_000
FUENTES_CONTROL_MIN = 3
LIBROS_MIN_POR_CLASE = 2  # GroupKFold necesita al menos dos libros de cada clase
CRECIMIENTO_REENTRENO = 1.10
PESO_MIN = 1.0  # no se cita un rasgo que aporta menos del 1 % del empuje
SEMILLA = 0

# (nombre si el valor está por encima de la media, nombre si está por debajo)
NOMBRES_METRICAS = {
    "variacion_frases": ("la variedad de las frases", "la uniformidad de las frases"),
    "riqueza_lexica": ("la riqueza de vocabulario", "la pobreza de vocabulario"),
    "inicios_repetidos": ("la abundancia de inicios repetidos", "la variedad al empezar las frases"),
    "longitud_media_frase": ("las frases largas", "las frases cortas"),
}
SIN_MEDIR = "sin medir"


@dataclass
class Medicion:
    aciertos: float | None  # None = no se pudo medir
    falsos_positivos_humanos: float | None
    falsos_positivos_propios: float | None
    aciertos_ia: float | None
    grupos: int
    fecha: str
    palabras_base: int

    def resumen(self) -> dict[str, str]:
        """Cada cifra como porcentaje en español, o «sin medir»."""

        def f(x: float | None) -> str:
            return SIN_MEDIR if x is None else pct(100 * x)

        return {
            "aciertos": f(self.aciertos),
            "falsos_positivos_humanos": f(self.falsos_positivos_humanos),
            "falsos_positivos_propios": f(self.falsos_positivos_propios),
            "aciertos_ia": f(self.aciertos_ia),
        }


@dataclass
class Contribucion:
    clave: str
    nombre: str
    peso: float  # porcentaje del empuje total hacia la IA


@dataclass
class Prediccion:
    tramo: Tramo
    probabilidad_ia: float
    contribuciones: list[Contribucion]
    texto: str


# --- Entrenamiento ----------------------------------------------------------------------


def _palabras_base(base: BaseReferencia) -> int:
    return base.palabras(CAPAS_HUMANAS) + base.palabras((CAPA_CONTROL,))


def puede_entrenar(base: BaseReferencia) -> tuple[bool, str]:
    if base.avisos_apertura:
        return False, " ".join(base.avisos_apertura)
    humanas = base.palabras(CAPAS_HUMANAS)
    if humanas < PALABRAS_HUMANAS_MIN:
        return False, (
            f"Faltan {num(PALABRAS_HUMANAS_MIN - humanas)} palabras humanas "
            f"(hay {num(humanas)} de {num(PALABRAS_HUMANAS_MIN)})."
        )
    control = base.palabras((CAPA_CONTROL,))
    if control < PALABRAS_CONTROL_MIN:
        return False, f"Faltan {num(PALABRAS_CONTROL_MIN - control)} palabras de IA de control."
    fuentes = len(base.fuentes_control())
    if fuentes < FUENTES_CONTROL_MIN:
        return False, (
            f"Hacen falta textos de al menos {FUENTES_CONTROL_MIN} IA distintas; hay {fuentes}. "
            "La IA se toma del campo «Autor»: pulsa «Editar» en la lista y pon qué IA escribió cada texto "
            "(ChatGPT, Gemini, Claude…)."
        )
    libros = base.libros()
    n_ia = sum(1 for lb in libros if lb.capa == CAPA_CONTROL)
    n_humanos = sum(1 for lb in libros if lb.capa in CAPAS_HUMANAS)
    if min(n_ia, n_humanos) < LIBROS_MIN_POR_CLASE:
        return False, (
            f"Hacen falta al menos {LIBROS_MIN_POR_CLASE} libros humanos y {LIBROS_MIN_POR_CLASE} de IA de control "
            f"para validar por libros; hay {n_humanos} y {n_ia}."
        )
    return True, ""


def _pesos_muestra(capas: list[str]) -> np.ndarray:
    """Pesos explícitos por fila: cada capa humana presente suma lo mismo, y la clase IA suma
    tanto como todas las humanas juntas. Ya equilibran época y clases, así que no se usa
    class_weight (se contaría dos veces). Normalizados a media 1."""
    capas_arr = np.asarray(capas)
    presentes = [c for c in CAPAS_HUMANAS if (capas_arr == c).any()]
    w = np.zeros(len(capas), dtype=float)
    for c in presentes:
        mascara = capas_arr == c
        w[mascara] = 1.0 / mascara.sum()
    control = capas_arr == CAPA_CONTROL
    if control.any():
        w[control] = len(presentes) / control.sum()
    return w * (len(w) / w.sum())


def _nuevo_modelo() -> Pipeline:
    return Pipeline(
        [("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000, random_state=SEMILLA))]
    )


def _ajustar(X: np.ndarray, y: np.ndarray, capas: list[str]) -> Pipeline:
    pipe = _nuevo_modelo()
    pipe.fit(X, y, clf__sample_weight=_pesos_muestra(capas))
    return pipe


def _tasa(mascara: np.ndarray, condicion: np.ndarray) -> float | None:
    return float(condicion[mascara].mean()) if mascara.any() else None


def _medir(y: np.ndarray, capas: np.ndarray, pred: np.ndarray, valido: np.ndarray, palabras: int) -> Medicion:
    humano = valido & (y == 0)
    propia = valido & (capas == "propia")
    ia = valido & (y == 1)
    return Medicion(
        aciertos=_tasa(valido, pred == y),
        falsos_positivos_humanos=_tasa(humano, pred == 1),
        falsos_positivos_propios=_tasa(propia, pred == 1),
        aciertos_ia=_tasa(ia, pred == 1),
        grupos=int(valido.sum()),
        fecha=datetime.now().isoformat(timespec="seconds"),
        palabras_base=palabras,
    )


def entrenar(base: BaseReferencia, ruta_modelo: Path) -> Medicion:
    ok, motivo = puede_entrenar(base)
    if not ok:
        raise ValueError(motivo)
    filas, y_lista, libros_lista, capas_lista = base.filas_entrenamiento()
    if not filas or len(set(y_lista)) < 2:
        raise ValueError("La base no tiene grupos de párrafos humanos y de IA de control: pulsa «Recalcular».")
    features = list(filas[0].keys())
    X = np.array([[f[k] for k in features] for f in filas], dtype=float)
    y = np.array(y_lista)
    libros = np.array(libros_lista)
    capas = np.array(capas_lista)

    # Validación cruzada por libros: predicciones fuera de muestra con umbral 0,5.
    pred = np.zeros(len(y), dtype=int)
    valido = np.zeros(len(y), dtype=bool)
    splitter = GroupKFold(n_splits=min(5, len(set(libros_lista))))
    for entreno, prueba in splitter.split(X, y, libros):
        if len(set(y[entreno])) < 2:
            continue  # sin las dos clases en entrenamiento no se puede ajustar
        pipe = _ajustar(X[entreno], y[entreno], list(capas[entreno]))
        pred[prueba] = (pipe.predict_proba(X[prueba])[:, 1] >= 0.5).astype(int)
        valido[prueba] = True
    medicion = _medir(y, capas, pred, valido, _palabras_base(base))

    final = _ajustar(X, y, list(capas))
    ruta_modelo = Path(ruta_modelo)
    ruta_modelo.parent.mkdir(parents=True, exist_ok=True)
    version = sklearn.__version__
    joblib.dump(
        {"pipe": final, "features": features, "medicion": asdict(medicion), "version_sklearn": version},
        ruta_modelo,
    )
    informe = {
        "medicion": asdict(medicion),
        "fecha": medicion.fecha,
        "palabras_base": medicion.palabras_base,
        "features": features,
        "version_sklearn": version,
    }
    ruta_modelo.with_suffix(".json").write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    return medicion


# --- Explicación ------------------------------------------------------------------------


def _cabeza(probabilidad: float) -> str:
    """«Más del 99 % IA.» / «Menos del 1 % IA.» / entero redondeado: nunca certeza absoluta."""
    p = 100 * probabilidad
    if p >= 99:
        return "Más del 99 % IA."
    if p < 1:
        return "Menos del 1 % IA."
    return f"{num(p)} % IA."


def _redactar(probabilidad: float, contribuciones: list[Contribucion]) -> str:
    cabeza = _cabeza(probabilidad)
    if not contribuciones:
        return f"{cabeza} Ningún rasgo empuja hacia la IA en este fragmento."
    primero, *resto = contribuciones
    partes = [f"El {pct(primero.peso)} del peso viene de {primero.nombre}"]
    partes += [f"el {pct(c.peso)} de {c.nombre}" for c in resto]
    lista = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]
    return f"{cabeza} {lista}."


# --- Detector -----------------------------------------------------------------------------


class Detector:
    def __init__(self, pipe: Pipeline, features: list[str], medicion: Medicion):
        self._pipe = pipe
        self._features = features
        self.medicion = medicion

    @classmethod
    def cargar(cls, ruta_modelo: Path) -> "Detector | None":
        try:
            datos = joblib.load(Path(ruta_modelo))
            if datos["version_sklearn"] != sklearn.__version__:
                return None  # modelo de otra versión: hay que reentrenar
            return cls(datos["pipe"], list(datos["features"]), Medicion(**datos["medicion"]))
        except Exception:
            return None

    def necesita_reentreno(self, base: BaseReferencia) -> bool:
        return _palabras_base(base) > CRECIMIENTO_REENTRENO * self.medicion.palabras_base

    def _vector(self, metricas: list[MetricasParrafo], coincidencias: list[Coincidencia]) -> np.ndarray:
        """Mismas columnas y misma regla de reparto que las filas de entrenamiento."""
        inicios = [m.tramo.inicio for m in metricas]
        cuentas: list[dict[str, int]] = [{} for _ in metricas]
        for c in coincidencias:
            if not metricas:
                break
            i = bisect.bisect_right(inicios, c.tramo.inicio) - 1
            if i < 0 or c.tramo.inicio >= metricas[i].tramo.fin:
                i = min(i + 1, len(metricas) - 1)
            cuentas[i][c.rasgo_id] = cuentas[i].get(c.rasgo_id, 0) + 1
        X = np.zeros((len(metricas), len(self._features)))
        for fila, (m, propias) in enumerate(zip(metricas, cuentas)):
            for col, nombre in enumerate(self._features):
                if nombre.startswith("rasgo:"):
                    X[fila, col] = 1000.0 * propias.get(nombre[6:], 0) / m.palabras if m.palabras else 0.0
                else:
                    X[fila, col] = m.valores[nombre]
        return X

    def _nombre(self, clave: str, z: float, rasgos: list[Rasgo]) -> str:
        if clave.startswith("rasgo:"):
            nombre = next((r.nombre for r in rasgos if r.id == clave[6:]), clave[6:])
            return entre_comillas(nombre)
        alto, bajo = NOMBRES_METRICAS.get(clave, (clave, clave))
        return alto if z > 0 else bajo

    def predecir(
        self, metricas: list[MetricasParrafo], coincidencias: list[Coincidencia], rasgos: list[Rasgo]
    ) -> list[Prediccion]:
        if not metricas:
            return []
        X = self._vector(metricas, coincidencias)
        scaler, clf = self._pipe.named_steps["scaler"], self._pipe.named_steps["clf"]
        probabilidades = self._pipe.predict_proba(X)[:, 1]
        z = scaler.transform(X)
        coef = clf.coef_[0]
        empujes = z * coef  # coeficiente × valor estandarizado
        # Un rasgo solo se cita si está presente: coeficiente > 0 y frecuencia por encima de la media.
        # (Con coeficiente < 0 un empuje positivo vendría de su ausencia, que no es una prueba.)
        es_rasgo = np.array([f.startswith("rasgo:") for f in self._features])
        empujes = np.where(es_rasgo & (coef <= 0), 0.0, empujes)
        resultado = []
        for m, p, fila, zf in zip(metricas, probabilidades, empujes, z):
            p = float(p)
            positivos = np.where(fila > 0)[0]
            total = float(fila[positivos].sum())
            orden = sorted(positivos, key=lambda j: -fila[j])[:3]
            contribuciones = [
                Contribucion(self._features[j], self._nombre(self._features[j], float(zf[j]), rasgos), 100.0 * float(fila[j]) / total)
                for j in orden
            ]
            contribuciones = [c for c in contribuciones if c.peso >= PESO_MIN]
            resultado.append(Prediccion(m.tramo, p, contribuciones, _redactar(p, contribuciones)))
        return resultado
