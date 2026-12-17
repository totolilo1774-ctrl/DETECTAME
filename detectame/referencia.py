"""Base de referencia: métricas y frecuencias de libros humanos (y del control de IA) en SQLite.

No se guarda ningún texto de los libros, solo cifras por párrafo y recuentos de rasgos,
más autor, título y ruta del archivo.
"""

import bisect
import hashlib
import io
import logging
import multiprocessing
import os
import posixpath
import re
import sqlite3
import threading
import xml.etree.ElementTree as ET
import zipfile
from array import array
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import unquote

from detectame.formato import num
from detectame.metricas import METRICAS, buscar_rasgos, calcular_metricas, cargar_rasgos
from detectame.rutas import ruta_paquete
from detectame.textos import ArchivoDemasiadoGrande, ZipConTope, contar_palabras, leer_archivo

CAPAS_HUMANAS = ("clasicos", "moderna", "propia", "traducida")
# Las que fijan la referencia de titular (percentil, frecuencia, mediana): español original.
# Las traducciones suman mucho texto y su prosa no es la del autor, así que no pesan ahí.
CAPAS_ORIGINALES = ("clasicos", "moderna", "propia")
CAPA_CONTROL = "ia_control"
CAPAS = CAPAS_HUMANAS + (CAPA_CONTROL,)
ANIO_CORTE = 2022
PALABRAS_MINIMAS = 200_000
MIN_PALABRAS_PARRAFO = 40  # el mismo valor por defecto que usa el análisis
EXTENSIONES = (".txt", ".md", ".docx", ".pdf", ".epub")


# Sube cuando cambia cómo se calcula alguna métrica: las cifras guardadas dejan de ser comparables.
VERSION_METRICAS = "2"  # 2: sin palabras gramaticales en los inicios, sin diálogo, mínimo de frases
# Lo que cada libro recuerda en `libros_version`: con qué definición se midió. Cambia si sube
# VERSION_METRICAS o si cambia el tamaño mínimo de los grupos de párrafos.
VERSION_MEDIDA = f"{VERSION_METRICAS}/{MIN_PALABRAS_PARRAFO}"
AVISO_METRICAS_ANTIGUAS = (
    "Las cifras de la base se calcularon con una versión anterior del programa: pulsa «Recalcular» "
    "y después vuelve a entrenar el detector, o las comparaciones no serán fiables."
)

# Lo que se guarda cuando el autor deja la ficha sin autor. En la capa de control no cuenta como una IA.
AUTOR_DESCONOCIDO = "Autor desconocido"

_PALABRA_IA = re.compile(r"[^\W_]+")  # primera palabra: «ChatGPT-4o» → «ChatGPT»


def _familia_ia(autor: str) -> str | None:
    """«Claude Opus 5.5» → «claude»; «ChatGPT 4o» → «chatgpt». None si no dice qué IA es."""
    limpio = (autor or "").strip()
    if not limpio or limpio == AUTOR_DESCONOCIDO:
        return None
    m = _PALABRA_IA.search(limpio)
    return m.group().casefold() if m else None


# La columna `anio` es NOT NULL en las bases ya creadas: el año desconocido se guarda como 0.
ANIO_DESCONOCIDO = 0


class LibroRechazado(ValueError):
    pass


# --- Base de partida: los clásicos que trae el programa (docs/base_inicial.md) -------------

RUTA_BASE_INICIAL = ruta_paquete("datos", "base_inicial", "base_inicial.sqlite")
# Sus obras no tienen archivo en este ordenador: la ruta dice de dónde salió la edición medida.
PREFIJO_BASE_INICIAL = "gutenberg:"
AVISO_BASE_INICIAL_ANTIGUA = (
    "Los clásicos que trae el programa se midieron con otra versión de las cifras: no se añaden para no "
    "mezclar medidas que no se pueden comparar. Se pondrán al día al actualizar el programa."
)
AVISO_RECALCULAR_DE_SERIE = (
    "Los {n} clásicos que trae el programa no se recalculan aquí, porque sus textos no están en este "
    "ordenador: se recalculan al actualizar el programa."
)
AVISO_RECALCULAR_DE_SERIE_UNO = (
    "El clásico que trae el programa no se recalcula aquí, porque su texto no está en este ordenador: "
    "se recalcula al actualizar el programa."
)


class BaseInicialAntigua(LibroRechazado):
    """La base de partida que trae el programa no se midió con la versión actual de las métricas."""


@dataclass
class ResultadoImportacion:
    anadidos: int
    ya_estaban: int
    palabras: int  # las de las obras añadidas
    sustituidos: int = 0  # obras de serie que estaban medidas con otra versión y se han cambiado por las nuevas


def es_de_serie(ruta: str) -> bool:
    """True para las obras de la base de partida (no tienen archivo que leer)."""
    return str(ruta).startswith(PREFIJO_BASE_INICIAL)


def _abrir_solo_lectura(ruta: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{Path(ruta).resolve().as_posix()}?mode=ro", uri=True)


def _version_al_dia(con: sqlite3.Connection) -> bool:
    meta = dict(con.execute("SELECT clave, valor FROM meta"))
    if meta.get("version_metricas") != VERSION_METRICAS or meta.get("min_palabras") != str(MIN_PALABRAS_PARRAFO):
        return False
    versiones = {v for (v,) in con.execute("SELECT DISTINCT version FROM libros_version")}
    sin_version = con.execute(
        "SELECT COUNT(*) FROM libros l LEFT JOIN libros_version v ON v.libro_id = l.id WHERE v.version IS NULL"
    ).fetchone()[0]
    return versiones <= {VERSION_MEDIDA} and not sin_version


def _millones(palabras: int) -> str:
    """2.680.874 → «2,7 millones»; por debajo del millón, la cifra entera."""
    if palabras >= 1_000_000:
        return f"{num(palabras / 1_000_000, 1)} millones"
    return num(palabras)


def resumen_base_inicial(origen: Path | None = None) -> dict:
    """Qué trae la base de partida: obras, palabras, si está medida con la versión actual y la frase de
    la oferta. Con el archivo ausente o ilegible, `disponible` es False."""
    origen = Path(origen or RUTA_BASE_INICIAL)
    try:
        con = _abrir_solo_lectura(origen)
        try:
            obras, palabras = con.execute("SELECT COUNT(*), COALESCE(SUM(palabras), 0) FROM libros").fetchone()
            al_dia = _version_al_dia(con)
        finally:
            con.close()
    except sqlite3.Error:
        return {"disponible": False, "obras": 0, "palabras": 0, "version_al_dia": False, "oferta": None,
                "palabras_texto": "0"}
    return {
        "disponible": obras > 0,
        "obras": obras,
        "palabras": palabras,
        "palabras_texto": _millones(palabras),
        "version_al_dia": al_dia,
        "oferta": f"Empezar con {num(obras)} clásicos de dominio público ({_millones(palabras)} de palabras)",
    }


@dataclass
class Libro:
    id: int
    autor: str
    titulo: str
    anio: int | None  # None: el autor no lo sabe o no lo ha puesto
    capa: str
    ruta: str
    palabras: int
    huella: str


@dataclass
class Propuesta:
    archivo: str
    autor: str | None
    titulo: str | None
    anio: int | None
    aviso: str | None


def _huella(texto: str) -> str:
    normal = " ".join(texto.lower().split())
    return hashlib.sha256(normal.encode("utf-8")).hexdigest()


# --- Medir un libro (también en procesos aparte) ------------------------------

@dataclass
class MedidaLibro:
    """Todo lo que se guarda de un libro, en datos sencillos que pasan de un proceso a otro."""
    palabras: int
    huella: str
    # Un grupo de párrafos: (palabras, valores en el orden de METRICAS, métricas que no se pudieron medir).
    grupos: list[tuple[int, tuple[float, ...], tuple[str, ...]]]
    rasgos: list[tuple[str, int]]  # todos los rasgos, también los que no aparecen (0)
    por_grupo: list[tuple[int, str, int]]  # (índice del grupo, rasgo, apariciones)


def medir_texto(texto: str) -> MedidaLibro:
    """Métricas por grupo de párrafos y rasgos de un texto, sin tocar la base."""
    grupos, inicios, fines = [], [], []
    for m in calcular_metricas(texto, MIN_PALABRAS_PARRAFO):
        sin_medir = () if m.detalle is None else tuple(k for k in METRICAS if k not in m.detalle.medibles)
        grupos.append((m.palabras, tuple(m.valores[k] for k in METRICAS), sin_medir))
        inicios.append(m.tramo.inicio)
        fines.append(m.tramo.fin)
    rasgos = cargar_rasgos()
    cuentas = {r.id: 0 for r in rasgos}
    por_grupo: dict[tuple[int, str], int] = {}
    for c in buscar_rasgos(texto, rasgos):
        cuentas[c.rasgo_id] += 1
        if grupos:
            # Grupo que contiene el inicio; si cae entre grupos, el siguiente (o el último).
            i = bisect.bisect_right(inicios, c.tramo.inicio) - 1
            if i < 0 or c.tramo.inicio >= fines[i]:
                i = min(i + 1, len(grupos) - 1)
            por_grupo[(i, c.rasgo_id)] = por_grupo.get((i, c.rasgo_id), 0) + 1
    return MedidaLibro(
        contar_palabras(texto), _huella(texto), grupos, list(cuentas.items()),
        [(i, rid, n) for (i, rid), n in por_grupo.items()],
    )


def medir_archivo(ruta: str) -> tuple[str, MedidaLibro | str]:
    """Lee y mide un libro. Es la tarea de cada proceso de «Recalcular»: función de módulo, sin
    estado y sin abrir la base, la ventana ni el servidor. Nunca lanza: devuelve ("ok", medida),
    ("leer", motivo) si no se pudo leer el archivo o ("medir", motivo) si falló la medida."""
    camino = Path(ruta)
    try:
        texto = leer_archivo(camino.name, camino.read_bytes())
    except Exception as e:
        return "leer", str(e) or type(e).__name__
    try:
        return "ok", medir_texto(texto)
    except Exception as e:
        return "medir", str(e) or type(e).__name__


def procesos_recalculo() -> int:
    """Procesos para «Recalcular»: los núcleos menos uno (que queda para la ventana y la base), y como
    mucho cuatro: cada proceso lee un libro entero y con PDF grandes la memoria se resiente."""
    return max(1, min(4, (os.cpu_count() or 1) - 1))


def _medir_en_paralelo(tareas: list, n_procesos: int, guardar: Callable) -> list:
    """Mide los libros de `tareas` ([(n, libro)]) en procesos aparte y llama a `guardar(n, libro,
    resultado)` en el orden de `tareas` (así la base queda igual, ids incluidos, que midiendo uno a
    uno). Devuelve lo que no llegó a guardarse, como [(n, libro, resultado o None)]: si los procesos
    no arrancan o se caen, quien llama mide aquí mismo los que falten."""
    listos: dict[int, tuple] = {}
    guardados = 0
    try:
        # «spawn» también fuera de Windows: el mismo comportamiento en todas partes y en el .exe.
        grupo = ProcessPoolExecutor(max_workers=n_procesos, mp_context=multiprocessing.get_context("spawn"))
        try:
            futuros = {grupo.submit(medir_archivo, libro.ruta): i for i, (_, libro) in enumerate(tareas)}
            for futuro in as_completed(futuros):
                listos[futuros[futuro]] = futuro.result()  # si el grupo se ha roto, lanza y se sigue sin él
                while guardados in listos:
                    n, libro = tareas[guardados]
                    guardar(n, libro, listos.pop(guardados))
                    guardados += 1
        finally:
            grupo.shutdown(wait=True, cancel_futures=True)
    except Exception:
        logging.warning("No se ha podido medir en varios procesos; se sigue con uno solo.", exc_info=True)
    return [(n, libro, listos.get(i)) for i, (n, libro) in enumerate(tareas) if i >= guardados]


_COLUMNAS_LIBRO = "id, autor, titulo, anio, capa, ruta, palabras, huella"


# --- Caché de valores ordenados, compartida por todas las conexiones del proceso -------------
# Cada petición y cada análisis abre su propia BaseReferencia (SQLite no se comparte entre hilos),
# pero leer y ordenar cada métrica de toda la base cuesta segundos: las listas ordenadas se guardan
# aquí, por archivo, con la «firma» del archivo cuando se leyeron. Cualquier escritura cambia la
# firma (contador de cambios de la cabecera de SQLite, tamaño y fecha), así que una lista vieja no
# se vuelve a usar; además, las escrituras de BaseReferencia la borran en el acto.

_COMPARTIDA: dict[str, tuple[object, dict]] = {}
_CERROJO_COMPARTIDA = threading.Lock()


def _firma(ruta: Path) -> object | None:
    """Cambia con cada transacción que escribe en la base. None si no se puede leer (sin caché)."""
    try:
        with open(ruta, "rb") as f:
            f.seek(24)
            contador = f.read(4)  # «file change counter» de la cabecera de SQLite
        st = os.stat(ruta)
        try:
            w = os.stat(f"{ruta}-wal")
            wal = (w.st_size, w.st_mtime_ns)
        except OSError:
            wal = None
        return contador, st.st_size, st.st_mtime_ns, wal
    except OSError:
        return None


def invalidar_cache_compartida(ruta: Path | None = None) -> None:
    with _CERROJO_COMPARTIDA:
        if ruta is None:
            _COMPARTIDA.clear()
        else:
            _COMPARTIDA.pop(_clave_ruta(ruta), None)


def _clave_ruta(ruta: Path) -> str:
    return os.path.normcase(os.path.abspath(ruta))


class BaseReferencia:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(self.ruta)
        self._con.execute("PRAGMA foreign_keys = ON")
        # Lo leído por esta conexión: listas ordenadas y consultas pequeñas que el análisis repite miles de
        # veces (palabras por capa, fuentes de control, frecuencias). Se vacía con cada escritura.
        self._cache: dict[tuple, object] = {}
        columnas = ", ".join(f"{m} REAL NOT NULL" for m in METRICAS)
        existia = self._con.execute("SELECT 1 FROM sqlite_master WHERE name = 'libros'").fetchone() is not None
        tenia_tabla = self._con.execute("SELECT 1 FROM sqlite_master WHERE name = 'parrafos_rasgos'").fetchone()
        tenia_versiones = self._con.execute("SELECT 1 FROM sqlite_master WHERE name = 'libros_version'").fetchone()
        sin_id = existia and "id" not in {c[1] for c in self._con.execute("PRAGMA table_info(parrafos)")}
        if sin_id:
            self._migrar_parrafos_con_id(columnas)
        self.avisos_apertura: list[str] = []
        if existia and (not tenia_tabla or sin_id):
            self.avisos_apertura.append(
                "La base se creó con una versión anterior: pulsa «Recalcular» para completar los datos de entrenamiento."
            )
        with self._con:
            self._con.executescript(
                f"""
                CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS libros (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    autor TEXT NOT NULL, titulo TEXT NOT NULL, anio INTEGER NOT NULL,
                    capa TEXT NOT NULL, ruta TEXT NOT NULL, palabras INTEGER NOT NULL,
                    huella TEXT NOT NULL UNIQUE
                );
                CREATE TABLE IF NOT EXISTS parrafos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    libro_id INTEGER NOT NULL REFERENCES libros(id) ON DELETE CASCADE,
                    palabras INTEGER NOT NULL, {columnas}
                );
                CREATE INDEX IF NOT EXISTS idx_parrafos_libro ON parrafos(libro_id);
                CREATE TABLE IF NOT EXISTS rasgos (
                    libro_id INTEGER NOT NULL REFERENCES libros(id) ON DELETE CASCADE,
                    rasgo_id TEXT NOT NULL, apariciones INTEGER NOT NULL,
                    PRIMARY KEY (libro_id, rasgo_id)
                );
                CREATE TABLE IF NOT EXISTS parrafos_rasgos (
                    libro_id INTEGER NOT NULL REFERENCES libros(id) ON DELETE CASCADE,
                    parrafo_id INTEGER NOT NULL REFERENCES parrafos(id) ON DELETE CASCADE,
                    rasgo_id TEXT NOT NULL, apariciones INTEGER NOT NULL,
                    PRIMARY KEY (parrafo_id, rasgo_id)
                );
                CREATE INDEX IF NOT EXISTS idx_parrafos_rasgos_libro ON parrafos_rasgos(libro_id);
                -- Métricas que no se pudieron medir en un grupo (pocas frases, solo diálogo): su 0,0
                -- de relleno no debe entrar en las comparaciones. Tabla aparte para no migrar `parrafos`.
                CREATE TABLE IF NOT EXISTS parrafos_sin_medir (
                    parrafo_id INTEGER NOT NULL REFERENCES parrafos(id) ON DELETE CASCADE,
                    metrica TEXT NOT NULL,
                    PRIMARY KEY (parrafo_id, metrica)
                );
                -- Con qué definición de las métricas se midió cada libro (VERSION_MEDIDA). Un libro sin
                -- fila, o con otra versión, está pendiente: «Recalcular» solo rehace esos.
                CREATE TABLE IF NOT EXISTS libros_version (
                    libro_id INTEGER PRIMARY KEY REFERENCES libros(id) ON DELETE CASCADE,
                    version TEXT NOT NULL
                );
                """
            )
            self._con.execute(
                "INSERT OR IGNORE INTO meta (clave, valor) VALUES ('min_palabras', ?)",
                (str(MIN_PALABRAS_PARRAFO),),
            )
            if existia and not tenia_versiones and tenia_tabla and not sin_id:
                # Base de antes de la versión por libro: si toda ella estaba al día (marca global de la
                # base y mismo tamaño de grupo), cada libro lo está; si no, todos quedan pendientes.
                meta = dict(self._con.execute("SELECT clave, valor FROM meta"))
                if meta.get("version_metricas") == VERSION_METRICAS and meta.get("min_palabras") == str(MIN_PALABRAS_PARRAFO):
                    self._con.execute(
                        "INSERT OR IGNORE INTO libros_version (libro_id, version) SELECT id, ? FROM libros",
                        (VERSION_MEDIDA,),
                    )
        if sin_id:
            invalidar_cache_compartida(self.ruta)
        if self.hay_pendientes():
            self.avisos_apertura.append(AVISO_METRICAS_ANTIGUAS)

    def _migrar_parrafos_con_id(self, columnas: str) -> None:
        """Reconstruye `parrafos` con clave `id` (VACUUM no la renumera) y vacía los rasgos por grupo."""
        lista = ", ".join(METRICAS)
        self._con.execute("BEGIN")
        try:
            self._con.execute("DROP TABLE IF EXISTS parrafos_rasgos")
            self._con.execute(
                "CREATE TABLE parrafos_nueva (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                f"libro_id INTEGER NOT NULL REFERENCES libros(id) ON DELETE CASCADE, palabras INTEGER NOT NULL, {columnas})"
            )
            self._con.execute(
                f"INSERT INTO parrafos_nueva (libro_id, palabras, {lista}) "
                f"SELECT libro_id, palabras, {lista} FROM parrafos ORDER BY rowid"
            )
            self._con.execute("DROP TABLE parrafos")
            self._con.execute("ALTER TABLE parrafos_nueva RENAME TO parrafos")
            self._con.execute("CREATE INDEX IF NOT EXISTS idx_parrafos_libro ON parrafos(libro_id)")
            self._con.execute("COMMIT")
        except BaseException:
            self._con.execute("ROLLBACK")
            raise

    def cerrar(self) -> None:
        self._con.close()

    def _invalidar(self) -> None:
        """Tras escribir: lo memorizado (aquí y en la caché compartida) ya no vale."""
        self._cache.clear()
        invalidar_cache_compartida(self.ruta)

    # --- alimentar -----------------------------------------------------------

    def _guardar_cifras(self, libro_id: int, texto: str) -> None:
        self._escribir_medida(libro_id, medir_texto(texto))

    def _escribir_medida(self, libro_id: int, medida: MedidaLibro) -> None:
        """Guarda las cifras de un libro y marca con qué versión se midió (dentro de la transacción en curso)."""
        ids = []
        for palabras, valores, sin_medir in medida.grupos:
            cur = self._con.execute(
                f"INSERT INTO parrafos (libro_id, palabras, {', '.join(METRICAS)}) "
                f"VALUES (?, ?, {', '.join('?' * len(METRICAS))})",
                (libro_id, palabras, *valores),
            )
            ids.append(cur.lastrowid)  # = parrafos.id
            self._con.executemany(
                "INSERT INTO parrafos_sin_medir (parrafo_id, metrica) VALUES (?, ?)",
                [(cur.lastrowid, k) for k in sin_medir],
            )
        self._con.executemany(
            "INSERT INTO rasgos (libro_id, rasgo_id, apariciones) VALUES (?, ?, ?)",
            [(libro_id, rid, n) for rid, n in medida.rasgos],
        )
        self._con.executemany(
            "INSERT INTO parrafos_rasgos (libro_id, parrafo_id, rasgo_id, apariciones) VALUES (?, ?, ?, ?)",
            [(libro_id, ids[i], rid, n) for i, rid, n in medida.por_grupo],
        )
        self._con.execute(
            "INSERT OR REPLACE INTO libros_version (libro_id, version) VALUES (?, ?)", (libro_id, VERSION_MEDIDA)
        )

    def alimentar(self, ruta_archivo: Path, autor: str, titulo: str, anio: int | None, capa: str) -> Libro:
        if capa not in CAPAS:
            raise LibroRechazado(f"Capa desconocida: {capa}.")
        # Sin año no se puede comprobar el corte de 2022: se acepta igual (decisión del autor, 29-11-2026).
        if capa in ("clasicos", "moderna") and anio is not None and anio >= ANIO_CORTE:
            raise LibroRechazado(f'Para la capa "{capa}" el libro tiene que ser anterior a {ANIO_CORTE}.')
        if capa == "traducida" and anio is not None and anio >= ANIO_CORTE:
            raise LibroRechazado(f'Para la capa "{capa}" la traducción tiene que ser anterior a {ANIO_CORTE}.')
        ruta_archivo = Path(ruta_archivo)
        texto = leer_archivo(ruta_archivo.name, ruta_archivo.read_bytes())
        palabras = contar_palabras(texto)
        if palabras == 0:
            raise LibroRechazado("No he encontrado texto en ese archivo.")
        huella = _huella(texto)
        if self._con.execute("SELECT 1 FROM libros WHERE huella = ?", (huella,)).fetchone():
            raise LibroRechazado("Ese libro ya está en la base.")
        try:
            with self._con:
                cur = self._con.execute(
                    "INSERT INTO libros (autor, titulo, anio, capa, ruta, palabras, huella) VALUES (?,?,?,?,?,?,?)",
                    (autor, titulo, ANIO_DESCONOCIDO if anio is None else anio, capa, str(ruta_archivo), palabras, huella),
                )
                self._guardar_cifras(cur.lastrowid, texto)
        except sqlite3.IntegrityError as error:
            # Otra subida del mismo libro se ha colado entre la comprobación y la inserción.
            if "huella" in str(error):
                raise LibroRechazado("Ese libro ya está en la base.") from error
            raise
        self._invalidar()
        return Libro(cur.lastrowid, autor, titulo, anio, capa, str(ruta_archivo), palabras, huella)

    # --- gestión -------------------------------------------------------------

    def libros(self) -> list[Libro]:
        filas = self._con.execute(f"SELECT {_COLUMNAS_LIBRO} FROM libros ORDER BY id").fetchall()
        return [Libro(*f[:3], None if f[3] == ANIO_DESCONOCIDO else f[3], *f[4:]) for f in filas]

    def tiene_texto(self, texto: str) -> bool:
        """True si ya hay en la base un libro con este mismo texto (misma huella)."""
        return self._con.execute("SELECT 1 FROM libros WHERE huella = ?", (_huella(texto),)).fetchone() is not None

    def quitar(self, libro_id: int) -> None:
        with self._con:
            self._con.execute("DELETE FROM libros WHERE id = ?", (libro_id,))
        self._invalidar()

    # --- base de partida ---------------------------------------------------------

    def importar_base_inicial(self, origen: Path | None = None) -> ResultadoImportacion:
        """Copia a esta base las obras de la base de partida (todas sus tablas de cifras), con ids nuevos,
        en una sola transacción. Salta las obras cuya huella ya esté; las de serie medidas con otra versión
        se cambian por las nuevas. Si la base de partida no está al día, `BaseInicialAntigua` y no se toca nada."""
        con = _abrir_solo_lectura(Path(origen or RUTA_BASE_INICIAL))
        try:
            if not _version_al_dia(con):
                raise BaseInicialAntigua(AVISO_BASE_INICIAL_ANTIGUA)
            libros = con.execute(
                "SELECT id, autor, titulo, anio, capa, ruta, palabras, huella FROM libros ORDER BY id"
            ).fetchall()
            lista = ", ".join(METRICAS)
            anadidos = ya_estaban = palabras = sustituidos = 0
            with self._con:
                # Obras de serie medidas con una definición anterior: fuera, para meter las de ahora.
                viejas = [i for (i,) in self._con.execute(
                    "SELECT l.id FROM libros l LEFT JOIN libros_version v ON v.libro_id = l.id "
                    "WHERE l.ruta LIKE ? AND (v.version IS NULL OR v.version != ?)",
                    (PREFIJO_BASE_INICIAL + "%", VERSION_MEDIDA),
                )]
                for i in viejas:
                    self._con.execute("DELETE FROM libros WHERE id = ?", (i,))
                sustituidos = len(viejas)
                for viejo_id, autor, titulo, anio, capa, ruta, n_palabras, huella in libros:
                    if self._con.execute("SELECT 1 FROM libros WHERE huella = ?", (huella,)).fetchone():
                        ya_estaban += 1
                        continue
                    nuevo_id = self._con.execute(
                        "INSERT INTO libros (autor, titulo, anio, capa, ruta, palabras, huella) VALUES (?,?,?,?,?,?,?)",
                        (autor, titulo, anio, capa, ruta, n_palabras, huella),
                    ).lastrowid
                    ids: dict[int, int] = {}
                    for pid, p_palabras, *valores in con.execute(
                        f"SELECT id, palabras, {lista} FROM parrafos WHERE libro_id = ? ORDER BY id", (viejo_id,)
                    ):
                        ids[pid] = self._con.execute(
                            f"INSERT INTO parrafos (libro_id, palabras, {lista}) VALUES (?, ?, {', '.join('?' * len(METRICAS))})",
                            (nuevo_id, p_palabras, *valores),
                        ).lastrowid
                    self._con.executemany(
                        "INSERT INTO parrafos_sin_medir (parrafo_id, metrica) VALUES (?, ?)",
                        [(ids[pid], m) for pid, m in con.execute(
                            "SELECT s.parrafo_id, s.metrica FROM parrafos_sin_medir s JOIN parrafos p ON p.id = s.parrafo_id "
                            "WHERE p.libro_id = ?", (viejo_id,))],
                    )
                    self._con.executemany(
                        "INSERT INTO rasgos (libro_id, rasgo_id, apariciones) VALUES (?, ?, ?)",
                        [(nuevo_id, r, n) for r, n in con.execute(
                            "SELECT rasgo_id, apariciones FROM rasgos WHERE libro_id = ?", (viejo_id,))],
                    )
                    self._con.executemany(
                        "INSERT INTO parrafos_rasgos (libro_id, parrafo_id, rasgo_id, apariciones) VALUES (?, ?, ?, ?)",
                        [(nuevo_id, ids[pid], r, n) for pid, r, n in con.execute(
                            "SELECT parrafo_id, rasgo_id, apariciones FROM parrafos_rasgos WHERE libro_id = ?", (viejo_id,))],
                    )
                    self._con.execute(
                        "INSERT OR REPLACE INTO libros_version (libro_id, version) VALUES (?, ?)", (nuevo_id, VERSION_MEDIDA)
                    )
                    anadidos += 1
                    palabras += n_palabras
        finally:
            con.close()
        if not self.hay_pendientes() and AVISO_METRICAS_ANTIGUAS in self.avisos_apertura:
            self.avisos_apertura.remove(AVISO_METRICAS_ANTIGUAS)
        self._invalidar()
        return ResultadoImportacion(anadidos, ya_estaban, palabras, sustituidos)

    def quitar_base_inicial(self) -> int:
        """Quita todas las obras de la base de partida (y sus cifras). Devuelve cuántas."""
        with self._con:
            n = self._con.execute("DELETE FROM libros WHERE ruta LIKE ?", (PREFIJO_BASE_INICIAL + "%",)).rowcount
        self._invalidar()
        return n

    def obras_de_serie(self) -> int:
        return self._con.execute("SELECT COUNT(*) FROM libros WHERE ruta LIKE ?", (PREFIJO_BASE_INICIAL + "%",)).fetchone()[0]

    def pendientes(self) -> list[Libro]:
        """Libros medidos con otra definición de las métricas (o sin versión): los que «Recalcular» rehace."""
        filas = self._con.execute(
            f"SELECT {', '.join('l.' + c for c in _COLUMNAS_LIBRO.split(', '))} FROM libros l "
            "LEFT JOIN libros_version v ON v.libro_id = l.id "
            "WHERE v.version IS NULL OR v.version != ? ORDER BY l.id",
            (VERSION_MEDIDA,),
        ).fetchall()
        return [Libro(*f[:3], None if f[3] == ANIO_DESCONOCIDO else f[3], *f[4:]) for f in filas]

    def hay_pendientes(self) -> bool:
        return bool(self._con.execute(
            "SELECT 1 FROM libros l LEFT JOIN libros_version v ON v.libro_id = l.id "
            "WHERE v.version IS NULL OR v.version != ? LIMIT 1",
            (VERSION_MEDIDA,),
        ).fetchone())

    def recalcular(
        self,
        progreso: Callable[[int, int, str], None] | None = None,
        todo: bool = False,
        procesos: int | None = None,
    ) -> list[str]:
        """Vuelve a medir desde su archivo los libros pendientes (con `todo`, todos); avisa de los que
        fallen y continúa. Sin pendientes no hace nada.

        Los libros se leen y miden en `procesos` procesos a la vez (por defecto, `procesos_recalculo()`);
        con 1, o si los procesos no arrancan, uno detrás de otro. Cada libro se escribe en la base desde
        este proceso, en su propia transacción. `progreso(hechos, total, titulo)` se llama al empezar
        (0, total, "") y al guardar cada libro, con el título del que se está guardando."""
        libros = self.libros() if todo else self.pendientes()
        # Las obras de serie no tienen archivo: se ponen al día con el programa (importar_base_inicial).
        de_serie = sum(1 for lb in libros if es_de_serie(lb.ruta))
        libros = [lb for lb in libros if not es_de_serie(lb.ruta)]
        total = len(libros)
        avisos: dict[int, str] = {}  # por posición en `libros`, para devolverlos en orden
        hechos = 0
        if progreso is not None and libros:
            progreso(0, total, "")

        def guardar(n: int, libro: Libro, resultado: tuple[str, MedidaLibro | str]) -> None:
            nonlocal hechos
            hechos += 1
            if progreso is not None:
                progreso(hechos, total, libro.titulo)
            tipo, dato = resultado
            if tipo == "leer":
                avisos[n] = f'No puedo leer el archivo de "{libro.titulo}": {dato}'
                return
            if tipo != "ok":
                avisos[n] = f'No he podido recalcular "{libro.titulo}": {dato}'
                return
            try:
                with self._con:
                    self._con.execute("DELETE FROM parrafos WHERE libro_id = ?", (libro.id,))
                    self._con.execute("DELETE FROM rasgos WHERE libro_id = ?", (libro.id,))
                    self._con.execute("DELETE FROM parrafos_rasgos WHERE libro_id = ?", (libro.id,))
                    self._con.execute(
                        "UPDATE libros SET palabras = ?, huella = ? WHERE id = ?", (dato.palabras, dato.huella, libro.id)
                    )
                    self._escribir_medida(libro.id, dato)
            except Exception as e:
                avisos[n] = f'No he podido recalcular "{libro.titulo}": {str(e) or type(e).__name__}'

        tareas = []
        for n, libro in enumerate(libros):
            if Path(libro.ruta).is_file():
                tareas.append((n, libro))
            else:
                hechos += 1
                avisos[n] = f'No encuentro el archivo de "{libro.titulo}": {libro.ruta}'
        n_procesos = min(procesos_recalculo() if procesos is None else max(1, procesos), len(tareas))
        restantes = [(n, libro, None) for n, libro in tareas]
        if n_procesos > 1:
            restantes = _medir_en_paralelo(tareas, n_procesos, guardar)
        for n, libro, resultado in restantes:  # sin procesos aparte, o lo que quedó si fallaron
            guardar(n, libro, resultado or medir_archivo(libro.ruta))
        with self._con:
            self._con.execute(
                "INSERT OR REPLACE INTO meta (clave, valor) VALUES ('min_palabras', ?)", (str(MIN_PALABRAS_PARRAFO),)
            )
            if not self.hay_pendientes():  # para versiones anteriores del programa que abran esta base
                self._con.execute(
                    "INSERT OR REPLACE INTO meta (clave, valor) VALUES ('version_metricas', ?)", (VERSION_METRICAS,)
                )
        quedan = self.hay_pendientes()  # el aviso sigue a lo que hay ahora, no a lo que había al abrir
        if quedan and AVISO_METRICAS_ANTIGUAS not in self.avisos_apertura:
            self.avisos_apertura.append(AVISO_METRICAS_ANTIGUAS)
        elif not quedan and AVISO_METRICAS_ANTIGUAS in self.avisos_apertura:
            self.avisos_apertura.remove(AVISO_METRICAS_ANTIGUAS)
        self._invalidar()
        resultado = [avisos[n] for n in sorted(avisos)]
        if de_serie:
            resultado.append(
                AVISO_RECALCULAR_DE_SERIE_UNO if de_serie == 1 else AVISO_RECALCULAR_DE_SERIE.format(n=num(de_serie))
            )
        return resultado

    # --- consultas -----------------------------------------------------------

    @staticmethod
    def _marcadores(capas: tuple[str, ...]) -> str:
        return ", ".join("?" * len(capas))

    def palabras(self, capas: tuple[str, ...] = CAPAS_ORIGINALES) -> int:
        capas = tuple(capas)
        if not capas:
            return 0
        clave = ("palabras", capas)
        if clave not in self._cache:
            self._cache[clave] = self._con.execute(
                f"SELECT COALESCE(SUM(palabras), 0) FROM libros WHERE capa IN ({self._marcadores(capas)})", capas
            ).fetchone()[0]
        return self._cache[clave]

    def _valores_ordenados(self, metrica: str, capa: str | None) -> array:
        if metrica not in METRICAS:
            raise ValueError(f"Métrica desconocida: {metrica}.")
        capas = CAPAS_ORIGINALES if capa is None else (capa,)
        clave = (metrica, capas)
        valores = self._cache.get(clave)
        if valores is not None:
            return valores
        firma = _firma(self.ruta)
        archivo = _clave_ruta(self.ruta)
        with _CERROJO_COMPARTIDA:
            entrada = _COMPARTIDA.get(archivo)
            if firma is not None and entrada is not None and entrada[0] == firma:
                valores = entrada[1].get(clave)
        if valores is None:
            # array('d'): la cuarta parte de memoria que una lista de floats; bisect funciona igual.
            valores = array("d", (
                f[0]
                for f in self._con.execute(
                    f"SELECT p.{metrica} FROM parrafos p JOIN libros l ON l.id = p.libro_id "
                    f"WHERE l.capa IN ({self._marcadores(capas)}) AND NOT EXISTS ("
                    f"SELECT 1 FROM parrafos_sin_medir s WHERE s.parrafo_id = p.id AND s.metrica = ?) ORDER BY 1",
                    (*capas, metrica),
                )
            ))
            if firma is not None and not self._con.in_transaction:
                with _CERROJO_COMPARTIDA:
                    entrada = _COMPARTIDA.get(archivo)
                    if entrada is None or entrada[0] != firma:
                        entrada = (firma, {})
                        _COMPARTIDA[archivo] = entrada
                    entrada[1][clave] = valores
        self._cache[clave] = valores
        return valores

    def percentil(self, metrica: str, valor: float, capa: str | None = None) -> float | None:
        valores = self._valores_ordenados(metrica, capa)
        if not valores:
            return None
        return 100.0 * bisect.bisect_right(valores, valor) / len(valores)

    def percentil_desde_arriba(self, metrica: str, valor: float, capa: str | None = None) -> float | None:
        """Porcentaje de párrafos con un valor igual o mayor: el lado alto, con los empates, como `percentil`
        cuenta los iguales en el lado bajo."""
        valores = self._valores_ordenados(metrica, capa)
        if not valores:
            return None
        return 100.0 * (len(valores) - bisect.bisect_left(valores, valor)) / len(valores)

    def cuantil(self, metrica: str, q: float, capa: str | None = None) -> float | None:
        """El valor por debajo del cual queda la fracción `q` de los párrafos (el más cercano, sin interpolar)."""
        valores = self._valores_ordenados(metrica, capa)
        if not valores:
            return None
        return valores[min(len(valores) - 1, max(0, round(q * (len(valores) - 1))))]

    def mediana(self, metrica: str, capa: str | None = None) -> float | None:
        valores = self._valores_ordenados(metrica, capa)
        if not valores:
            return None
        n = len(valores)
        return valores[n // 2] if n % 2 else (valores[n // 2 - 1] + valores[n // 2]) / 2

    def frecuencia(self, rasgo_id: str, capa: str | None = None) -> tuple[int, int] | None:
        capas = CAPAS_ORIGINALES if capa is None else (capa,)
        clave = ("frecuencia", rasgo_id, capas)
        if clave in self._cache:
            return self._cache[clave]
        marcas = self._marcadores(capas)
        n_libros = self._con.execute(f"SELECT COUNT(*) FROM libros WHERE capa IN ({marcas})", capas).fetchone()[0]
        if not n_libros:
            resultado = None
        else:
            apariciones = self._con.execute(
                f"SELECT COALESCE(SUM(r.apariciones), 0) FROM rasgos r JOIN libros l ON l.id = r.libro_id "
                f"WHERE r.rasgo_id = ? AND l.capa IN ({marcas})",
                (rasgo_id, *capas),
            ).fetchone()[0]
            resultado = (apariciones, self.palabras(capas))
        self._cache[clave] = resultado
        return resultado

    # --- entrenamiento -------------------------------------------------------

    def fuentes_control(self) -> set[str]:
        """Las IA distintas de la capa de control, por familia: la primera palabra del «autor», sin
        distinguir mayúsculas («Claude Opus 5.5» y «Claude Haiku» son la misma IA, «claude»), porque
        el detector tiene que aprender de casas distintas (decisión del autor, 29-11-2026).
        «Autor desconocido» no cuenta: no dice qué IA escribió el texto."""
        clave = ("fuentes_control",)
        if clave not in self._cache:
            filas = self._con.execute("SELECT DISTINCT autor FROM libros WHERE capa = ?", (CAPA_CONTROL,))
            self._cache[clave] = frozenset(k for (autor,) in filas if (k := _familia_ia(autor)))
        return set(self._cache[clave])

    def nombres_control(self) -> list[str]:
        """Las mismas IA que `fuentes_control`, con el nombre tal como se escribió la primera vez, en orden alfabético."""
        nombres: dict[str, str] = {}
        for (autor,) in self._con.execute("SELECT autor FROM libros WHERE capa = ? ORDER BY id", (CAPA_CONTROL,)):
            clave = _familia_ia(autor)
            if clave:
                nombres.setdefault(clave, _PALABRA_IA.search(autor).group())
        return sorted(nombres.values(), key=str.casefold)

    def cambiar_ficha(self, libro_id: int, autor: str, titulo: str, anio: int | None) -> Libro:
        """Corrige autor, título y año de un libro ya alimentado (sus cifras no cambian)."""
        libro = next((lb for lb in self.libros() if lb.id == libro_id), None)
        if libro is None:
            raise LibroRechazado("Ese libro ya no está en la base.")
        if libro.capa in ("clasicos", "moderna", "traducida") and anio is not None and anio >= ANIO_CORTE:
            raise LibroRechazado(f"En esta capa el libro tiene que ser anterior a {ANIO_CORTE}.")
        with self._con:
            self._con.execute(
                "UPDATE libros SET autor = ?, titulo = ?, anio = ? WHERE id = ?",
                (autor, titulo, ANIO_DESCONOCIDO if anio is None else anio, libro_id),
            )
        self._invalidar()
        return next(lb for lb in self.libros() if lb.id == libro_id)

    def palabras_grupos(self) -> list[int]:
        """Palabras de cada grupo de párrafos, en el mismo orden que `filas_entrenamiento`."""
        return [n for (n,) in self._con.execute("SELECT palabras FROM parrafos ORDER BY libro_id, id")]

    def filas_entrenamiento(self) -> tuple[list[dict[str, float]], list[int], list[int], list[str]]:
        """Una fila por grupo de párrafos: métricas + frecuencia por 1.000 palabras de cada rasgo."""
        ids_rasgos = [r.id for r in cargar_rasgos()]
        cuentas: dict[int, dict[str, int]] = {}
        for pid, rid, n in self._con.execute("SELECT parrafo_id, rasgo_id, apariciones FROM parrafos_rasgos"):
            cuentas.setdefault(pid, {})[rid] = n
        X, y, libros, capas = [], [], [], []
        consulta = (
            f"SELECT p.id, p.libro_id, p.palabras, l.capa, {', '.join('p.' + m for m in METRICAS)} "
            "FROM parrafos p JOIN libros l ON l.id = p.libro_id ORDER BY p.libro_id, p.id"
        )
        for pid, libro_id, palabras, capa, *valores in self._con.execute(consulta):
            fila = dict(zip(METRICAS, valores))
            propias = cuentas.get(pid, {})
            for rid in ids_rasgos:
                fila[f"rasgo:{rid}"] = 1000.0 * propias.get(rid, 0) / palabras if palabras else 0.0
            X.append(fila)
            y.append(1 if capa == CAPA_CONTROL else 0)
            libros.append(libro_id)
            capas.append(capa)
        return X, y, libros, capas


# --- Propuesta de metadatos ---------------------------------------------------

_NOMBRE = re.compile(r"^\s*(?P<autor>.+?)\s+[-–—]\s+(?P<titulo>.+?)\s*(?:\((?P<anio>\d{4})\))?\s*$")
# «Galdós-Miau(1888)»: un solo guion pegado también separa autor y título; con varios es un título con guiones.
_NOMBRE_PEGADO = re.compile(r"^\s*(?P<autor>[A-ZÁÉÍÓÚÑÜ][^-]+?)-(?P<titulo>[^-]{2,}?)\s*(?:\((?P<anio>\d{4})\))?\s*$")
_SOLO_TITULO_ANIO = re.compile(r"^\s*(?P<titulo>.+?)\s*\((?P<anio>\d{4})\)\s*$")
ANIO_MINIMO = 1400
_AVISO_FECHA_NO_VALIDA = "Fecha del EPUB no válida; pon el año de la obra."
_AVISO_EDICION = "La fecha del EPUB puede ser la de la edición digital; pon el año de la obra."


def _desde_nombre(nombre: str) -> tuple[str | None, str | None, int | None]:
    base = Path(nombre).stem
    m = _NOMBRE.match(base) or _NOMBRE_PEGADO.match(base)
    if m:
        return m["autor"], m["titulo"], int(m["anio"]) if m["anio"] else None
    m = _SOLO_TITULO_ANIO.match(base)
    if m:
        return None, m["titulo"], int(m["anio"])
    return None, re.sub(r"[-_]+", " ", base).strip() or None, None


def _local(etiqueta: str) -> str:
    return etiqueta.rsplit("}", 1)[-1]


def _desde_epub(datos: bytes) -> tuple[str | None, str | None, int | None]:
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zz:
            z = ZipConTope(zz, "EPUB")  # leer la ficha tampoco puede descomprimir sin límite
            nombres = {posixpath.normpath(n.replace("\\", "/")).lstrip("/"): n for n in zz.namelist()}
            contenedor = ET.fromstring(z.read(nombres["META-INF/container.xml"]))
            opf_raw = next(e.get("full-path") for e in contenedor.iter() if _local(e.tag) == "rootfile" and e.get("full-path"))
            opf_norm = posixpath.normpath(unquote(opf_raw.strip()).replace("\\", "/")).lstrip("/")
            opf_nombre = nombres.get(opf_norm) or nombres.get(posixpath.normpath(opf_raw.strip().replace("\\", "/")).lstrip("/"))
            if opf_nombre is None:
                return None, None, None
            opf = ET.fromstring(z.read(opf_nombre))
    except (zipfile.BadZipFile, KeyError, StopIteration, ET.ParseError, OSError, EOFError, ArchivoDemasiadoGrande):
        return None, None, None
    campos: dict[str, str] = {}
    for e in opf.iter():
        nombre = _local(e.tag)
        if nombre in ("creator", "title", "date") and nombre not in campos and e.text and e.text.strip():
            campos[nombre] = e.text.strip()
    anio = None
    if "date" in campos and (m := re.search(r"\d{4}", campos["date"])):
        anio = int(m.group())
    return campos.get("creator"), campos.get("title"), anio


def proponer_metadatos(nombre_archivo: str, datos: bytes) -> Propuesta:
    ext = Path(nombre_archivo).suffix.lower()
    if ext not in EXTENSIONES:
        return Propuesta(nombre_archivo, None, None, None, f"Formato no admitido: {ext}")
    autor, titulo, anio = _desde_nombre(nombre_archivo)
    aviso = None
    if ext == ".epub":
        a, t, y = _desde_epub(datos)
        autor, titulo = a or autor, t or titulo
        if y is not None:
            if y < ANIO_MINIMO or y > date.today().year:
                anio = None
                aviso = _AVISO_FECHA_NO_VALIDA
            else:
                anio = y
                if y >= ANIO_CORTE:
                    aviso = _AVISO_EDICION
    return Propuesta(nombre_archivo, autor, titulo, anio, aviso)
