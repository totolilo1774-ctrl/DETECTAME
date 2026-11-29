"""Base de referencia: métricas y frecuencias de libros humanos (y del control de IA) en SQLite.

No se guarda ningún texto de los libros, solo cifras por párrafo y recuentos de rasgos,
más autor, título y ruta del archivo.
"""

import bisect
import hashlib
import io
import posixpath
import re
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import unquote

from detectame.metricas import METRICAS, buscar_rasgos, calcular_metricas, cargar_rasgos
from detectame.textos import contar_palabras, leer_archivo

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
AVISO_METRICAS_ANTIGUAS = (
    "Las cifras de la base se calcularon con una versión anterior del programa: pulsa «Recalcular» "
    "y después vuelve a entrenar el detector, o las comparaciones no serán fiables."
)

# Lo que se guarda cuando el autor deja la ficha sin autor. En la capa de control no cuenta como una IA.
AUTOR_DESCONOCIDO = "Autor desconocido"

# La columna `anio` es NOT NULL en las bases ya creadas: el año desconocido se guarda como 0.
ANIO_DESCONOCIDO = 0


class LibroRechazado(ValueError):
    pass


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


_COLUMNAS_LIBRO = "id, autor, titulo, anio, capa, ruta, palabras, huella"


class BaseReferencia:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(self.ruta)
        self._con.execute("PRAGMA foreign_keys = ON")
        self._cache: dict[tuple[str, tuple[str, ...]], list[float]] = {}
        columnas = ", ".join(f"{m} REAL NOT NULL" for m in METRICAS)
        existia = self._con.execute("SELECT 1 FROM sqlite_master WHERE name = 'libros'").fetchone() is not None
        tenia_tabla = self._con.execute("SELECT 1 FROM sqlite_master WHERE name = 'parrafos_rasgos'").fetchone()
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
                """
            )
            self._con.execute(
                "INSERT OR IGNORE INTO meta (clave, valor) VALUES ('min_palabras', ?)",
                (str(MIN_PALABRAS_PARRAFO),),
            )
            hay_libros = self._con.execute("SELECT 1 FROM libros LIMIT 1").fetchone() is not None
            if not hay_libros:  # base vacía: ya nace con las definiciones actuales
                self._con.execute(
                    "INSERT OR REPLACE INTO meta (clave, valor) VALUES ('version_metricas', ?)", (VERSION_METRICAS,)
                )
        fila = self._con.execute("SELECT valor FROM meta WHERE clave = 'version_metricas'").fetchone()
        if (fila[0] if fila else None) != VERSION_METRICAS:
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

    # --- alimentar -----------------------------------------------------------

    def _guardar_cifras(self, libro_id: int, texto: str) -> None:
        ids, inicios, fines = [], [], []
        for m in calcular_metricas(texto, MIN_PALABRAS_PARRAFO):
            cur = self._con.execute(
                f"INSERT INTO parrafos (libro_id, palabras, {', '.join(METRICAS)}) "
                f"VALUES (?, ?, {', '.join('?' * len(METRICAS))})",
                (libro_id, m.palabras, *(m.valores[k] for k in METRICAS)),
            )
            ids.append(cur.lastrowid)  # = parrafos.id
            if m.detalle is not None:
                self._con.executemany(
                    "INSERT INTO parrafos_sin_medir (parrafo_id, metrica) VALUES (?, ?)",
                    [(cur.lastrowid, k) for k in METRICAS if k not in m.detalle.medibles],
                )
            inicios.append(m.tramo.inicio)
            fines.append(m.tramo.fin)
        rasgos = cargar_rasgos()
        cuentas = {r.id: 0 for r in rasgos}
        por_grupo: dict[tuple[int, str], int] = {}
        for c in buscar_rasgos(texto, rasgos):
            cuentas[c.rasgo_id] += 1
            if ids:
                # Grupo que contiene el inicio; si cae entre grupos, el siguiente (o el último).
                i = bisect.bisect_right(inicios, c.tramo.inicio) - 1
                if i < 0 or c.tramo.inicio >= fines[i]:
                    i = min(i + 1, len(ids) - 1)
                clave = (ids[i], c.rasgo_id)
                por_grupo[clave] = por_grupo.get(clave, 0) + 1
        self._con.executemany(
            "INSERT INTO rasgos (libro_id, rasgo_id, apariciones) VALUES (?, ?, ?)",
            [(libro_id, rid, n) for rid, n in cuentas.items()],
        )
        self._con.executemany(
            "INSERT INTO parrafos_rasgos (libro_id, parrafo_id, rasgo_id, apariciones) VALUES (?, ?, ?, ?)",
            [(libro_id, pid, rid, n) for (pid, rid), n in por_grupo.items()],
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
        with self._con:
            cur = self._con.execute(
                "INSERT INTO libros (autor, titulo, anio, capa, ruta, palabras, huella) VALUES (?,?,?,?,?,?,?)",
                (autor, titulo, ANIO_DESCONOCIDO if anio is None else anio, capa, str(ruta_archivo), palabras, huella),
            )
            self._guardar_cifras(cur.lastrowid, texto)
        self._cache.clear()
        return Libro(cur.lastrowid, autor, titulo, anio, capa, str(ruta_archivo), palabras, huella)

    # --- gestión -------------------------------------------------------------

    def libros(self) -> list[Libro]:
        filas = self._con.execute(f"SELECT {_COLUMNAS_LIBRO} FROM libros ORDER BY id").fetchall()
        return [Libro(*f[:3], None if f[3] == ANIO_DESCONOCIDO else f[3], *f[4:]) for f in filas]

    def quitar(self, libro_id: int) -> None:
        with self._con:
            self._con.execute("DELETE FROM libros WHERE id = ?", (libro_id,))
        self._cache.clear()

    def recalcular(self, progreso: Callable[[int, int, str], None] | None = None) -> list[str]:
        """Recalcula cifras y rasgos de cada libro desde su archivo; avisa de los que fallen y continúa.

        `progreso(n, total, titulo)` se llama antes de cada libro (n empieza en 1)."""
        avisos = []
        libros = self.libros()
        for n, libro in enumerate(libros, 1):
            if progreso is not None:
                progreso(n, len(libros), libro.titulo)
            ruta = Path(libro.ruta)
            if not ruta.is_file():
                avisos.append(f'No encuentro el archivo de "{libro.titulo}": {libro.ruta}')
                continue
            try:
                texto = leer_archivo(ruta.name, ruta.read_bytes())
            except Exception as e:
                motivo = str(e) or type(e).__name__
                avisos.append(f'No puedo leer el archivo de "{libro.titulo}": {motivo}')
                continue
            try:
                with self._con:
                    self._con.execute("DELETE FROM parrafos WHERE libro_id = ?", (libro.id,))
                    self._con.execute("DELETE FROM rasgos WHERE libro_id = ?", (libro.id,))
                    self._con.execute("DELETE FROM parrafos_rasgos WHERE libro_id = ?", (libro.id,))
                    self._con.execute(
                        "UPDATE libros SET palabras = ?, huella = ? WHERE id = ?",
                        (contar_palabras(texto), _huella(texto), libro.id),
                    )
                    self._guardar_cifras(libro.id, texto)
            except Exception as e:
                motivo = str(e) or type(e).__name__
                avisos.append(f'No he podido recalcular "{libro.titulo}": {motivo}')
                continue
        with self._con:
            self._con.execute(
                "INSERT OR REPLACE INTO meta (clave, valor) VALUES ('min_palabras', ?)",
                (str(MIN_PALABRAS_PARRAFO),),
            )
            if not avisos:  # con algún libro sin recalcular, la base sigue mezclando definiciones
                self._con.execute(
                    "INSERT OR REPLACE INTO meta (clave, valor) VALUES ('version_metricas', ?)", (VERSION_METRICAS,)
                )
        self._cache.clear()
        return avisos

    # --- consultas -----------------------------------------------------------

    @staticmethod
    def _marcadores(capas: tuple[str, ...]) -> str:
        return ", ".join("?" * len(capas))

    def palabras(self, capas: tuple[str, ...] = CAPAS_ORIGINALES) -> int:
        capas = tuple(capas)
        if not capas:
            return 0
        fila = self._con.execute(
            f"SELECT COALESCE(SUM(palabras), 0) FROM libros WHERE capa IN ({self._marcadores(capas)})", capas
        ).fetchone()
        return fila[0]

    def _valores_ordenados(self, metrica: str, capa: str | None) -> list[float]:
        if metrica not in METRICAS:
            raise ValueError(f"Métrica desconocida: {metrica}.")
        capas = CAPAS_ORIGINALES if capa is None else (capa,)
        clave = (metrica, capas)
        valores = self._cache.get(clave)
        if valores is None:
            valores = [
                f[0]
                for f in self._con.execute(
                    f"SELECT p.{metrica} FROM parrafos p JOIN libros l ON l.id = p.libro_id "
                    f"WHERE l.capa IN ({self._marcadores(capas)}) AND NOT EXISTS ("
                    f"SELECT 1 FROM parrafos_sin_medir s WHERE s.parrafo_id = p.id AND s.metrica = ?) ORDER BY 1",
                    (*capas, metrica),
                )
            ]
            self._cache[clave] = valores
        return valores

    def percentil(self, metrica: str, valor: float, capa: str | None = None) -> float | None:
        valores = self._valores_ordenados(metrica, capa)
        if not valores:
            return None
        return 100.0 * bisect.bisect_right(valores, valor) / len(valores)

    def mediana(self, metrica: str, capa: str | None = None) -> float | None:
        valores = self._valores_ordenados(metrica, capa)
        if not valores:
            return None
        n = len(valores)
        return valores[n // 2] if n % 2 else (valores[n // 2 - 1] + valores[n // 2]) / 2

    def frecuencia(self, rasgo_id: str, capa: str | None = None) -> tuple[int, int] | None:
        capas = CAPAS_ORIGINALES if capa is None else (capa,)
        marcas = self._marcadores(capas)
        n_libros = self._con.execute(f"SELECT COUNT(*) FROM libros WHERE capa IN ({marcas})", capas).fetchone()[0]
        if not n_libros:
            return None
        apariciones = self._con.execute(
            f"SELECT COALESCE(SUM(r.apariciones), 0) FROM rasgos r JOIN libros l ON l.id = r.libro_id "
            f"WHERE r.rasgo_id = ? AND l.capa IN ({marcas})",
            (rasgo_id, *capas),
        ).fetchone()[0]
        return apariciones, self.palabras(capas)

    # --- entrenamiento -------------------------------------------------------

    def fuentes_control(self) -> set[str]:
        """Las IA distintas de la capa de control, según el campo «autor» (sin distinguir mayúsculas).
        «Autor desconocido» no cuenta: no dice qué IA escribió el texto."""
        filas = self._con.execute("SELECT DISTINCT autor FROM libros WHERE capa = ?", (CAPA_CONTROL,))
        return {f[0].strip().casefold() for f in filas if f[0].strip() and f[0].strip() != AUTOR_DESCONOCIDO}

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
        self._cache.clear()
        return next(lb for lb in self.libros() if lb.id == libro_id)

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
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            nombres = {posixpath.normpath(n.replace("\\", "/")).lstrip("/"): n for n in z.namelist()}
            contenedor = ET.fromstring(z.read(nombres["META-INF/container.xml"]))
            opf_raw = next(e.get("full-path") for e in contenedor.iter() if _local(e.tag) == "rootfile" and e.get("full-path"))
            opf_norm = posixpath.normpath(unquote(opf_raw.strip()).replace("\\", "/")).lstrip("/")
            opf_nombre = nombres.get(opf_norm) or nombres.get(posixpath.normpath(opf_raw.strip().replace("\\", "/")).lstrip("/"))
            if opf_nombre is None:
                return None, None, None
            opf = ET.fromstring(z.read(opf_nombre))
    except (zipfile.BadZipFile, KeyError, StopIteration, ET.ParseError, OSError):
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
