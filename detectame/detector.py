"""Detector propio: regresión logística entrenada con la base de referencia.

Filas = grupos de párrafos; rasgos = las métricas y la frecuencia por 1.000 palabras de cada
rasgo de `rasgos.yaml`; etiqueta 0 para las capas humanas y 1 para la IA de control. Se valida
por libros (GroupKFold) y cada predicción se explica con los rasgos que más empujan hacia la IA.

scikit-learn solo hace falta para entrenar. Al entrenar se guarda, además de `modelo.joblib`, un
`modelo.json` con lo que la predicción necesita (medias y escalas del estandarizador, coeficientes,
término independiente y orden de las columnas): la predicción usa solo numpy y el arranque no
importa scikit-learn ni scipy. Un modelo antiguo sin esos datos se migra una vez (aquí sí se carga
scikit-learn) y se reescribe su JSON.
"""

import bisect
import json
import logging
import math
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from detectame.formato import entre_comillas, num, pct
from detectame.metricas import METRICAS, Coincidencia, MetricasParrafo, Rasgo
from detectame.referencia import CAPA_CONTROL, CAPAS_HUMANAS, VERSION_MEDIDA, BaseReferencia
from detectame.textos import Tramo

log = logging.getLogger(__name__)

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
FORMATO_INFERENCIA = 1  # sube si cambia lo que guarda `_datos_inferencia`
AVISO_REENTRENAR = "Hay que volver a entrenar el detector: {motivo} Pulsa «Entrenar» en esta pestaña."
MOTIVO_ILEGIBLE = "el modelo guardado no se puede leer con esta versión del programa."
MOTIVO_DANADO = "el archivo del modelo está dañado o incompleto."
MOTIVO_MEDIDA = "se entrenó con otra forma de medir los textos y sus cifras ya no son comparables."
MOTIVO_SIN_SKLEARN = (
    "el modelo guardado es de una versión anterior y esta instalación no trae lo necesario para convertirlo."
)


@dataclass
class Medicion:
    aciertos: float | None  # None = no se pudo medir
    falsos_positivos_humanos: float | None
    falsos_positivos_propios: float | None
    aciertos_ia: float | None
    grupos: int
    fecha: str
    palabras_base: int
    # Margen de error de la cifra del texto, medido en la validación cruzada: [[palabras, puntos], …]. En
    # 9 de cada 10 fragmentos de prueba de ese tamaño, la cifra se alejó de la verdad (0 % en los humanos,
    # 100 % en los de IA) menos de esos puntos. None: modelo de antes de medirlo o sin fragmentos bastantes.
    margenes: list | None = None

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


def _nuevo_modelo():
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    return Pipeline(
        [("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000, random_state=SEMILLA))]
    )


def _ajustar(X: np.ndarray, y: np.ndarray, capas: list[str]):
    pipe = _nuevo_modelo()
    pipe.fit(X, y, clf__sample_weight=_pesos_muestra(capas))
    return pipe


def _datos_inferencia(pipe, features: list[str], version_sklearn: str) -> dict:
    """Lo que la predicción necesita, en tipos de JSON: z = (x - media) / escala; p = σ(z·coef + b)."""
    scaler, clf = pipe.named_steps["scaler"], pipe.named_steps["clf"]
    return {
        "formato": FORMATO_INFERENCIA,
        "features": list(features),
        "media": [float(x) for x in scaler.mean_],
        "escala": [float(x) for x in scaler.scale_],
        "coef": [float(x) for x in clf.coef_[0]],
        "intercepto": float(clf.intercept_[0]),
        "version_sklearn": version_sklearn,
        "version_medida": VERSION_MEDIDA,  # con qué definición de las métricas se midieron las filas
        "metricas": list(METRICAS),
    }


def _escribir_json(ruta_json: Path, medicion: dict, features: list[str], version: str, inferencia: dict) -> None:
    informe = {
        "medicion": medicion,
        "fecha": medicion["fecha"],
        "palabras_base": medicion["palabras_base"],
        "features": list(features),
        "version_sklearn": version,
        "inferencia": inferencia,
    }
    temporal = ruta_json.with_suffix(".json.tmp")
    temporal.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(ruta_json)  # nunca queda un JSON a medias


# Tamaños de texto (palabras) para los que se mide el margen, y cuántos fragmentos de prueba hacen falta
# de cada clase (humano e IA) para dar una cifra.
TAMANOS_MARGEN = (500, 1000, 2000, 5000, 10_000, 20_000, 50_000)
FRAGMENTOS_MIN_POR_CLASE = 5
PERCENTIL_MARGEN = 90


def _margenes(
    prob: np.ndarray, y: np.ndarray, libros: np.ndarray, palabras: np.ndarray, valido: np.ndarray,
    tamanos: tuple[int, ...] = TAMANOS_MARGEN,
) -> list[list[float]] | None:
    """Con las probabilidades fuera de muestra de cada grupo: trocea cada libro de prueba en fragmentos
    seguidos de al menos `t` palabras, calcula la cifra de cada fragmento igual que el veredicto (media
    ponderada por palabras) y mide cuánto se aleja de la verdad. El margen de cada tamaño es el percentil
    90 de ese error, el peor de las dos clases. Los tamaños sin bastantes fragmentos no se dan."""
    resultado = []
    for t in tamanos:
        errores: dict[int, list[float]] = {0: [], 1: []}
        libro, suma_w, suma_pw = None, 0.0, 0.0
        for i in range(len(y)):
            if not valido[i]:
                continue
            if libros[i] != libro:  # lo que sobra al final de un libro no forma fragmento
                libro, suma_w, suma_pw = libros[i], 0.0, 0.0
            w = float(palabras[i])
            suma_w += w
            suma_pw += float(prob[i]) * w
            if suma_w >= t:
                cifra = suma_pw / suma_w
                errores[int(y[i])].append(100.0 * abs(cifra - int(y[i])))
                suma_w, suma_pw = 0.0, 0.0
        if all(len(errores[c]) >= FRAGMENTOS_MIN_POR_CLASE for c in (0, 1)):
            peor = max(float(np.percentile(errores[c], PERCENTIL_MARGEN)) for c in (0, 1))
            resultado.append([t, round(peor, 1)])
    return resultado or None


def _tasa(mascara: np.ndarray, condicion: np.ndarray) -> float | None:
    return float(condicion[mascara].mean()) if mascara.any() else None


def _medir(
    y: np.ndarray, capas: np.ndarray, pred: np.ndarray, valido: np.ndarray, palabras: int,
    margenes: list | None = None,
) -> Medicion:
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
        margenes=margenes,
    )


def entrenar(base: BaseReferencia, ruta_modelo: Path) -> Medicion:
    import joblib
    import sklearn
    from sklearn.model_selection import GroupKFold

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
    prob = np.zeros(len(y), dtype=float)
    valido = np.zeros(len(y), dtype=bool)
    splitter = GroupKFold(n_splits=min(5, len(set(libros_lista))))
    for entreno, prueba in splitter.split(X, y, libros):
        if len(set(y[entreno])) < 2:
            continue  # sin las dos clases en entrenamiento no se puede ajustar
        pipe = _ajustar(X[entreno], y[entreno], list(capas[entreno]))
        prob[prueba] = pipe.predict_proba(X[prueba])[:, 1]
        pred[prueba] = (prob[prueba] >= 0.5).astype(int)
        valido[prueba] = True
    palabras_grupos = np.array(base.palabras_grupos(), dtype=float)
    margenes = _margenes(prob, y, libros, palabras_grupos, valido)
    medicion = _medir(y, capas, pred, valido, _palabras_base(base), margenes)

    final = _ajustar(X, y, list(capas))
    ruta_modelo = Path(ruta_modelo)
    ruta_modelo.parent.mkdir(parents=True, exist_ok=True)
    version = sklearn.__version__
    joblib.dump(
        {"pipe": final, "features": features, "medicion": asdict(medicion), "version_sklearn": version},
        ruta_modelo,
    )
    _escribir_json(
        ruta_modelo.with_suffix(".json"), asdict(medicion), features, version,
        _datos_inferencia(final, features, version),
    )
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


def _redactar_humano(probabilidad: float, contribuciones: list[Contribucion]) -> str:
    """Por debajo del 50 %: lo que aleja el fragmento de la IA, o solo la cifra si nada lo aleja.
    Decir aquí lo que empuja hacia la IA se leería al revés («Menos del 1 % IA. El 100 % del peso
    viene de…», revisión 3, F10)."""
    cabeza = _cabeza(probabilidad)
    if not contribuciones:
        return cabeza
    primero, *resto = contribuciones
    partes = [f"{primero.nombre} ({_articulo_pct(primero.peso)} del peso)"]
    partes += [f"{c.nombre} ({_articulo_pct(c.peso)})" for c in resto]
    lista = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]
    return f"{cabeza} Lo que más lo aleja de la IA: {lista}."


def _articulo_pct(peso: float) -> str:
    texto = pct(peso)
    return texto if texto.startswith("menos") else f"el {texto}"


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


class ModeloIlegible(Exception):
    """El modelo guardado no se puede usar; el mensaje dice por qué, en español."""


def _vector_finito(valores: object, n: int) -> np.ndarray:
    if not isinstance(valores, list) or len(valores) != n:
        raise ModeloIlegible(MOTIVO_DANADO)
    try:
        arr = np.array([float(v) for v in valores], dtype=float)
    except (TypeError, ValueError):
        raise ModeloIlegible(MOTIVO_DANADO) from None
    if not np.all(np.isfinite(arr)):
        raise ModeloIlegible(MOTIVO_DANADO)
    return arr


def _desde_json(datos: dict) -> "Detector":
    inf = datos.get("inferencia")
    if not isinstance(inf, dict) or inf.get("formato") != FORMATO_INFERENCIA:
        raise ModeloIlegible(MOTIVO_ILEGIBLE)
    features = inf.get("features")
    if not isinstance(features, list) or not features or not all(isinstance(f, str) for f in features):
        raise ModeloIlegible(MOTIVO_DANADO)
    if inf.get("version_medida") != VERSION_MEDIDA or inf.get("metricas") != list(METRICAS):
        raise ModeloIlegible(MOTIVO_MEDIDA)
    if any(not f.startswith("rasgo:") and f not in METRICAS for f in features):
        raise ModeloIlegible(MOTIVO_MEDIDA)  # una columna que el análisis ya no calcula
    n = len(features)
    media, escala, coef = (_vector_finito(inf.get(k), n) for k in ("media", "escala", "coef"))
    intercepto = inf.get("intercepto")
    if not isinstance(intercepto, (int, float)) or not math.isfinite(intercepto) or np.any(escala == 0):
        raise ModeloIlegible(MOTIVO_DANADO)
    try:
        medicion = Medicion(**datos["medicion"])
    except (KeyError, TypeError):
        raise ModeloIlegible(MOTIVO_DANADO) from None
    return Detector(features, media, escala, coef, float(intercepto), medicion)


def _migrar(ruta_modelo: Path, ruta_json: Path) -> "Detector":
    """Modelo de antes del JSON de inferencia: se lee con scikit-learn una vez y se escribe el JSON."""
    try:
        import joblib
        import sklearn
    except ImportError:
        raise ModeloIlegible(MOTIVO_SIN_SKLEARN) from None
    try:
        datos = joblib.load(ruta_modelo)
        features = list(datos["features"])
        medicion = dict(datos["medicion"])
        inferencia = _datos_inferencia(datos["pipe"], features, str(datos.get("version_sklearn") or ""))
    except Exception:
        log.warning("No se ha podido leer el modelo antiguo %s", ruta_modelo, exc_info=True)
        raise ModeloIlegible(MOTIVO_ILEGIBLE) from None
    if datos.get("version_sklearn") != sklearn.__version__:
        log.info("Modelo entrenado con scikit-learn %s, se convierte con %s", datos.get("version_sklearn"), sklearn.__version__)
    detector = _desde_json({"medicion": medicion, "inferencia": inferencia})
    try:
        _escribir_json(ruta_json, medicion, features, inferencia["version_sklearn"], inferencia)
    except OSError:
        log.warning("No se ha podido guardar %s; se volverá a convertir en el próximo arranque", ruta_json, exc_info=True)
    return detector


def _sigmoide(z: np.ndarray) -> np.ndarray:
    """1 / (1 + e^-z) sin desbordar en las colas (la misma cuenta que `scipy.special.expit`)."""
    salida = np.empty_like(z)
    pos = z >= 0
    salida[pos] = 1.0 / (1.0 + np.exp(-z[pos]))
    e = np.exp(z[~pos])
    salida[~pos] = e / (1.0 + e)
    return salida


class Detector:
    def __init__(
        self, features: list[str], media: np.ndarray, escala: np.ndarray, coef: np.ndarray, intercepto: float,
        medicion: Medicion,
    ):
        self._features = list(features)
        self._media = np.asarray(media, dtype=float)
        self._escala = np.asarray(escala, dtype=float)
        self._coef = np.asarray(coef, dtype=float)
        self._intercepto = float(intercepto)
        self.medicion = medicion

    @classmethod
    def abrir(cls, ruta_modelo: Path) -> "tuple[Detector | None, str | None]":
        """(detector, None) si hay modelo utilizable; (None, None) si no hay ninguno entrenado;
        (None, aviso) si lo hay pero no se puede usar: el aviso dice en español que hay que reentrenar y por qué."""
        ruta_modelo = Path(ruta_modelo)
        ruta_json = ruta_modelo.with_suffix(".json")
        try:
            if ruta_json.exists():
                try:
                    datos = json.loads(ruta_json.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    datos = None
                try:
                    if not isinstance(datos, dict):
                        raise ModeloIlegible(MOTIVO_DANADO)
                    if "inferencia" not in datos:
                        raise ModeloIlegible(MOTIVO_ILEGIBLE)  # JSON de antes: solo la medición
                    return _desde_json(datos), None
                except ModeloIlegible as e:
                    # Con otra medida, convertir el joblib no arregla nada: sus filas también eran de la otra.
                    if not ruta_modelo.exists() or str(e) == MOTIVO_MEDIDA:
                        raise
            if not ruta_modelo.exists():
                return None, None
            return _migrar(ruta_modelo, ruta_json), None
        except ModeloIlegible as e:
            log.warning("El detector guardado no se puede usar: %s", e)
            return None, AVISO_REENTRENAR.format(motivo=str(e))

    @classmethod
    def cargar(cls, ruta_modelo: Path) -> "Detector | None":
        return cls.abrir(ruta_modelo)[0]

    def probabilidades(self, X: np.ndarray) -> np.ndarray:
        """Probabilidad de IA de cada fila (igual que `predict_proba(X)[:, 1]` del Pipeline de scikit-learn)."""
        return _sigmoide(self._estandarizar(X) @ self._coef + self._intercepto)

    def _estandarizar(self, X: np.ndarray) -> np.ndarray:
        return (np.asarray(X, dtype=float) - self._media) / self._escala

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
        z = self._estandarizar(X)
        coef = self._coef
        probabilidades = _sigmoide(z @ coef + self._intercepto)
        empujes = z * coef  # coeficiente × valor estandarizado
        # Un rasgo solo se cita si está presente: coeficiente > 0 y frecuencia por encima de la media.
        # (Con coeficiente < 0 un empuje positivo vendría de su ausencia, que no es una prueba.)
        es_rasgo = np.array([f.startswith("rasgo:") for f in self._features])
        empujes = np.where(es_rasgo & (coef <= 0), 0.0, empujes)
        resultado = []
        for m, p, fila, zf in zip(metricas, probabilidades, empujes, z):
            p = float(p)
            if p < 0.5:
                resultado.append(self._prediccion_humana(m, p, fila, zf, es_rasgo))
                continue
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

    def _prediccion_humana(
        self, m: MetricasParrafo, p: float, fila: np.ndarray, zf: np.ndarray, es_rasgo: np.ndarray
    ) -> Prediccion:
        """Lo que aleja de la IA: solo las medidas con empuje negativo. Los rasgos de la lista no se citan
        aquí: son giros de IA, y que su presencia o su ausencia «aleje de la IA» no es una prueba."""
        negativos = [j for j in np.where((fila < 0) & ~es_rasgo)[0]]
        total = float(-fila[negativos].sum()) if negativos else 0.0
        orden = sorted(negativos, key=lambda j: fila[j])[:3]
        contribuciones = [
            Contribucion(self._features[j], self._nombre(self._features[j], float(zf[j]), []), 100.0 * float(-fila[j]) / total)
            for j in orden
        ]
        contribuciones = [c for c in contribuciones if c.peso >= PESO_MIN]
        return Prediccion(m.tramo, p, contribuciones, _redactar_humano(p, contribuciones))
