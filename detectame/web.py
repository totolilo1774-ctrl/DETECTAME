"""Servidor local de Detectame: la página y su API (spec §7.3–§7.7).

Arranque: `python -m detectame` (lo normal) o `python -m detectame.web`, que escribe la dirección de
entrada con la contraseña de la sesión (sin ella la página y la API responden 401).
Solo escucha en 127.0.0.1: es una aplicación de escritorio servida al navegador del autor. Solo
admite las cabeceras Host 127.0.0.1:<puerto> y localhost:<puerto> (DETECTAME_PUERTO, 8765 por
defecto; si se arranca uvicorn en otro puerto hay que poner esa variable igual).

La base SQLite no se comparte entre hilos, así que cada petición (y cada análisis en segundo
plano) abre su propia conexión a `rutas.base` y la cierra al terminar.
"""

import hashlib
import json
import logging
import os
import sqlite3
import re
import secrets
import threading
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from detectame import __version__
from detectame.actualizador import (
    ErrorActualizacion, comprobar_actualizacion, descargar_instalador, lanzar_instalador_actualizacion,
)
from detectame.analisis import (
    MOTIVO_INTERNO, ClaveInvalida, Dependencias, TextoCorto, analizar, comprobar_longitud, motivo_claude, presupuestar,
)
from detectame.anexo import cargar_anexo
from detectame.claude_lector import Hallazgo, LecturaClaude, leer_con_claude, verificar
from detectame.comparador import comparar
from detectame.config import (
    SinClaveAnthropic, cargar_ajustes, env_de_desarrollo, guardar_claves, leer_entorno, leer_env,
)
from detectame.detector import FUENTES_CONTROL_MIN, PALABRAS_CONTROL_MIN, Detector, Medicion, entrenar, puede_entrenar
from detectame.docx_anotado import anotar_docx
from detectame.estilo_autor import analizar_estilo_autor
from detectame.evaluacion import PAGINA_PRUEBA_CADUCADA, evaluar_prueba
from detectame.formato import num
from detectame.humanizador import proponer as proponer_alternativas
from detectame.legal import DOCUMENTOS as DOCUMENTOS_LEGALES, DocumentoNoEncontrado, documento as documento_legal
from detectame.informe_pdf import TITULO_BASE_ACTUAL, generar_pdf, validar_informe_dict
from detectame.metricas import buscar_rasgos, calcular_metricas, cargar_rasgos
from detectame.metricas import METRICAS
from detectame.preferencias import (
    VARIEDADES, EstiloRechazado, Preferencias, anadir_estilo, cargar_preferencias, guardar_preferencias,
    nombre_variedad, quitar_estilo, ruta_preferencias,
)
from detectame.referencia import (
    AVISO_BASE_INICIAL_ANTIGUA,
    AUTOR_DESCONOCIDO, CAPA_CONTROL, CAPAS, CAPAS_ORIGINALES, PALABRAS_MINIMAS, RUTA_BASE_INICIAL, BaseInicialAntigua,
    BaseReferencia, Libro, LibroRechazado, _desde_nombre, es_de_serie, proponer_metadatos, resumen_base_inicial,
)
from detectame.rutas import carpeta_datos, ruta_biblioteca, ruta_paquete
from detectame.sesiones import borrar_sesion, cargar_sesion, guardar_sesion, listar_sesiones
from detectame.textos import Tramo, contar_palabras, leer_archivo, trocear
from detectame.vista import fecha_texto, recomponer, vista_bloque, vista_informe, vista_presupuesto

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
PUERTO = 8765
ESTATICOS = ruta_paquete("static")
CARPETA_IA_EJEMPLO = ruta_paquete("datos", "ia_ejemplo")
MIN_PALABRAS_PEGADO = 150  # un texto de IA pegado más corto no sirve de muestra
MODOS = ("corrector", "juez")
NIVELES = ("rapido", "completo")
SIN_CLAVE = "Falta la clave de Anthropic: el análisis completo necesita a Claude. El rápido funciona sin ella."
SIN_CONEXION = (
    "Estás trabajando sin conexión: Detectame no envía nada a Anthropic ni a Pangram, así que el análisis completo "
    "y las propuestas de reescritura no están disponibles. El análisis rápido funciona igual. Puedes cambiarlo "
    "en Ajustes, «Trabajar sin conexión»."
)
AVISO_SIN_CONEXION_BLOQUE = (
    "Sin conexión: el tramo se ha reanalizado solo con las cifras, sin enviar nada a Claude."
)
NOMBRES_CAPA = {
    "clasicos": "clásicos", "moderna": "moderna", "propia": "tus libros",
    "traducida": "traducciones", "ia_control": "IA de control",
}
_PROHIBIDOS = re.compile(r'[<>:"|?*\x00-\x1f]')
_RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MAX_BYTES_NOMBRE = 255
MAX_RUTA_WINDOWS = 240
LIMITE_ARCHIVO = 100 * 1024 * 1024  # por archivo subido
LIMITE_PETICION = LIMITE_ARCHIVO + 1024 * 1024  # cuerpo entero: un archivo y sus campos
LIMITE_CARACTERES = 5_000_000  # texto de un análisis
TROZO = 1024 * 1024
SOLO_LOCAL = "Petición rechazada: Detectame solo atiende a su propia página, abierta en este ordenador."
_METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}

# Contraseña de la sesión: se crea al arrancar y solo la conocen el lanzador (que abre la ventana con
# /entrar?t=…) y la carpeta de datos del usuario. La página la lleva en una cookie HttpOnly y
# SameSite=Strict; los programas (pruebas, prueba de humo) pueden mandarla en esta cabecera.
CABECERA_TOKEN = "X-Detectame-Token"
SIN_PERMISO = (
    "Esta ventana no tiene permiso para usar Detectame (puede que el programa se haya reiniciado). "
    "Ciérrala y abre Detectame desde su icono."
)
PAGINA_SIN_PERMISO = (
    "<!doctype html><html lang='es'><meta charset='utf-8'><title>Detectame</title>"
    "<link rel='stylesheet' href='/static/estilo.css'><script src='/static/tema.js'></script>"
    "<main><section class='caja pantalla-cerrado'><h2>Abre Detectame desde su icono</h2>"
    "<p>Esta página no tiene permiso para usar Detectame: puede que el programa se haya reiniciado o que "
    "la hayas abierto escribiendo la dirección a mano. Ciérrala y abre Detectame desde su icono del "
    "escritorio o del menú Inicio.</p></section></main></html>"
)
ERROR_INTERNO = "Error interno del programa. Los detalles han quedado en el archivo detectame.log de tu carpeta de datos."
SIN_LONGITUD = "La petición no dice su tamaño: Detectame solo acepta envíos con tamaño conocido."
CABECERAS_SEGURIDAD = {
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": (
        "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_SIN_TOKEN = {"/api/salud", "/entrar"}  # el lanzador pregunta por la salud; /entrar es donde se entrega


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

    @property
    def config(self) -> Path:
        return self.datos / "config.env"

    @classmethod
    def desde_entorno(cls, entorno: Mapping[str, str]) -> "Rutas":
        """Usa `carpeta_datos` y `ruta_biblioteca`, respetando DETECTAME_DATOS y DETECTAME_BIBLIOTECA."""
        return cls(carpeta_datos(entorno), ruta_biblioteca(entorno))


def _recortar_bytes(texto: str, maximo: int) -> str:
    return texto.encode("utf-8")[:max(maximo, 0)].decode("utf-8", errors="ignore")


def nombre_seguro(nombre: str | None, carpeta: Path) -> Path:
    """Reserva (crea vacío) y devuelve un archivo dentro de `carpeta` para guardar una subida:
    sin componentes de ruta, sin caracteres ni nombres que Windows no admite (CON, NUL, COM1…,
    puntos o espacios finales), con 255 bytes como mucho y sin pisar uno que ya exista
    («libro (2).epub»). Se crea con «xb», así que dos subidas a la vez no se pisan."""
    limpio = (nombre or "").replace("\\", "/").rsplit("/", 1)[-1]
    limpio = _PROHIBIDOS.sub("_", limpio).strip().lstrip(".").rstrip(". ").strip()
    if limpio.split(".", 1)[0].upper() in _RESERVADOS:
        limpio = "_" + limpio
    ruta = Path(limpio)
    sufijo = ruta.suffix if len(ruta.suffix.encode("utf-8")) <= 32 and " " not in ruta.suffix else ""
    raiz = (limpio[: len(limpio) - len(sufijo)] if sufijo else limpio).rstrip(". ") or "libro"
    prefijo_len = len(str(carpeta.resolve())) + 1  # carpeta + separador (límite MAX_PATH en Windows)
    n = 1
    while True:
        cola = (f" ({n})" if n > 1 else "") + sufijo
        max_bytes = MAX_BYTES_NOMBRE - len(cola.encode("utf-8"))
        max_chars = max(MAX_RUTA_WINDOWS - prefijo_len - len(cola), 1)
        base = _recortar_bytes(raiz[:max_chars], max_bytes).rstrip(". ") or "libro"
        if base.split(".", 1)[0].rstrip(". ").upper() in _RESERVADOS:
            base = _recortar_bytes(("_" + base)[:max_chars], max_bytes).rstrip(". ") or "_libro"
        ruta = carpeta / f"{base}{cola}"
        try:
            with open(ruta, "xb"):
                return ruta
        except FileExistsError:
            n += 1


# --- Tareas en segundo plano ---------------------------------------------------------------

# Techo de análisis en memoria (cada informe de una novela ocupa decenas de MB). Solo se alcanza con
# muchos análisis en menos de VIDA_TAREA: entonces se van los terminados más viejos.
MAX_TAREAS = 20
VIDA_TAREA = 3600.0  # segundos que se guarda, como mínimo, un análisis terminado
ESPERA_RECALCULO = "Se está recalculando la base: espera a que termine para entrenar el detector."
ESPERA_ENTRENAMIENTO = "Se está entrenando el detector: espera a que termine para recalcular la base."


def _ahora() -> float:
    return time.monotonic()


@dataclass
class Tarea:
    total: int
    estado: str = "en_curso"
    hecho: int = 0
    informe: dict | None = None
    error: str | None = None
    modo: str = ""
    creada: float = 0.0
    terminada: float | None = None  # _ahora() al acabar, bien o mal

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
    claves_externas_origen: dict[str, str] = field(default_factory=dict)
    tareas: dict[str, Tarea] = field(default_factory=dict)
    cerrojo: threading.Lock = field(default_factory=threading.Lock)
    recalculo: dict | None = None  # {"hecho", "total", "titulo"} mientras se recalcula la base
    entrenando: bool = False
    aviso_detector: str | None = None  # el modelo guardado no se pudo usar: por qué y qué hacer
    pref: Preferencias = field(default_factory=Preferencias)  # preferencias.json de la carpeta de datos


def _podar_tareas(tareas: dict[str, Tarea]) -> None:
    """Con `estado.cerrojo` tomado. Nunca se borran las que están en curso ni la última de cada modo.
    Las terminadas hace más de VIDA_TAREA se van; las recientes solo si se pasa del techo MAX_TAREAS,
    empezando por las que terminaron antes."""
    ahora = _ahora()
    ultimas = {}
    for id_tarea, t in tareas.items():  # los dict guardan el orden de inserción: la última gana
        ultimas[t.modo] = id_tarea
    protegidas = set(ultimas.values()) | {i for i, t in tareas.items() if t.terminada is None}
    for id_tarea, t in list(tareas.items()):
        if id_tarea not in protegidas and ahora - t.terminada > VIDA_TAREA:
            del tareas[id_tarea]
    sobran = len(tareas) - MAX_TAREAS
    if sobran > 0:
        candidatas = sorted((i for i in tareas if i not in protegidas), key=lambda i: tareas[i].terminada)
        for id_tarea in candidatas[:sobran]:
            del tareas[id_tarea]


class SinConexion(ConnectionError):
    """Se ha intentado llamar a Anthropic o a Pangram con «Trabajar sin conexión» encendido."""


class _Vigilado:
    """Envuelve el cliente de Claude o de Pangram: con «Trabajar sin conexión» encendido, cualquier uso
    lanza `SinConexion` antes de que salga nada del ordenador (también a mitad de un análisis)."""

    __slots__ = ("_real", "_apagado")

    def __init__(self, real, apagado):
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "_apagado", apagado)

    def __getattr__(self, nombre: str):
        if self._apagado():
            raise SinConexion(SIN_CONEXION)
        return getattr(self._real, nombre)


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


class PeticionHumanizar(BaseModel):
    texto: str
    inicio: int
    fin: int
    modo: str = "corrector"


MAX_HALLAZGOS_PREVIOS = 500


class HallazgoPrevio(BaseModel):
    """Un hallazgo de Claude que la página ya tenía en el tramo: se conserva si Claude no puede releerlo."""

    cita: str
    rasgos: list[str] = []
    explicacion: str = ""
    sugerencia: str | None = None
    intensidad: int = 1
    opinion_del_modelo: bool = False


class PeticionReanalizarBloque(BaseModel):
    texto: str
    modo: str = "corrector"
    nivel: str = "rapido"
    hallazgos_previos: list[HallazgoPrevio] = []


class PeticionFicha(BaseModel):
    autor: str = ""
    titulo: str = ""
    anio: str = ""


class PeticionPegarIA(BaseModel):
    texto: str
    ia: str
    titulo: str = ""


class PeticionInformePDF(BaseModel):
    informe: dict[str, Any]
    para: str = "jurado"  # «jurado» (el del juez) o «autor» (el informe para el autor)


class PeticionPreferencias(BaseModel):
    sin_conexion: bool | None = None
    variedad: str | None = None


class PeticionEstilo(BaseModel):
    clave: str | None = None  # id de un rasgo o de una medida
    expresion: str | None = None  # o una expresión literal


class TramoInforme(BaseModel):
    inicio: int
    fin: int


class CapituloInforme(TramoInforme):
    titulo: str = ""


class GrupoInforme(TramoInforme):
    probabilidad: float


class PeticionRecomponer(BaseModel):
    texto: str
    capitulos: list[CapituloInforme]
    grupos: list[GrupoInforme]
    veredicto: dict[str, Any] | None = None


class PeticionConfiguracion(BaseModel):
    anthropic: str | None = None
    pangram: str | None = None


class PeticionEstiloAutor(BaseModel):
    texto: str


class PeticionGuardarSesion(BaseModel):
    informe: dict[str, Any]
    modo: str = "corrector"
    titulo: str | None = None
    etiqueta: str | None = None
    sesion_id: str | None = None


_servidor_activo: Any = None


def registrar_servidor(servidor: Any) -> None:
    """Guarda el `uvicorn.Server` en curso para que `/api/salir` pueda detenerlo limpiamente."""
    global _servidor_activo
    _servidor_activo = servidor


def _apagar() -> None:
    """Señala el cierre limpio del servidor tras un instante para que llegue la respuesta 202."""
    servidor = _servidor_activo
    if servidor is None:
        return

    def _detener() -> None:
        time.sleep(0.15)
        servidor.should_exit = True

    threading.Thread(target=_detener, daemon=True).start()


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
    d["anio_texto"] = "—" if lb.anio is None else str(lb.anio)
    d["de_serie"] = es_de_serie(lb.ruta)  # viene con el programa (base de partida): no tiene archivo
    return d


async def _leer_limitado(archivo: UploadFile, destino=None) -> bytes:
    """Lee la subida por trozos y corta con 413 si pasa de LIMITE_ARCHIVO. Con `destino` (archivo
    abierto), escribe ahí y no guarda nada en memoria."""
    partes, total = [], 0
    while trozo := await archivo.read(TROZO):
        total += len(trozo)
        if total > LIMITE_ARCHIVO:
            raise _Error(_demasiado_grande(), 413)
        if destino is None:
            partes.append(trozo)
        else:
            destino.write(trozo)
    return b"".join(partes)


def _linea_ia(nombres: list[str], palabras: int) -> str:
    """Cuánto hay en la capa de IA y cuánto pide el entrenamiento, en una línea."""
    falta = f"para entrenar hacen falta {FUENTES_CONTROL_MIN} IA y {num(PALABRAS_CONTROL_MIN)} palabras."
    if not nombres and not palabras:
        return f"En la capa de IA todavía no tienes textos; {falta}"
    quienes = f" ({', '.join(nombres)})" if nombres else ""
    return f"En la capa de IA tienes textos de {num(len(nombres))} IA{quienes} y {num(palabras)} palabras; {falta}"


def _conservar_hallazgos(texto: str, previos: list, evidencias: list, rasgos: list, modo: str) -> list:
    """Los hallazgos anteriores cuya cita sigue en el tramo, recolocados y con las cifras de ahora
    (con la misma verificación que una lectura nueva de Claude). Los que ya no están se pierden."""
    ids = {r.id for r in rasgos}
    conservados, vistos = [], set()
    for h in previos:  # uno a uno, para saber de qué hallazgo anterior sale cada uno
        lectura = LecturaClaude(lectura_global="mixto", resumen="", hallazgos=[Hallazgo(
            cita=h.cita, rasgos=list(h.rasgos), explicacion=h.explicacion, sugerencia=h.sugerencia,
            intensidad=min(max(int(h.intensidad), 1), 3),
        )])
        for v in verificar(texto, lectura, ids, evidencias, modo).hallazgos:
            if (v.tramo.inicio, v.tramo.fin) in vistos:
                continue  # dos hallazgos anteriores con la misma cita: uno basta
            vistos.add((v.tramo.inicio, v.tramo.fin))
            # Se rehace igual que en una lectura nueva (rasgos desconocidos o ninguno = opinión de Claude),
            # y una opinión ya marcada como tal lo sigue siendo.
            v.opinion_del_modelo = v.opinion_del_modelo or h.opinion_del_modelo
            conservados.append(v)
    conservados.sort(key=lambda v: v.tramo.inicio)
    return conservados


def _n_explicaciones(n: int) -> str:
    return "la explicación" if n == 1 else f"las {num(n)} explicaciones"


def _demasiado_grande() -> str:
    return f"El archivo es demasiado grande: el máximo son {num(LIMITE_ARCHIVO / (1024 * 1024))} MB por archivo."


def _comprobar_texto(texto: str) -> None:
    if len(texto) > LIMITE_CARACTERES:
        raise _Error(f"El texto es demasiado largo: el máximo son {num(LIMITE_CARACTERES)} caracteres.", 413)


NOTA_BASE_INICIAL = (
    "Son novelas y cuentos de los siglos XIX y XX en dominio público: de la base solo vienen sus cifras, no "
    "sus textos. Es una base de época: añade también novela moderna y tus propios libros para que las "
    "comparaciones se parezcan más a lo que escribes."
)


def _poner_al_dia_base_inicial(ruta_base: Path, origen: Path) -> None:
    """Crea la base si no existe y, si sus clásicos de serie se midieron con otra versión y el programa
    trae unos al día, los cambia por los nuevos (así «se recalculan al actualizar el programa»)."""
    base = BaseReferencia(ruta_base)
    try:
        if base.obras_de_serie() and base.hay_pendientes() and resumen_base_inicial(origen)["version_al_dia"]:
            if any(es_de_serie(lb.ruta) for lb in base.pendientes()):
                base.importar_base_inicial(origen)
    except Exception:  # nunca impide arrancar
        log.exception("No se han podido poner al día los clásicos de serie")
    finally:
        base.cerrar()


def crear_app(
    deps: Dependencias,
    rutas: Rutas,
    demo: bool = False,
    puerto: int = PUERTO,
    hosts: set[str] | None = None,
    claves_externas: Mapping[str, str] | None = None,
    token: str | None = None,
    aviso_detector: str | None = None,
    base_inicial: Path | None = None,
) -> FastAPI:
    """`deps.base` no se usa: cada hilo abre la suya en `rutas.base`.
    `hosts`: cabeceras Host admitidas; por defecto 127.0.0.1 y localhost en `puerto` (contra el
    DNS rebinding). Las peticiones que cambian algo y vienen de otro origen se rechazan con 403.
    `token`: contraseña de la sesión (si falta, se crea una al azar; queda en `app.state.token`).
    Sin ella, la página y la API responden 401 (salvo /api/salud y /entrar).
    `aviso_detector`: por qué no se pudo cargar el detector guardado (se muestra en «Biblioteca»)."""
    estado = _Estado(deps, rutas, demo, deps.detector, dict(claves_externas or {}), aviso_detector=aviso_detector)
    origen_inicial = Path(base_inicial or RUTA_BASE_INICIAL)
    archivo_pref = ruta_preferencias(rutas.datos)
    estado.pref = cargar_preferencias(archivo_pref)
    estado.deps = replace(deps, ajustes=replace(deps.ajustes, variedad=estado.pref.variedad))
    admitidos = set(hosts) if hosts is not None else {f"{HOST}:{puerto}", f"localhost:{puerto}"}
    token = token or secrets.token_urlsafe(32)
    cookie = f"detectame_sesion_{puerto}"  # las cookies no distinguen puertos: el nombre sí
    rutas.datos.mkdir(parents=True, exist_ok=True)
    rutas.biblioteca.mkdir(parents=True, exist_ok=True)
    _poner_al_dia_base_inicial(rutas.base, origen_inicial)  # crea la base vacía si no existe

    app = FastAPI(title="Detectame", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.detectame = estado
    app.state.token = token
    app.mount("/static", StaticFiles(directory=ESTATICOS), name="static")

    def _token_valido(dado: str | None) -> bool:
        return bool(dado) and secrets.compare_digest(dado.encode("utf-8"), token.encode("utf-8"))

    def _con_permiso(request: Request) -> bool:
        return _token_valido(request.headers.get(CABECERA_TOKEN)) or _token_valido(request.cookies.get(cookie))

    @contextmanager
    def abrir_base() -> Iterator[BaseReferencia]:
        base = BaseReferencia(rutas.base)
        try:
            yield base
        finally:
            base.cerrar()

    def sin_conexion() -> bool:
        return estado.pref.sin_conexion

    def deps_ahora() -> Dependencias:
        """Las dependencias de ahora, con Claude y Pangram vigilados por «Trabajar sin conexión»."""
        d = estado.deps
        return replace(
            d,
            claude=None if d.claude is None else _Vigilado(d.claude, sin_conexion),
            pangram=None if d.pangram is None else _Vigilado(d.pangram, sin_conexion),
        )

    def guardar_pref(nueva: Preferencias) -> None:
        guardar_preferencias(archivo_pref, nueva)
        estado.pref = nueva

    def vista_pref() -> dict:
        p = estado.pref
        return {
            "sin_conexion": p.sin_conexion,
            "variedad": p.variedad,
            "variedad_texto": nombre_variedad(p.variedad),
            "variedades": [{"clave": k, "nombre": v["nombre"]} for k, v in VARIEDADES.items()],
            "estilo": p.estilo,
        }

    async def _filtrar(request: Request, siguiente) -> Response:
        host = request.headers.get("host", "")
        if host not in admitidos:
            return JSONResponse({"error": SOLO_LOCAL}, status_code=403)
        if request.method not in _METODOS_SEGUROS:
            origen = request.headers.get("origin")
            sitio = request.headers.get("sec-fetch-site")
            if (origen is not None and origen != f"http://{host}") or sitio in ("cross-site", "same-site"):
                return JSONResponse({"error": SOLO_LOCAL}, status_code=403)
            longitud = request.headers.get("content-length")
            if longitud is None and request.headers.get("transfer-encoding"):
                # Troceada y sin tamaño: el tope de LIMITE_PETICION no se podría comprobar antes de leerla.
                return JSONResponse({"error": SIN_LONGITUD}, status_code=411)
            if longitud is not None:
                if not longitud.isdigit():
                    return JSONResponse({"error": "Cabecera Content-Length no válida."}, status_code=400)
                if int(longitud) > LIMITE_PETICION:
                    return JSONResponse({"error": _demasiado_grande()}, status_code=413)
        ruta = request.url.path
        protegida = ruta in ("/", "/resultados") or (ruta.startswith("/api/") and ruta not in _SIN_TOKEN)
        if protegida and not _con_permiso(request):
            if ruta.startswith("/api/"):
                return JSONResponse({"error": SIN_PERMISO}, status_code=401)
            return HTMLResponse(PAGINA_SIN_PERMISO, status_code=401)
        est_prueba = evaluar_prueba(rutas.datos)
        if est_prueba.caducada and ruta != "/api/salud":
            if ruta.startswith("/api/"):
                return JSONResponse({"error": "Tu semana de prueba de Detectame ha terminado."}, status_code=403)
            return HTMLResponse(PAGINA_PRUEBA_CADUCADA, status_code=200)
        try:
            return await siguiente(request)
        except Exception:
            log.exception("Error no previsto en %s %s", request.method, ruta)
            return JSONResponse({"error": ERROR_INTERNO}, status_code=500)

    @app.middleware("http")
    async def solo_local(request: Request, siguiente):
        respuesta = await _filtrar(request, siguiente)
        for nombre, valor in CABECERAS_SEGURIDAD.items():
            respuesta.headers.setdefault(nombre, valor)
        if request.url.path.startswith("/static/") or request.url.path in ("/", "/resultados"):
            # Sin esto el navegador adivina cuánto guardar la página y sus scripts: tras actualizar el
            # programa, la ventana podía seguir con los de la versión anterior. «no-cache» los guarda,
            # pero pregunta antes de usarlos (con la etag, en local no cuesta nada).
            respuesta.headers.setdefault("Cache-Control", "no-cache")
        return respuesta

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

    @app.get("/resultados")
    def resultados():
        """Ventana aparte con veredicto, resumen, fragmento y lista; se sincroniza con la principal en el navegador."""
        return FileResponse(ESTATICOS / "resultados.html")

    @app.get("/entrar")
    def entrar(t: str = ""):
        """Donde el lanzador abre la ventana o el navegador: cambia la contraseña de la dirección por una
        cookie de la sesión y lleva a la portada (así la contraseña no se queda a la vista en la barra)."""
        if not _token_valido(t):
            return HTMLResponse(PAGINA_SIN_PERMISO, status_code=401)
        respuesta = RedirectResponse("/", status_code=303)
        respuesta.set_cookie(cookie, token, httponly=True, samesite="strict", path="/")
        return respuesta

    @app.get("/api/salud")
    def salud():
        est_prueba = evaluar_prueba(rutas.datos)
        res: dict[str, Any] = {"ok": True, "version": __version__}
        if est_prueba.es_prueba:
            res["prueba"] = {
                "es_prueba": True,
                "caducada": est_prueba.caducada,
                "dias_restantes": est_prueba.dias_restantes,
                "dias_totales": est_prueba.dias_totales,
            }
        return res

    @app.get("/api/rasgos")
    def rasgos_de_ia():
        """El anexo «Rasgos de IA»: qué delata un texto generado, con ejemplos ya subrayados."""
        return cargar_anexo()

    @app.get("/api/legal/{clave}")
    def ver_legal(clave: str):
        """Condiciones de uso, aviso de privacidad o avisos de terceros, en bloques de texto plano
        (la página los pinta con textContent: aquí no viaja HTML)."""
        if clave not in DOCUMENTOS_LEGALES:
            raise _Error("No existe ese documento.", 404)
        try:
            return documento_legal(clave)
        except DocumentoNoEncontrado:
            log.exception("Falta el documento legal %s", clave)
            raise _Error("No encuentro ese documento: puede que la instalación esté incompleta.", 500) from None

    @app.get("/api/estado")
    def ver_estado():
        with estado.cerrojo:
            d_actual = estado.deps
            res: dict[str, Any] = {
                "version": __version__,
                "version_texto": f"Detectame {__version__}",
                "demo": demo,
                "claude": d_actual.claude is not None,
                "pangram": d_actual.pangram is not None,
                "detector": estado.detector is not None,
                "sin_conexion": estado.pref.sin_conexion,
                "variedad": estado.pref.variedad,
                "variedad_texto": nombre_variedad(estado.pref.variedad),
            }
            if estado.claves_externas_origen:
                en_archivo = leer_env(rutas.config)
                ext = {
                    "anthropic": bool(
                        (v := estado.claves_externas_origen.get("ANTHROPIC_API_KEY", "").strip())
                        and v != en_archivo.get("ANTHROPIC_API_KEY", "").strip()
                    ),
                    "pangram": bool(
                        (v := estado.claves_externas_origen.get("PANGRAM_API_KEY", "").strip())
                        and v != en_archivo.get("PANGRAM_API_KEY", "").strip()
                    ),
                }
                if any(ext.values()):
                    res["claves_externas"] = ext
            return res

    def _estado_claves() -> dict[str, bool]:
        en_archivo = leer_env(rutas.config)
        a_archivo = bool(en_archivo.get("ANTHROPIC_API_KEY", "").strip())
        p_archivo = bool(en_archivo.get("PANGRAM_API_KEY", "").strip())
        if demo:
            return {"anthropic": a_archivo, "pangram": p_archivo}
        d_actual = estado.deps
        return {
            "anthropic": a_archivo or d_actual.claude is not None,
            "pangram": p_archivo or d_actual.pangram is not None,
        }

    @app.get("/api/configuracion")
    def ver_configuracion():
        with estado.cerrojo:
            return _estado_claves()

    @app.post("/api/configuracion")
    def actualizar_configuracion(p: PeticionConfiguracion):
        with estado.cerrojo:
            guardar_claves(p.anthropic, p.pangram, ruta=rutas.config)
            if not demo and (p.anthropic is not None or p.pangram is not None):
                d_actual = estado.deps
                ajustes = d_actual.ajustes
                claude = d_actual.claude
                pangram = d_actual.pangram
                if p.anthropic is not None:
                    limpia = p.anthropic.replace("\r", "").replace("\n", "").strip()
                    if limpia:
                        claude = cliente_claude(limpia)
                        ajustes = replace(ajustes, clave_anthropic=limpia)
                    else:
                        claude = None
                        ajustes = replace(ajustes, clave_anthropic="")
                if p.pangram is not None:
                    limpia = p.pangram.replace("\r", "").replace("\n", "").strip()
                    if limpia:
                        pangram = cliente_pangram(limpia)
                        ajustes = replace(ajustes, clave_pangram=limpia)
                    else:
                        pangram = None
                        ajustes = replace(ajustes, clave_pangram=None)
                estado.deps = replace(d_actual, claude=claude, pangram=pangram, ajustes=ajustes)
            return _estado_claves()

    @app.get("/api/preferencias")
    def ver_preferencias():
        with estado.cerrojo:
            return vista_pref()

    @app.post("/api/preferencias")
    def cambiar_preferencias(p: PeticionPreferencias):
        """«Trabajar sin conexión» y «Variedad del español». Se guardan en preferencias.json."""
        with estado.cerrojo:
            nueva = estado.pref
            if p.variedad is not None:
                if p.variedad not in VARIEDADES:
                    raise _Error("Esa variedad del español no está en la lista.")
                nueva = replace(nueva, variedad=p.variedad)
            if p.sin_conexion is not None:
                nueva = replace(nueva, sin_conexion=bool(p.sin_conexion))
            guardar_pref(nueva)
            estado.deps = replace(estado.deps, ajustes=replace(estado.deps.ajustes, variedad=nueva.variedad))
            return vista_pref()

    def _claves_validas() -> dict[str, str]:
        nombres = {r.id: r.nombre for r in estado.deps.rasgos}
        anexo_metricas = {m["id"]: m["nombre"] for m in cargar_anexo()["metricas"]}
        return {**{m: anexo_metricas.get(m, m) for m in METRICAS}, **nombres}

    @app.get("/api/estilo")
    def ver_estilo():
        with estado.cerrojo:
            return {"estilo": estado.pref.estilo}

    @app.post("/api/estilo")
    def anadir_a_mi_estilo(p: PeticionEstilo):
        """«Esto es mi estilo»: un rasgo (o medida) o una expresión deja de marcarse en el corrector."""
        clave = (p.clave or "").strip()
        nombres = _claves_validas()
        if clave and clave not in nombres:
            raise _Error("Ese rasgo no existe.")
        with estado.cerrojo:
            try:
                nueva, entrada = anadir_estilo(
                    estado.pref, clave=clave or None, nombre=nombres.get(clave), expresion=p.expresion,
                )
            except EstiloRechazado as e:
                raise _Error(str(e))
            guardar_pref(nueva)
            return {"entrada": entrada, "estilo": nueva.estilo}

    @app.delete("/api/estilo/{id_entrada}")
    def quitar_de_mi_estilo(id_entrada: str):
        with estado.cerrojo:
            try:
                nueva = quitar_estilo(estado.pref, id_entrada)
            except EstiloRechazado as e:
                raise _Error(str(e), 404)
            guardar_pref(nueva)
            return {"estilo": nueva.estilo}

    @app.post("/api/salir")
    def salir():
        _apagar()
        return JSONResponse({"estado": "apagando"}, status_code=202)

    @app.get("/api/actualizacion")
    async def ver_actualizacion():
        """Consulta si hay una versión más nueva en GitHub Releases (nunca en modo sin conexión)."""
        if sin_conexion():
            raise _Error("Trabajas sin conexión: desactívalo en «Cómo trabajas» para buscar actualizaciones.", 409)
        try:
            info = await run_in_threadpool(comprobar_actualizacion)
        except ErrorActualizacion as e:
            raise _Error(str(e), 502)
        return asdict(info)

    @app.post("/api/actualizacion/instalar")
    async def instalar_actualizacion():
        """Descarga el instalador oficial, lo lanza encima sin borrar tus libros y cierra Detectame."""
        if sin_conexion():
            raise _Error("Trabajas sin conexión: desactívalo en «Cómo trabajas» para actualizar.", 409)
        with estado.cerrojo:
            if estado.recalculo is not None or estado.entrenando:
                raise _Error("Espera a que termine el recálculo o el entrenamiento antes de actualizar.", 409)
        try:
            info = await run_in_threadpool(comprobar_actualizacion)
        except ErrorActualizacion as e:
            raise _Error(str(e), 502)
        if not info.hay_actualizacion or not info.url_descarga or not info.nombre_archivo:
            raise _Error(info.mensaje or f"Detectame ya está en la última versión ({__version__}).", 409)
        try:
            ruta = await run_in_threadpool(
                descargar_instalador,
                info.url_descarga,
                info.nombre_archivo,
                sha256_esperado=info.sha256,
            )
        except ErrorActualizacion as e:
            raise _Error(str(e), 502)
        exe_local = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Detectame" / "Detectame.exe"
        lanzar_instalador_actualizacion(ruta, exe_local if exe_local.exists() else None)
        _apagar()
        return JSONResponse({
            "iniciada": True,
            "version_nueva": info.version_nueva,
            "mensaje": f"Descarga lista ({info.version_nueva}). Detectame se cerrará un momento para actualizarse y volverá a abrirse solo.",
        }, status_code=202)

    # --- Análisis ------------------------------------------------------------

    @app.post("/api/leer")
    async def leer(archivo: UploadFile = File(...)):
        datos = await _leer_limitado(archivo)
        try:
            texto = await run_in_threadpool(leer_archivo, archivo.filename or "", datos)
        except ValueError as e:
            raise _Error(str(e))
        except Exception:
            log.exception("No se ha podido leer un archivo subido (%s)", Path(archivo.filename or "").suffix or "sin extensión")
            raise _Error("No he podido leer ese archivo: puede que esté dañado.")
        _comprobar_texto(texto)
        return {"texto": texto}

    def _nivel(nivel: str) -> str:
        if nivel not in NIVELES:
            raise _Error("Nivel de análisis desconocido: elige «rápido» o «completo».")
        return nivel

    @app.post("/api/presupuesto")
    def presupuesto(p: PeticionPresupuesto):
        nivel = _nivel(p.nivel)
        _comprobar_texto(p.texto)
        return vista_presupuesto(presupuestar(p.texto, estado.deps.ajustes, nivel), nivel)

    def _trabajar(id_tarea: str, tarea: Tarea, texto: str, modo: str, nivel: str) -> None:
        def progreso(hechos: int, total: int) -> None:
            with estado.cerrojo:
                tarea.hecho, tarea.total = hechos, total

        try:
            with abrir_base() as base:
                d_actual = deps_ahora()
                d = replace(d_actual, base=base, detector=estado.detector)
                informe = analizar(texto, modo, d, nivel=nivel, progreso=progreso)
                # «Esto es mi estilo» solo vale para los textos propios (corrector), no para juzgar los ajenos.
                estilo = list(estado.pref.estilo) if modo == "corrector" else None
                vista = vista_informe(informe, d_actual.rasgos, estilo)
                vista["palabras_por_capa"] = {capa: base.palabras((capa,)) for capa in CAPAS}
                vista["variedad"] = d_actual.ajustes.variedad
            with estado.cerrojo:
                tarea.informe, tarea.estado, tarea.terminada = vista, "hecho", _ahora()
        except ClaveInvalida as e:
            log.warning("El análisis %s se ha cortado: Claude rechaza la clave", id_tarea)
            with estado.cerrojo:
                tarea.error, tarea.estado, tarea.terminada = str(e), "error", _ahora()
        except Exception as e:  # cualquier fallo llega a la página como mensaje, no como traza
            log.exception("El análisis %s (%s, %s) no ha podido terminar", id_tarea, modo, nivel)
            motivo = str(e) or type(e).__name__
            with estado.cerrojo:
                tarea.error, tarea.estado = f"No se ha podido terminar el análisis: {motivo}", "error"
                tarea.terminada = _ahora()

    @app.post("/api/analizar")
    def lanzar(p: PeticionAnalisis):
        if p.modo not in MODOS:
            raise _Error("Modo desconocido: elige «corrector» o «juez».")
        nivel = _nivel(p.nivel)
        _comprobar_texto(p.texto)
        try:
            comprobar_longitud(p.texto)
        except TextoCorto as e:
            raise _Error(str(e))
        d_actual = estado.deps
        if nivel == "completo" and sin_conexion():
            raise _Error(SIN_CONEXION, 409)
        if nivel == "completo" and d_actual.claude is None:
            raise _Error(SIN_CLAVE)
        id_tarea = uuid.uuid4().hex
        tarea = Tarea(total=len(trocear(p.texto, d_actual.ajustes.palabras_bloque)), modo=p.modo, creada=_ahora())
        with estado.cerrojo:
            estado.tareas[id_tarea] = tarea
            _podar_tareas(estado.tareas)
        threading.Thread(target=_trabajar, args=(id_tarea, tarea, p.texto, p.modo, nivel), daemon=True).start()
        return {"tarea": id_tarea}

    @app.get("/api/tareas/{id_tarea}")
    def ver_tarea(id_tarea: str):
        with estado.cerrojo:
            tarea = estado.tareas.get(id_tarea)
            if tarea is None:
                raise _Error(
                    "No encuentro ese análisis: puede que el programa se haya reiniciado o que sea antiguo. "
                    "Vuelve a analizar el texto.", 404,
                )
            return tarea.a_dict()

    @app.post("/api/informe.pdf")
    async def informe_pdf(p: PeticionInformePDF):
        texto = p.informe.get("texto")
        if not isinstance(texto, str):
            raise _Error("El informe no es válido: falta el texto.")
        _comprobar_texto(texto)
        if p.para not in ("jurado", "autor"):
            raise _Error("Ese tipo de informe no existe: elige el informe del juez o el informe para el autor.")
        try:
            validar_informe_dict(p.informe, exigir_texto=True)
        except ValueError as e:
            raise _Error(str(e))

        def ejecutar() -> bytes:
            por_capa = p.informe.get("palabras_por_capa")
            if por_capa is not None:
                return generar_pdf(p.informe, por_capa, estado.deps.rasgos, para=p.para)
            with abrir_base() as base:
                actual = {capa: base.palabras((capa,)) for capa in CAPAS}
            return generar_pdf(p.informe, actual, estado.deps.rasgos, titulo_base=TITULO_BASE_ACTUAL, para=p.para)

        try:
            pdf = await run_in_threadpool(ejecutar)
        except _Error:
            raise
        except ValueError as e:
            raise _Error(str(e))
        except Exception:
            log.exception("No se ha podido generar el PDF")
            raise _Error("No se ha podido generar el PDF.", 500)
        nombre = "informe-para-el-autor.pdf" if p.para == "autor" else "informe-detectame.pdf"
        return Response(
            pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
        )

    @app.post("/api/exportar_docx")
    async def exportar_docx(
        archivo: UploadFile = File(...),
        informe: str = Form(...),
        cambios: str = Form("[]"),
    ):
        """Devuelve una copia del .docx original con comentarios al margen y control de cambios opcional."""
        nombre_orig = Path(archivo.filename or "manuscrito.docx").name
        if Path(nombre_orig).suffix.lower() != ".docx":
            raise _Error("Para exportar con comentarios hace falta un archivo .docx.")
        datos = await _leer_limitado(archivo)
        try:
            inf = json.loads(informe)
        except ValueError:
            raise _Error("El informe enviado no es válido.")
        try:
            lista_cambios = json.loads(cambios) if cambios else []
            if not isinstance(lista_cambios, list):
                raise ValueError
        except ValueError:
            raise _Error("La lista de cambios enviados no es válida.")
        if not isinstance(inf, dict) or not isinstance(inf.get("texto"), str):
            raise _Error("El informe no es válido: falta el texto.")
        _comprobar_texto(inf["texto"])
        try:
            validar_informe_dict(inf, exigir_texto=True)
        except ValueError as e:
            raise _Error(str(e))
        try:
            salida, _ = await run_in_threadpool(anotar_docx, datos, inf, lista_cambios)
        except ValueError as e:
            raise _Error(str(e))
        except Exception:
            log.exception("No se ha podido generar el Word con comentarios")
            raise _Error("No se ha podido generar el Word con comentarios.", 500)
        base_segura = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(nombre_orig).stem).strip("-") or "manuscrito"
        sufijo = "cambios" if lista_cambios else "comentarios"
        nombre_salida = f"{base_segura}-{sufijo}.docx"
        return Response(
            salida,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{nombre_salida}"'},
        )

    @app.post("/api/estilo_autor")
    async def estilo_autor_endpoint(p: PeticionEstiloAutor):
        """Informe local de estilo del autor: muletillas propias e informe de línea (sin afectar a la IA)."""
        _comprobar_texto(p.texto)
        return await run_in_threadpool(analizar_estilo_autor, p.texto)

    @app.get("/api/sesiones")
    def api_listar_sesiones(modo: str | None = None):
        if modo is not None and modo not in MODOS:
            raise _Error("Modo de sesión no válido.")
        return listar_sesiones(rutas.datos, modo=modo)

    @app.post("/api/sesiones")
    async def api_guardar_sesion(p: PeticionGuardarSesion):
        texto = p.informe.get("texto")
        if not isinstance(texto, str):
            raise _Error("El informe no es válido: falta el texto.")
        _comprobar_texto(texto)
        try:
            return await run_in_threadpool(
                guardar_sesion,
                rutas.datos,
                informe=p.informe,
                modo=p.modo,
                titulo=p.titulo,
                etiqueta=p.etiqueta,
                sesion_id=p.sesion_id,
            )
        except ValueError as e:
            raise _Error(str(e))

    @app.get("/api/sesiones/{sesion_id}")
    def api_cargar_sesion(sesion_id: str, version: int | None = None):
        try:
            return cargar_sesion(rutas.datos, sesion_id, version=version)
        except FileNotFoundError as e:
            raise _Error(str(e), 404)
        except ValueError as e:
            raise _Error(str(e))

    @app.delete("/api/sesiones/{sesion_id}", status_code=204)
    def api_borrar_sesion(sesion_id: str):
        try:
            existia = borrar_sesion(rutas.datos, sesion_id)
        except ValueError as e:
            raise _Error(str(e))
        if not existia:
            raise _Error("Esa sesión ya no existe.", 404)
        return Response(status_code=204)

    @app.post("/api/juez_lote")
    async def juez_lote_uno(archivo: UploadFile = File(...)):
        """Analiza un manuscrito en modo rápido local para el cribado por lotes del modo Juez."""
        nombre = Path(archivo.filename or "manuscrito.txt").name
        datos = await _leer_limitado(archivo)
        try:
            texto = await run_in_threadpool(leer_archivo, nombre, datos)
        except ValueError as e:
            raise _Error(f"No he podido leer {nombre}: {e}")
        except Exception:
            log.exception("Error inesperado leyendo %s en /api/juez_lote", nombre)
            raise _Error(f"No he podido leer {nombre}.")
        _comprobar_texto(texto)

        def ejecutar() -> dict:
            huella = hashlib.sha256(" ".join(texto.split()).casefold().encode("utf-8")).hexdigest()[:16]
            with abrir_base() as base:
                d_rapido = replace(estado.deps, base=base, claude=None, pangram=None)
                inf = analizar(texto, "juez", d_rapido, nivel="rapido")
                vista = vista_informe(inf, d_rapido.rasgos)
            v = inf.veredicto
            vv = vista["veredicto"]
            palabras = vista.get("palabras") or 0
            indicios = len(vista["marcas"]) + sum(1 for g in vista["grupos"] if g["intensidad"] >= 2)
            por_mil = (indicios * 1000 / palabras) if palabras else 0.0
            peor = None
            caps_sos = vista.get("resumen_libro", {}).get("capitulos_sospechosos") or []
            if caps_sos:
                peor = {"titulo": caps_sos[0]["titulo"], "porcentaje_texto": caps_sos[0]["porcentaje_texto"]}
            return {
                "archivo": nombre,
                "palabras": palabras,
                "palabras_texto": num(palabras),
                "porcentaje_ia": v.porcentaje_ia,
                "porcentaje_texto": vv.get("porcentaje_texto") or "—",
                "margen_texto": vv.get("margen_texto") or "",
                "etiqueta": vv.get("etiqueta") or (vv.get("categoria") or "Sin veredicto").capitalize(),
                "nivel": vv.get("nivel") or "",
                "zona_gris": bool(vv.get("zona_gris")),
                "indicios_por_mil": num(por_mil, 1),
                "capitulo_peor": peor,
                "huella": huella,
            }

        try:
            return await run_in_threadpool(ejecutar)
        except _Error:
            raise
        except Exception:
            log.exception("Error analizando %s en lote", nombre)
            raise _Error(f"No he podido analizar {nombre}.", 500)

    @app.post("/api/humanizar")
    async def humanizar(p: PeticionHumanizar):
        if p.modo != "corrector":
            raise _Error("Las propuestas de reescritura solo están disponibles en el modo corrector.")
        if sin_conexion():
            raise _Error(SIN_CONEXION, 409)
        d_actual = deps_ahora()
        if d_actual.claude is None:
            raise _Error(SIN_CLAVE)
        _comprobar_texto(p.texto)
        if p.inicio < 0 or p.fin <= p.inicio or p.fin > len(p.texto) or not p.texto[p.inicio:p.fin].strip():
            raise _Error("El fragmento seleccionado no es válido.")

        def ejecutar() -> dict:
            with abrir_base() as base:
                d = replace(d_actual, base=base, detector=estado.detector)
                bloques = trocear(p.texto, d_actual.ajustes.palabras_bloque)
                solapados = [b for b in bloques if b.inicio < p.fin and p.inicio < b.fin]
                evidencias_frag = []
                for bloque in solapados:
                    metricas = calcular_metricas(bloque.texto)
                    coinc = buscar_rasgos(bloque.texto, d_actual.rasgos)
                    evs, _ = comparar(metricas, coinc, d_actual.rasgos, contar_palabras(bloque.texto), base)
                    for e in evs:
                        e_desp = replace(
                            e,
                            tramo=Tramo(e.tramo.inicio + bloque.inicio, e.tramo.fin + bloque.inicio, e.tramo.texto),
                        )
                        if e_desp.tramo.inicio < p.fin and p.inicio < e_desp.tramo.fin:
                            evidencias_frag.append(e_desp)
                fragmento = Tramo(p.inicio, p.fin, p.texto[p.inicio:p.fin])
                resultado = proponer_alternativas(fragmento, p.texto, evidencias_frag, d)
                return asdict(resultado)

        try:
            return await run_in_threadpool(ejecutar)
        except Exception as e:  # el texto en bruto del SDK (en inglés, con request_id) solo va al registro
            motivo = motivo_claude(e)
            if motivo == MOTIVO_INTERNO:
                log.exception("Fallo no previsto al proponer alternativas")
            else:
                log.warning("Claude no ha podido proponer alternativas: %s (%r)", motivo, e)
            raise _Error(f"No se han podido proponer alternativas: {motivo}.")

    @app.post("/api/reanalizar_bloque")
    async def reanalizar_bloque(p: PeticionReanalizarBloque):
        if p.modo not in MODOS:
            raise _Error("Modo desconocido: elige «corrector» o «juez».")
        nivel = _nivel(p.nivel)
        _comprobar_texto(p.texto)
        if len(p.hallazgos_previos) > MAX_HALLAZGOS_PREVIOS:
            raise _Error("La petición trae demasiados hallazgos anteriores.", 413)
        d_actual = deps_ahora()
        apagado = sin_conexion()
        estilo = list(estado.pref.estilo) if p.modo == "corrector" else None
        if not p.texto.strip():
            return {**vista_bloque(p.texto, [], [], [], [], d_actual.rasgos), "claude_fallo": False}

        def ejecutar() -> dict:
            with abrir_base() as base:
                metricas = calcular_metricas(p.texto)
                coinc = buscar_rasgos(p.texto, d_actual.rasgos)
                evidencias, _ = comparar(metricas, coinc, d_actual.rasgos, contar_palabras(p.texto), base)
                predicciones = (
                    estado.detector.predecir(metricas, coinc, d_actual.rasgos)
                    if estado.detector is not None
                    else []
                )
            hallazgos = []
            aviso = None
            fallo = False
            if nivel == "completo" and d_actual.claude is not None and not apagado:
                try:
                    lectura = leer_con_claude(
                        p.texto, evidencias, [], p.modo, d_actual.rasgos, d_actual.claude, d_actual.ajustes.modelo,
                        variedad=d_actual.ajustes.variedad,
                    )
                    hallazgos = verificar(
                        p.texto, lectura, {r.id for r in d_actual.rasgos}, evidencias, p.modo
                    ).hallazgos
                except Exception as e:
                    motivo = motivo_claude(e)
                    if motivo == MOTIVO_INTERNO:
                        log.exception("Claude no ha podido releer el tramo reescrito")
                    else:
                        log.warning("Claude no ha podido releer el tramo reescrito: %s", motivo)
                    fallo = True
                    hallazgos = _conservar_hallazgos(p.texto, p.hallazgos_previos, evidencias, d_actual.rasgos, p.modo)
                    if hallazgos:
                        aviso = (
                            f"Claude no ha podido releer el tramo cambiado ({motivo}): "
                            f"{'se conserva' if len(hallazgos) == 1 else 'se conservan'} "
                            f"{_n_explicaciones(len(hallazgos))} de antes "
                            f"{'que sigue' if len(hallazgos) == 1 else 'que siguen'} en el texto. "
                            "Las cifras sí están al día."
                        )
                    else:
                        aviso = (
                            f"Claude no ha podido releer el tramo cambiado ({motivo}): "
                            "solo se ven las cifras, sin sus explicaciones."
                        )
            if nivel == "completo" and apagado:
                # Sin conexión no se llama a Claude: se conservan las explicaciones de antes que sigan ahí.
                hallazgos = _conservar_hallazgos(p.texto, p.hallazgos_previos, evidencias, d_actual.rasgos, p.modo)
                aviso = AVISO_SIN_CONEXION_BLOQUE
            vista = vista_bloque(p.texto, hallazgos, evidencias, predicciones, [], d_actual.rasgos, estilo)
            vista["claude_fallo"] = fallo
            if aviso:
                vista["aviso"] = aviso
            return vista

        return await run_in_threadpool(ejecutar)

    @app.post("/api/recomponer")
    def recomponer_cifras(p: PeticionRecomponer):
        """Tras aplicar una reescritura, rehace los porcentajes de los capítulos y del libro con las mismas
        reglas que el análisis (palabras como `contar_palabras`, umbrales de `veredicto`): la página no los calcula."""
        _comprobar_texto(p.texto)
        n = len(p.texto)
        for t in [*p.capitulos, *p.grupos]:
            if not (0 <= t.inicio <= t.fin <= n):
                raise _Error("Las posiciones del informe no encajan con el texto.")
        return recomponer(
            p.texto,
            [c.model_dump() for c in p.capitulos],
            [g.model_dump() for g in p.grupos],
            p.veredicto,
        )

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
            nombres_ia = base.nombres_control()
            palabras_ia = por_capa[CAPA_CONTROL]
            return {
                "ia_nombres": nombres_ia,
                "ia_palabras": palabras_ia,
                "linea_ia": _linea_ia(nombres_ia, palabras_ia),
                "pendientes": len(base.pendientes()),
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
                "aviso_detector": estado.aviso_detector,
                "base_inicial": _info_base_inicial(base),
            }

    def _info_base_inicial(base: BaseReferencia) -> dict:
        r = resumen_base_inicial(origen_inicial)
        return {
            "disponible": r["disponible"],
            "oferta": r["oferta"],
            "obras": r["obras"],
            "palabras_texto": r["palabras_texto"],
            "al_dia": r["version_al_dia"],
            "aviso": None if r["version_al_dia"] or not r["disponible"] else AVISO_BASE_INICIAL_ANTIGUA,
            "en_tu_base": base.obras_de_serie(),
            "nota": NOTA_BASE_INICIAL,
        }

    @app.post("/api/base_inicial")
    def importar_base_inicial():
        """Añade a la base los clásicos de dominio público que trae el programa (solo sus cifras)."""
        with estado.cerrojo:
            if estado.recalculo is not None or estado.entrenando:
                raise _Error("Espera a que termine el recálculo o el entrenamiento.", 409)
        with abrir_base() as base:
            try:
                r = base.importar_base_inicial(origen_inicial)
            except BaseInicialAntigua as e:
                raise _Error(str(e), 409)
            except (OSError, sqlite3.Error):
                log.exception("No se ha podido leer la base de partida")
                raise _Error("No encuentro los clásicos que trae el programa: puede que la instalación esté incompleta.", 500)
            if r.anadidos:
                mensaje = (f"Añadidos {num(r.anadidos)} clásicos ({num(r.palabras)} palabras)."
                           if r.anadidos > 1 else f"Añadido 1 clásico ({num(r.palabras)} palabras).")
            else:
                mensaje = "Los clásicos ya estaban en tu biblioteca."
            if r.ya_estaban and r.anadidos:
                mensaje += f" {num(r.ya_estaban)} ya estaban."
            return {**asdict(r), "palabras_texto": num(r.palabras), "mensaje": mensaje}

    @app.delete("/api/base_inicial")
    def quitar_base_inicial():
        """Quita de la base todos los clásicos que trae el programa (los tuyos no se tocan)."""
        with estado.cerrojo:
            if estado.recalculo is not None or estado.entrenando:
                raise _Error("Espera a que termine el recálculo o el entrenamiento.", 409)
        with abrir_base() as base:
            n = base.quitar_base_inicial()
        return {"quitados": n, "mensaje": f"Quitados {num(n)} clásicos de serie." if n else "No había clásicos de serie."}

    @app.post("/api/proponer")
    async def proponer(archivos: list[UploadFile] = File(...)):
        return [asdict(proponer_metadatos(a.filename or "", await _leer_limitado(a))) for a in archivos]

    @app.post("/api/alimentar")
    async def alimentar(
        archivo: UploadFile = File(...), autor: str = Form(""), titulo: str = Form(""),
        anio: str = Form(""), capa: str = Form(""),
    ):
        # La ficha puede ir incompleta (decisión del autor): lo que falte se rellena o queda en blanco.
        autor = autor.strip() or AUTOR_DESCONOCIDO
        titulo = titulo.strip() or Path(archivo.filename or "").stem.strip() or "Sin título"
        # Se toma el primer número de cuatro cifras («c. 1888» → 1888); sin ninguno, año desconocido.
        cifras = re.search(r"(?<![0-9])[0-9]{4}(?![0-9])", anio)
        anio_n = int(cifras.group()) if cifras else None
        ruta = nombre_seguro(archivo.filename, rutas.biblioteca)
        try:  # la copia va a la biblioteca antes de alimentar (spec §7.5)
            with open(ruta, "wb") as destino:
                await _leer_limitado(archivo, destino)
        except BaseException:
            ruta.unlink(missing_ok=True)
            raise
        def meter() -> Libro:  # en un hilo aparte: medir un libro largo no bloquea el resto de peticiones
            with abrir_base() as base:
                return base.alimentar(ruta.resolve(), autor, titulo, anio_n, capa)

        try:
            libro = await run_in_threadpool(meter)
        except (LibroRechazado, ValueError) as e:
            ruta.unlink(missing_ok=True)
            raise _Error(str(e))
        except Exception:
            log.exception("No se ha podido meter un libro en la base (%s)", ruta.suffix or "sin extensión")
            ruta.unlink(missing_ok=True)
            raise _Error("No he podido leer ese archivo: puede que esté dañado.")
        return _libro(libro)

    # --- Textos de IA para la capa de control -------------------------------------

    @app.post("/api/ia/ejemplo")
    def ia_ejemplo():
        """Mete en la capa de IA los textos de ejemplo que trae el programa (datos/ia_ejemplo).
        Los que ya estaban se cuentan aparte; no son errores."""
        anadidos, ya_estaban, errores = [], [], []
        archivos = sorted(
            (p for p in CARPETA_IA_EJEMPLO.glob("*.txt") if p.name.casefold() != "leeme.txt"),
            key=lambda p: p.name.casefold(),
        )
        if not archivos:
            raise _Error("No encuentro los textos de ejemplo: puede que la instalación esté incompleta.", 500)
        with abrir_base() as base:
            for origen in archivos:
                autor, titulo, anio = _desde_nombre(origen.name)
                titulo = titulo or origen.stem
                try:
                    datos = origen.read_bytes()
                    if base.tiene_texto(leer_archivo(origen.name, datos)):
                        ya_estaban.append(titulo)
                        continue
                except Exception as e:
                    log.exception("No se ha podido leer el texto de ejemplo %s", origen.name)
                    errores.append(f"{origen.name}: {e or type(e).__name__}")
                    continue
                copia = nombre_seguro(origen.name, rutas.biblioteca)
                try:
                    copia.write_bytes(datos)
                    base.alimentar(copia.resolve(), (autor or AUTOR_DESCONOCIDO).strip(), titulo, anio, CAPA_CONTROL)
                    anadidos.append(titulo)
                except LibroRechazado as e:
                    copia.unlink(missing_ok=True)
                    if "ya está" in str(e):
                        ya_estaban.append(titulo)
                    else:
                        errores.append(f"{origen.name}: {e}")
                except Exception as e:
                    log.exception("No se ha podido meter el texto de ejemplo %s", origen.name)
                    copia.unlink(missing_ok=True)
                    errores.append(f"{origen.name}: {e or type(e).__name__}")
        return {"anadidos": anadidos, "ya_estaban": ya_estaban, "errores": errores}

    @app.post("/api/ia/pegar")
    def ia_pegar(p: PeticionPegarIA):
        """Guarda un texto pegado en la biblioteca y lo mete en la capa de IA, con la IA como autor."""
        _comprobar_texto(p.texto)
        texto = p.texto.strip()
        ia = " ".join(p.ia.split())
        if not texto:
            raise _Error("Pega primero el texto que escribió la IA.")
        if not ia:
            raise _Error("Elige qué IA escribió el texto (o escribe su nombre en «Otra»).")
        palabras = contar_palabras(texto)
        if palabras < MIN_PALABRAS_PEGADO:
            raise _Error(
                f"El texto es muy corto: tiene {num(palabras)} palabras y hacen falta al menos "
                f"{num(MIN_PALABRAS_PEGADO)} para que sirva de muestra."
            )
        titulo = " ".join(p.titulo.split()) or f"Texto pegado {datetime.now():%Y-%m-%d %H.%M}"
        # «Llama / Meta AI»: la barra no puede ir en el nombre (nombre_seguro la tomaría por una carpeta).
        ruta = nombre_seguro(re.sub(r"[\\/]", "_", f"{ia} - {titulo}") + ".txt", rutas.biblioteca)
        try:
            ruta.write_text(texto + "\n", encoding="utf-8")
            with abrir_base() as base:
                libro = base.alimentar(ruta.resolve(), ia, titulo, date.today().year, CAPA_CONTROL)
        except LibroRechazado as e:
            ruta.unlink(missing_ok=True)
            raise _Error("Ese texto ya está en la base." if "ya está" in str(e) else str(e))
        except BaseException:
            ruta.unlink(missing_ok=True)
            raise
        return _libro(libro)

    @app.patch("/api/libros/{libro_id}")
    def cambiar_ficha(libro_id: int, p: PeticionFicha):
        autor = p.autor.strip() or AUTOR_DESCONOCIDO
        titulo = p.titulo.strip() or "Sin título"
        cifras = re.search(r"(?<![0-9])[0-9]{4}(?![0-9])", p.anio or "")
        with abrir_base() as base:
            try:
                libro = base.cambiar_ficha(libro_id, autor, titulo, int(cifras.group()) if cifras else None)
            except LibroRechazado as e:
                raise _Error(str(e))
        return _libro(libro)

    @app.delete("/api/libros/{libro_id}", status_code=204)
    def quitar(libro_id: int):
        with abrir_base() as base:
            libro = next((lb for lb in base.libros() if lb.id == libro_id), None)
            if libro is None:
                raise _Error("Ese libro ya no está en la base.", 404)
            base.quitar(libro_id)
        if not es_de_serie(libro.ruta):
            copia = Path(libro.ruta).resolve()
            if copia.is_relative_to(rutas.biblioteca.resolve()):
                copia.unlink(missing_ok=True)
        return Response(status_code=204)

    @app.post("/api/recalcular")
    def recalcular(todo: bool = False):
        """Rehace las cifras de los libros pendientes; con `?todo=1`, de todos.
        Si no hay ninguno pendiente responde enseguida con `al_dia`."""
        with estado.cerrojo:
            if estado.recalculo is not None:
                raise _Error("Ya se está recalculando la base: espera a que termine.", 409)
            if estado.entrenando:
                raise _Error(ESPERA_ENTRENAMIENTO, 409)
            estado.recalculo = {"hecho": 0, "total": 0, "titulo": ""}

        def avanzar(n: int, total: int, titulo: str) -> None:
            with estado.cerrojo:
                estado.recalculo = {"hecho": n, "total": total, "titulo": titulo}

        try:
            with abrir_base() as base:
                if not todo and not base.hay_pendientes():
                    return {"avisos": [], "al_dia": True, "recalculados": 0}
                lista = base.libros() if todo else base.pendientes()
                total = sum(1 for lb in lista if not es_de_serie(lb.ruta))
                avisos = base.recalcular(avanzar, todo=todo)
                return {"avisos": avisos, "al_dia": False, "recalculados": total}
        finally:
            with estado.cerrojo:
                estado.recalculo = None

    @app.get("/api/recalcular")
    def progreso_recalculo():
        """Por qué libro va «Recalcular» (para la barra de la pestaña Alimentar)."""
        with estado.cerrojo:
            r = estado.recalculo
        if r is None:
            return {"en_curso": False}
        return {"en_curso": True, **r}

    @app.post("/api/entrenar")
    def entrenar_detector():
        with estado.cerrojo:
            if estado.recalculo is not None:
                raise _Error(ESPERA_RECALCULO, 409)
            if estado.entrenando:
                raise _Error("Ya se está entrenando el detector: espera a que termine.", 409)
            estado.entrenando = True
        try:
            with abrir_base() as base:
                ok, motivo = puede_entrenar(base)
                if not ok:
                    raise _Error(motivo)
                try:
                    medicion = entrenar(base, rutas.modelo)
                except ValueError as e:
                    raise _Error(str(e))
            detector, aviso = Detector.abrir(rutas.modelo)
            with estado.cerrojo:
                estado.detector, estado.aviso_detector = detector, aviso
        finally:
            with estado.cerrojo:
                estado.entrenando = False
        return _medicion(medicion)

    return app


# --- Arranque con los ajustes reales -------------------------------------------------------

class ClienteDiferido:
    """Hace de cliente de Claude o de Pangram, pero crea el real (e importa su SDK, que tarda
    segundos) la primera vez que se usa. Así el arranque no paga lo que solo pide el análisis completo."""

    def __init__(self, fabrica):
        self._fabrica = fabrica
        self._cliente = None
        self._cerrojo = threading.Lock()

    def _real(self):
        if self._cliente is None:
            with self._cerrojo:
                if self._cliente is None:
                    self._cliente = self._fabrica()
        return self._cliente

    def __getattr__(self, nombre: str):
        return getattr(self._real(), nombre)


def cliente_claude(clave: str) -> ClienteDiferido:
    def crear():
        import anthropic

        return anthropic.Anthropic(api_key=clave)

    return ClienteDiferido(crear)


def cliente_pangram(clave: str) -> ClienteDiferido:
    def crear():
        from detectame.pangram_cliente import cargar_sdk

        pangram, _ = cargar_sdk()  # si falta el SDK: PangramNoDisponible con un mensaje claro
        return pangram.PangramText(api_key=clave)

    return ClienteDiferido(crear)


def _claves_externas(entorno: Mapping[str, str] | None) -> dict[str, str]:
    """Claves definidas fuera de `config.env` (en `os.environ` o `./.env`, o en el entorno explícito)."""
    fuentes = (env_de_desarrollo(), os.environ) if entorno is None else (entorno,)
    externas: dict[str, str] = {}
    for fuente in fuentes:
        for clave in ("ANTHROPIC_API_KEY", "PANGRAM_API_KEY"):
            valor = fuente.get(clave, "").strip()
            if valor:
                externas[clave] = valor
    return externas


def app_desde_entorno(entorno: Mapping[str, str] | None = None, token: str | None = None) -> FastAPI:
    """Ajustes del entorno, .env y config.env. Sin clave de Anthropic arranca igual (nivel rápido + configuración).
    Con DETECTAME_FALSO=1, Claude, Pangram y (si no hay modelo entrenado) el detector son de demostración."""
    ent = leer_entorno(entorno)
    try:
        ajustes = cargar_ajustes(ent)
        sin_clave = False
    except SinClaveAnthropic:
        ajustes = replace(cargar_ajustes({**ent, "ANTHROPIC_API_KEY": "-"}), clave_anthropic="")
        sin_clave = True
    rutas = Rutas.desde_entorno(ent)
    puerto = int(ent.get("DETECTAME_PUERTO", "").strip() or PUERTO)
    demo = ent.get("DETECTAME_FALSO", "").strip() == "1"
    detector, aviso_detector = Detector.abrir(rutas.modelo)
    if demo:
        from detectame.demo import ClaudeDemo, DetectorDemo, PangramDemo

        claude, pangram = ClaudeDemo(), PangramDemo()
        detector = detector or DetectorDemo()
        ajustes = replace(ajustes, clave_pangram=ajustes.clave_pangram or "demo")
    else:
        claude = None if sin_clave else cliente_claude(ajustes.clave_anthropic)
        pangram = cliente_pangram(ajustes.clave_pangram) if ajustes.clave_pangram else None
    deps = Dependencias(pangram=pangram, claude=claude, ajustes=ajustes, base=None, rasgos=cargar_rasgos(), detector=detector)
    return crear_app(
        deps, rutas, demo=demo, puerto=puerto, claves_externas=_claves_externas(entorno), token=token,
        aviso_detector=aviso_detector,
    )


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

    puerto = int(leer_entorno().get("DETECTAME_PUERTO", "").strip() or PUERTO)
    aplicacion = app_desde_entorno()
    print(f"Abre http://{HOST}:{puerto}/entrar?t={aplicacion.state.token}")  # solo al trabajar con el código
    uvicorn.run(aplicacion, host=HOST, port=puerto)
