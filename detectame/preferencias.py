"""Preferencias del usuario, en `preferencias.json` de su carpeta de datos.

- `sin_conexion`: con el interruptor «Trabajar sin conexión» encendido, el servidor no llama ni a
  Anthropic ni a Pangram (lo comprueba en cada petición y en cada cliente, no solo la página).
- `variedad`: la variedad del español del autor; llega a las instrucciones de Claude (lectura y
  propuestas de reescritura) y sale en el PDF.
- `estilo`: lo que el autor ha marcado como «Esto es mi estilo» en el Corrector (un rasgo o una
  expresión). Sus marcas se ocultan en sus análisis; las cifras de la base no cambian.

Nada de esto sale del ordenador. Un archivo dañado o con valores raros vuelve a los valores por defecto.
"""

import json
import logging
import uuid
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

NOMBRE_ARCHIVO = "preferencias.json"
VARIEDAD_POR_DEFECTO = "es"
# nombre: lo que ve el autor; descripcion: cómo se le dice a Claude qué español escribe el autor.
VARIEDADES: dict[str, dict[str, str]] = {
    "es": {"nombre": "España", "descripcion": "español de España"},
    "mx": {"nombre": "México", "descripcion": "español de México"},
    "rioplatense": {"nombre": "Argentina y Río de la Plata",
                    "descripcion": "español rioplatense (Argentina y Uruguay), con voseo"},
    "co": {"nombre": "Colombia", "descripcion": "español de Colombia"},
    "cl": {"nombre": "Chile", "descripcion": "español de Chile"},
    "caribe": {"nombre": "Caribe", "descripcion": "español del Caribe (Cuba, Puerto Rico, República Dominicana)"},
    "neutro": {"nombre": "Otra o neutra", "descripcion": "español general, sin las marcas de una variedad concreta"},
}
MAX_ESTILO = 500
MAX_EXPRESION = 200  # caracteres: una expresión, no un párrafo


class EstiloRechazado(ValueError):
    pass


@dataclass
class Preferencias:
    sin_conexion: bool = False
    variedad: str = VARIEDAD_POR_DEFECTO
    estilo: list[dict] = field(default_factory=list)


def ruta_preferencias(datos: Path) -> Path:
    return Path(datos) / NOMBRE_ARCHIVO


def nombre_variedad(clave: str) -> str:
    return VARIEDADES.get(clave, VARIEDADES[VARIEDAD_POR_DEFECTO])["nombre"]


def descripcion_variedad(clave: str) -> str:
    return VARIEDADES.get(clave, VARIEDADES[VARIEDAD_POR_DEFECTO])["descripcion"]


def normalizar_expresion(texto: str) -> str:
    """Para comparar expresiones: minúsculas y espacios juntos («Cabe\\n DESTACAR» → «cabe destacar»)."""
    return " ".join(str(texto).split()).casefold()


def _entrada_valida(e: object) -> bool:
    if not isinstance(e, dict) or not isinstance(e.get("id"), str):
        return False
    if e.get("tipo") == "rasgo":
        return isinstance(e.get("clave"), str) and bool(e["clave"])
    if e.get("tipo") == "expresion":
        return isinstance(e.get("texto"), str) and bool(e["texto"])
    return False


def cargar_preferencias(ruta: Path) -> Preferencias:
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Preferencias()
    except (OSError, ValueError):
        log.warning("No he podido leer %s: se usan las preferencias por defecto", ruta)
        return Preferencias()
    if not isinstance(datos, dict):
        return Preferencias()
    sin_conexion = datos.get("sin_conexion") is True
    variedad = datos.get("variedad") if datos.get("variedad") in VARIEDADES else VARIEDAD_POR_DEFECTO
    estilo = [dict(e) for e in datos.get("estilo") or [] if _entrada_valida(e)][:MAX_ESTILO] \
        if isinstance(datos.get("estilo"), list) else []
    return Preferencias(sin_conexion, variedad, estilo)


def guardar_preferencias(ruta: Path, p: Preferencias) -> None:
    """Escritura atómica: nunca queda un archivo a medias."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix(".json.tmp")
    temporal.write_text(json.dumps(asdict(p), ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(ruta)


def anadir_estilo(
    p: Preferencias, *, clave: str | None = None, nombre: str | None = None, expresion: str | None = None,
) -> tuple[Preferencias, dict]:
    """Añade un rasgo (`clave`) o una expresión literal a «Esto es mi estilo». Si ya estaba, devuelve la
    entrada que había. No comprueba que la clave exista: eso lo hace quien conoce la lista de rasgos."""
    clave = (clave or "").strip()
    texto = normalizar_expresion(expresion or "")
    if clave:
        tipo, campo, valor = "rasgo", "clave", clave
    elif texto:
        if len(texto) > MAX_EXPRESION:
            raise EstiloRechazado(
                f"La expresión es demasiado larga: elige una más corta (como mucho {MAX_EXPRESION} caracteres)."
            )
        tipo, campo, valor = "expresion", "texto", texto
    else:
        raise EstiloRechazado("Elige qué rasgo o qué expresión es tu estilo.")
    for e in p.estilo:
        if e.get("tipo") == tipo and e.get(campo) == valor:
            return p, e
    if len(p.estilo) >= MAX_ESTILO:
        raise EstiloRechazado(f"Ya tienes {MAX_ESTILO} entradas en tu estilo: quita alguna en Ajustes.")
    entrada = {
        "id": uuid.uuid4().hex[:12], "tipo": tipo, campo: valor,
        "nombre": (nombre or "").strip() or (f"«{texto}»" if tipo == "expresion" else clave),
        "fecha": datetime.now().isoformat(timespec="seconds"),
    }
    return replace(p, estilo=[*p.estilo, entrada]), entrada


def quitar_estilo(p: Preferencias, id_entrada: str) -> Preferencias:
    restantes = [e for e in p.estilo if e.get("id") != id_entrada]
    if len(restantes) == len(p.estilo):
        raise EstiloRechazado("Esa entrada ya no está en tu estilo.")
    return replace(p, estilo=restantes)


def claves_y_expresiones(estilo: list[dict] | None) -> tuple[set[str], set[str]]:
    """Rasgos (por id) y expresiones (normalizadas) que el autor ha marcado como suyos."""
    claves = {e["clave"] for e in estilo or [] if e.get("tipo") == "rasgo"}
    expresiones = {e["texto"] for e in estilo or [] if e.get("tipo") == "expresion"}
    return claves, expresiones
