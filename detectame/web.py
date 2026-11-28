"""Servidor local de Detectame: la página y su API (spec §7.3–§7.7).

Arranque: `uvicorn detectame.web:app --host 127.0.0.1 --port 8765` o `python -m detectame.web`.
Solo escucha en 127.0.0.1: es una aplicación de escritorio servida al navegador del autor.

La base SQLite no se comparte entre hilos, así que cada petición (y cada análisis en segundo
plano) abre su propia conexión a `rutas.base` y la cierra al terminar.
"""

import os
import re
import threading
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from detectame.analisis import Dependencias, TextoCorto, analizar, comprobar_longitud, presupuestar
from detectame.config import SinClaveAnthropic, cargar_ajustes
from detectame.detector import Detector, Medicion, entrenar, puede_entrenar
from detectame.formato import num
from detectame.metricas import cargar_rasgos
from detectame.referencia import (
    CAPAS, CAPAS_ORIGINALES, PALABRAS_MINIMAS, BaseReferencia, Libro, LibroRechazado, proponer_metadatos,
)
from detectame.textos import leer_archivo, trocear
from detectame.vista import fecha_texto, vista_informe, vista_presupuesto

HOST = "127.0.0.1"
PUERTO = 8765
ESTATICOS = Path(__file__).parent / "static"
MODOS = ("corrector", "juez")
NIVELES = ("rapido", "completo")
SIN_CLAVE = "Falta la clave de Anthropic: el análisis completo necesita a Claude. El rápido funciona sin ella."
NOMBRES_CAPA = {
    "clasicos": "clásicos", "moderna": "moderna", "propia": "tus libros",
    "traducida": "traducciones", "ia_control": "IA de control",
}
_PROHIBIDOS = re.compile(r'[<>:"|?*\x00-\x1f]')


# --- Rutas -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Rutas:
    datos: Path
    biblioteca: Path

    @property
    def base(self) -> Path:
        return self.datos / "referencia.sqlite"

    @property
    def modelo(self) -> Path:
        return self.datos / "modelo.joblib"

    @classmethod
    def desde_entorno(cls, entorno: Mapping[str, str]) -> "Rutas":
        """Por defecto ./datos y ./biblioteca. Con DETECTAME_DATOS, la biblioteca va dentro de esa carpeta
        (salvo que DETECTAME_BIBLIOTECA diga otra cosa)."""
        datos = entorno.get("DETECTAME_DATOS", "").strip()
        biblioteca = entorno.get("DETECTAME_BIBLIOTECA", "").strip()
        raiz_datos = Path(datos) if datos else Path.cwd() / "datos"
        if biblioteca:
            raiz_biblioteca = Path(biblioteca)
        else:
            raiz_biblioteca = raiz_datos / "biblioteca" if datos else Path.cwd() / "biblioteca"
        return cls(raiz_datos, raiz_biblioteca)


def nombre_seguro(nombre: str | None, carpeta: Path) -> Path:
    """Ruta dentro de `carpeta` para guardar un archivo subido: sin componentes de ruta,
    sin caracteres que Windows no admite y sin pisar uno que ya exista («libro (2).epub»)."""
    limpio = (nombre or "").replace("\\", "/").rsplit("/", 1)[-1]
    limpio = _PROHIBIDOS.sub("_", limpio).strip().lstrip(".").strip()
    if not limpio or not Path(limpio).stem:
        limpio = "libro" + (Path(limpio).suffix if limpio else "")
    ruta = carpeta / limpio
    n = 2
    while ruta.exists():
        ruta = carpeta / f"{Path(limpio).stem} ({n}){Path(limpio).suffix}"
        n += 1
    return ruta


# --- Tareas en segundo plano ---------------------------------------------------------------

@dataclass
class Tarea:
    total: int
    estado: str = "en_curso"
    hecho: int = 0
    informe: dict | None = None
    error: str | None = None

    def a_dict(self) -> dict:
        d = {"estado": self.estado, "hecho": self.hecho, "total": self.total}
        if self.informe is not None:
            d["informe"] = self.informe
        if self.error is not None:
            d["error"] = self.error
        return d


@dataclass
class _Estado:
    deps: Dependencias
    rutas: Rutas
    demo: bool
    detector: object | None
    tareas: dict[str, Tarea] = field(default_factory=dict)
    cerrojo: threading.Lock = field(default_factory=threading.Lock)


class _Error(Exception):
    def __init__(self, mensaje: str, codigo: int = 422):
        self.mensaje, self.codigo = mensaje, codigo


class PeticionAnalisis(BaseModel):
    texto: str
    modo: str
    nivel: str = "completo"


class PeticionPresupuesto(BaseModel):
    texto: str
    nivel: str = "completo"


def _medicion(m: Medicion | None) -> dict | None:
    if m is None:
        return None
    return {**asdict(m), "resumen": m.resumen(), "palabras_base_texto": num(m.palabras_base), "fecha_texto": fecha_texto(m.fecha)}


def _libro(lb: Libro) -> dict:
    d = asdict(lb)
    d.pop("huella")
    d["ruta"] = Path(lb.ruta).name
    d["palabras_texto"] = num(lb.palabras)
    d["capa_texto"] = NOMBRES_CAPA.get(lb.capa, lb.capa)
    return d


def crear_app(deps: Dependencias, rutas: Rutas, demo: bool = False) -> FastAPI:
    """`deps.base` no se usa: cada hilo abre la suya en `rutas.base`."""
    estado = _Estado(deps, rutas, demo, deps.detector)
    rutas.datos.mkdir(parents=True, exist_ok=True)
    rutas.biblioteca.mkdir(parents=True, exist_ok=True)
    BaseReferencia(rutas.base).cerrar()  # crea la base vacía si no existe

    app = FastAPI(title="Detectame", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.detectame = estado
    app.mount("/static", StaticFiles(directory=ESTATICOS), name="static")

    @contextmanager
    def abrir_base() -> Iterator[BaseReferencia]:
        base = BaseReferencia(rutas.base)
        try:
            yield base
        finally:
            base.cerrar()

    @app.exception_handler(_Error)
    async def _error(request: Request, e: _Error):
        return JSONResponse({"error": e.mensaje}, status_code=e.codigo)

    @app.exception_handler(RequestValidationError)
    async def _validacion(request: Request, e: RequestValidationError):
        campos = sorted({str(err["loc"][-1]) for err in e.errors() if err.get("loc")})
        detalle = f" Revisa: {', '.join(campos)}." if campos else ""
        return JSONResponse({"error": f"La petición no tiene el formato esperado.{detalle}"}, status_code=422)

    @app.exception_handler(HTTPException)
    async def _http(request: Request, e: HTTPException):
        mensaje = "No existe esa dirección." if e.status_code == 404 else str(e.detail)
        return JSONResponse({"error": mensaje}, status_code=e.status_code)

    # --- Página ---------------------------------------------------------------

    @app.get("/")
    def portada():
        return FileResponse(ESTATICOS / "index.html")

    @app.get("/api/estado")
    def ver_estado():
        return {"demo": demo, "claude": deps.claude is not None, "pangram": deps.pangram is not None,
                "detector": estado.detector is not None}

    # --- Análisis ------------------------------------------------------------

    @app.post("/api/leer")
    async def leer(archivo: UploadFile = File(...)):
        datos = await archivo.read()
        try:
            return {"texto": leer_archivo(archivo.filename or "", datos)}
        except ValueError as e:
            raise _Error(str(e))
        except Exception:
            raise _Error("No he podido leer ese archivo: puede que esté dañado.")

    def _nivel(nivel: str) -> str:
        if nivel not in NIVELES:
            raise _Error("Nivel de análisis desconocido: elige «rápido» o «completo».")
        return nivel

    @app.post("/api/presupuesto")
    def presupuesto(p: PeticionPresupuesto):
        nivel = _nivel(p.nivel)
        return vista_presupuesto(presupuestar(p.texto, deps.ajustes, nivel), nivel)

    def _trabajar(id_tarea: str, texto: str, modo: str, nivel: str) -> None:
        tarea = estado.tareas[id_tarea]

        def progreso(hechos: int, total: int) -> None:
            with estado.cerrojo:
                tarea.hecho, tarea.total = hechos, total

        try:
            with abrir_base() as base:
                d = replace(deps, base=base, detector=estado.detector)
                informe = analizar(texto, modo, d, nivel=nivel, progreso=progreso)
                vista = vista_informe(informe, deps.rasgos)
            with estado.cerrojo:
                tarea.informe, tarea.estado = vista, "hecho"
        except Exception as e:  # cualquier fallo llega a la página como mensaje, no como traza
            motivo = str(e) or type(e).__name__
            with estado.cerrojo:
                tarea.error, tarea.estado = f"No se ha podido terminar el análisis: {motivo}", "error"

    @app.post("/api/analizar")
    def lanzar(p: PeticionAnalisis):
        if p.modo not in MODOS:
            raise _Error("Modo desconocido: elige «corrector» o «juez».")
        nivel = _nivel(p.nivel)
        try:
            comprobar_longitud(p.texto)
        except TextoCorto as e:
            raise _Error(str(e))
        if nivel == "completo" and deps.claude is None:
            raise _Error(SIN_CLAVE)
        id_tarea = uuid.uuid4().hex
        estado.tareas[id_tarea] = Tarea(total=len(trocear(p.texto, deps.ajustes.palabras_bloque)))
        threading.Thread(target=_trabajar, args=(id_tarea, p.texto, p.modo, nivel), daemon=True).start()
        return {"tarea": id_tarea}

    @app.get("/api/tareas/{id_tarea}")
    def ver_tarea(id_tarea: str):
        tarea = estado.tareas.get(id_tarea)
        if tarea is None:
            raise _Error("No encuentro ese análisis: puede que el programa se haya reiniciado.", 404)
        with estado.cerrojo:
            return tarea.a_dict()

    @app.post("/api/informe.pdf")
    def informe_pdf():
        raise _Error("La exportación a PDF llega en la próxima versión.", 501)

    # --- Alimentar ------------------------------------------------------------

    @app.get("/api/libros")
    def libros():
        with abrir_base() as base:
            originales = base.palabras(CAPAS_ORIGINALES)
            por_capa = {capa: base.palabras((capa,)) for capa in CAPAS}
            ok, motivo = puede_entrenar(base)
            detector = estado.detector
            reentreno = bool(detector is not None and detector.necesita_reentreno(base))
            aviso = None
            if originales < PALABRAS_MINIMAS:
                aviso = (f"La base tiene {num(originales)} palabras en español original; hasta {num(PALABRAS_MINIMAS)} "
                         "las comparaciones no son fiables.")
            return {
                "libros": [_libro(lb) for lb in base.libros()],
                "palabras_por_capa": por_capa,
                "palabras_por_capa_texto": {c: num(n) for c, n in por_capa.items()},
                "palabras_originales": originales,
                "palabras_originales_texto": num(originales),
                "aviso_base": aviso,
                "avisos_apertura": base.avisos_apertura,
                "puede_entrenar": ok,
                "motivo_entrenar": motivo or None,
                "necesita_reentreno": reentreno,
                "medicion": _medicion(getattr(detector, "medicion", None)),
            }

    @app.post("/api/proponer")
    async def proponer(archivos: list[UploadFile] = File(...)):
        return [asdict(proponer_metadatos(a.filename or "", await a.read())) for a in archivos]

    @app.post("/api/alimentar")
    async def alimentar(
        archivo: UploadFile = File(...), autor: str = Form(""), titulo: str = Form(""),
        anio: str = Form(""), capa: str = Form(""),
    ):
        autor, titulo = autor.strip(), titulo.strip()
        if not autor:
            raise _Error("Falta el autor.")
        if not titulo:
            raise _Error("Falta el título.")
        try:
            anio_n = int(anio.strip())
        except ValueError:
            raise _Error("El año tiene que ser un número, por ejemplo 1888.")
        datos = await archivo.read()
        ruta = nombre_seguro(archivo.filename, rutas.biblioteca)
        ruta.write_bytes(datos)  # la copia va a la biblioteca antes de alimentar (spec §7.5)
        try:
            with abrir_base() as base:
                libro = base.alimentar(ruta.resolve(), autor, titulo, anio_n, capa)
        except (LibroRechazado, ValueError) as e:
            ruta.unlink(missing_ok=True)
            raise _Error(str(e))
        except Exception:
            ruta.unlink(missing_ok=True)
            raise _Error("No he podido leer ese archivo: puede que esté dañado.")
        return _libro(libro)

    @app.delete("/api/libros/{libro_id}", status_code=204)
    def quitar(libro_id: int):
        with abrir_base() as base:
            libro = next((lb for lb in base.libros() if lb.id == libro_id), None)
            if libro is None:
                raise _Error("Ese libro ya no está en la base.", 404)
            base.quitar(libro_id)
        copia = Path(libro.ruta).resolve()
        if copia.is_relative_to(rutas.biblioteca.resolve()):
            copia.unlink(missing_ok=True)
        return Response(status_code=204)

    @app.post("/api/recalcular")
    def recalcular():
        with abrir_base() as base:
            return {"avisos": base.recalcular()}

    @app.post("/api/entrenar")
    def entrenar_detector():
        with abrir_base() as base:
            ok, motivo = puede_entrenar(base)
            if not ok:
                raise _Error(motivo)
            try:
                medicion = entrenar(base, rutas.modelo)
            except ValueError as e:
                raise _Error(str(e))
        estado.detector = Detector.cargar(rutas.modelo)
        return _medicion(medicion)

    return app


# --- Arranque con los ajustes reales -------------------------------------------------------

def app_desde_entorno(entorno: Mapping[str, str] | None = None) -> FastAPI:
    """Ajustes del .env/entorno. Sin clave de Anthropic arranca igual (solo el nivel rápido).
    Con DETECTAME_FALSO=1, Claude, Pangram y (si no hay modelo entrenado) el detector son de demostración."""
    try:
        ajustes = cargar_ajustes(entorno)
        sin_clave = False
    except SinClaveAnthropic:
        ajustes = replace(cargar_ajustes({**(entorno if entorno is not None else os.environ), "ANTHROPIC_API_KEY": "-"}),
                          clave_anthropic="")
        sin_clave = True
    entorno = entorno if entorno is not None else os.environ  # cargar_ajustes ya leyó el .env
    rutas = Rutas.desde_entorno(entorno)
    demo = entorno.get("DETECTAME_FALSO", "").strip() == "1"
    detector = Detector.cargar(rutas.modelo) if rutas.modelo.exists() else None
    if demo:
        from detectame.demo import ClaudeDemo, DetectorDemo, PangramDemo

        claude, pangram = ClaudeDemo(), PangramDemo()
        detector = detector or DetectorDemo()
        ajustes = replace(ajustes, clave_pangram=ajustes.clave_pangram or "demo")
    else:
        import anthropic
        from pangram import PangramText

        claude = None if sin_clave else anthropic.Anthropic(api_key=ajustes.clave_anthropic)
        pangram = PangramText(api_key=ajustes.clave_pangram) if ajustes.clave_pangram else None
    deps = Dependencias(pangram=pangram, claude=claude, ajustes=ajustes, base=None, rasgos=cargar_rasgos(), detector=detector)
    return crear_app(deps, rutas, demo=demo)


_app: FastAPI | None = None


def __getattr__(nombre: str):
    """`detectame.web.app` se construye al pedirlo (uvicorn), no al importar el módulo."""
    global _app
    if nombre == "app":
        if _app is None:
            _app = app_desde_entorno()
        return _app
    raise AttributeError(nombre)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app_desde_entorno(), host=HOST, port=PUERTO)
