"""Lectura de archivos y división de textos en párrafos, frases y bloques.

Todos los `Tramo` apuntan al texto original: `texto[t.inicio:t.fin] == t.texto`,
y `texto` nunca tiene espacios al principio ni al final.
"""

import codecs
import io
import posixpath
import re
import statistics
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import PurePath
from urllib.parse import unquote

# Topes para EPUB y DOCX (son archivos zip): un archivo trucado de pocos KB puede descomprimirse en
# muchos GB y tumbar el programa. El tamaño que declara el propio zip no es de fiar: se lee contando.
MAX_TOTAL_ZIP = 200 * 1024 * 1024  # bytes descomprimidos entre todos los archivos de dentro
MAX_MIEMBRO_ZIP = 50 * 1024 * 1024  # bytes descomprimidos de uno solo
MAX_MIEMBROS_ZIP = 10_000
_TROZO_ZIP = 1024 * 1024

ABREVIATURAS = {"sr", "sra", "srta", "dr", "dra", "d", "dña", "etc", "pág", "págs", "núm", "av", "ud", "uds"}


@dataclass(frozen=True)
class Tramo:
    inicio: int  # posición en caracteres del texto completo
    fin: int  # exclusivo
    texto: str


def contar_palabras(texto: str) -> int:
    """Palabras con letras de cualquier idioma: «canción» y «también» cuentan como una."""
    return len(re.findall(r"\w+", texto))


class ArchivoDemasiadoGrande(ValueError):
    """EPUB o DOCX que ocupa demasiado al descomprimirlo (o que lo intenta)."""


def _demasiado_al_descomprimir(tipo: str) -> ArchivoDemasiadoGrande:
    from detectame.formato import num

    return ArchivoDemasiadoGrande(
        f"Este {tipo} ocupa demasiado al descomprimirlo (el máximo son {num(MAX_TOTAL_ZIP / (1024 * 1024))} MB "
        f"en total y {num(MAX_MIEMBRO_ZIP / (1024 * 1024))} MB por cada archivo de dentro): puede estar dañado "
        "o preparado para bloquear el programa. No lo he abierto."
    )


class ZipConTope:
    """Lee los archivos de un zip sin pasar de los topes, contando los bytes de verdad."""

    def __init__(self, z: zipfile.ZipFile, tipo: str) -> None:
        from detectame.formato import num

        self.z, self.tipo, self.leidos = z, tipo, 0
        infos = z.infolist()
        if len(infos) > MAX_MIEMBROS_ZIP:
            raise ArchivoDemasiadoGrande(
                f"Este {tipo} tiene demasiados archivos dentro (más de {num(MAX_MIEMBROS_ZIP)}): puede estar "
                "dañado o preparado para bloquear el programa. No lo he abierto."
            )
        # Primer filtro, con lo que dice el zip; luego, al leer, se cuenta de verdad.
        if any(i.file_size > MAX_MIEMBRO_ZIP for i in infos) or sum(i.file_size for i in infos) > MAX_TOTAL_ZIP:
            raise _demasiado_al_descomprimir(tipo)

    def _leer(self, miembro: str | zipfile.ZipInfo, guardar: bool) -> bytes:
        partes, total = [], 0
        with self.z.open(miembro) as f:
            while trozo := f.read(_TROZO_ZIP):
                total += len(trozo)
                if total > MAX_MIEMBRO_ZIP or self.leidos + total > MAX_TOTAL_ZIP:
                    raise _demasiado_al_descomprimir(self.tipo)
                if guardar:
                    partes.append(trozo)
        self.leidos += total
        return b"".join(partes)

    def read(self, nombre: str) -> bytes:
        return self._leer(nombre, guardar=True)


def comprobar_zip(datos: bytes, tipo: str) -> None:
    """Rechaza un zip (DOCX, EPUB) que pasaría de los topes al descomprimirlo, sin guardarlo en memoria:
    lee cada archivo de dentro contando bytes y tira lo leído. Un zip roto lo deja pasar: fallará al abrirlo."""
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            lector = ZipConTope(z, tipo)
            for info in z.infolist():
                lector._leer(info, guardar=False)
    except (zipfile.BadZipFile, OSError, EOFError, NotImplementedError, RuntimeError):
        return


# --- Lectura de archivos ---------------------------------------------------

def leer_archivo(nombre: str, datos: bytes) -> str:
    extension = PurePath(nombre).suffix.lower()
    if extension in (".txt", ".md"):
        return _leer_texto_plano(datos)
    if extension == ".docx":
        return _leer_docx(datos)
    if extension == ".pdf":
        return _leer_pdf(datos)
    if extension == ".epub":
        return _leer_epub(datos)
    raise ValueError(f"Formato no admitido: {extension or nombre}")


def decodificar_bytes(datos: bytes) -> str:
    """UTF-8 (con o sin BOM), UTF-16 con BOM y, si no, Windows-1252.

    CP1252 es lo que guarda el Bloc de notas en «ANSI» y contiene Latin-1
    salvo en 0x80-0x9F, donde están las rayas, las comillas y el euro.
    Los pocos bytes que CP1252 deja sin definir se leen como en Latin-1.
    """
    if datos.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return datos.decode("utf-16")
        except UnicodeDecodeError:
            pass
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    return datos.decode("cp1252", errors="detectame_latin1")


def _como_latin1(error: UnicodeDecodeError) -> tuple[str, int]:
    trozo = error.object[error.start:error.end]
    return bytes(trozo).decode("latin-1"), error.end


codecs.register_error("detectame_latin1", _como_latin1)


def _leer_texto_plano(datos: bytes) -> str:
    texto = decodificar_bytes(datos)
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def _leer_docx(datos: bytes) -> str:
    from docx import Document

    comprobar_zip(datos, "DOCX")

    documento = Document(io.BytesIO(datos))
    return "\n\n".join(p.text.strip() for p in documento.paragraphs if p.text.strip())


_BLOQUES_HTML = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "br", "section", "article", "tr"}
_ETIQUETAS_EN_LINEA = {"a", "span", "sup", "sub", "i", "em", "b", "strong", "small"}
_OMITIR_ETIQUETAS = {"head", "style", "script", "nav"}
_OMITIR_TIPOS = {"footnote", "footnotes", "endnote", "endnotes", "rearnote", "rearnotes", "noteref", "toc", "doc-footnote", "doc-endnote", "doc-toc"}


class _ExtractorXhtml(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parrafos: list[str] = []
        self._actual: list[str] = []
        self._omitir: str | None = None
        self._profundidad = 0

    def _cerrar(self) -> None:
        texto = " ".join("".join(self._actual).split())
        if texto:
            self.parrafos.append(texto)
        self._actual = []

    def handle_starttag(self, tag, attrs):
        if self._omitir:
            if tag == self._omitir:
                self._profundidad += 1
            return
        tipos = set()
        for nombre, valor in attrs:
            if nombre in ("epub:type", "role") and valor:
                tipos.update(valor.split())
        if tag in _OMITIR_ETIQUETAS or tipos & _OMITIR_TIPOS:
            if tag not in _ETIQUETAS_EN_LINEA:
                self._cerrar()
            self._omitir, self._profundidad = tag, 1
        elif tag in _BLOQUES_HTML:
            self._cerrar()

    def handle_startendtag(self, tag, attrs):
        if not self._omitir and tag in _BLOQUES_HTML:
            self._cerrar()

    def handle_endtag(self, tag):
        if self._omitir:
            if tag == self._omitir:
                self._profundidad -= 1
                if self._profundidad == 0:
                    self._omitir = None
            return
        if tag in _BLOQUES_HTML:
            self._cerrar()

    def handle_data(self, data):
        if not self._omitir:
            self._actual.append(data)


def _etiqueta(elemento: ET.Element) -> str:
    return elemento.tag.rsplit("}", 1)[-1]


def _normalizar_ruta_zip(ruta: str) -> str:
    limpia = posixpath.normpath(ruta.strip().replace("\\", "/")).lstrip("/")
    return "" if limpia == "." else limpia


def _buscar_en_zip(nombres: dict[str, str], minusculas: dict[str, str], ruta: str) -> str | None:
    for candidata in (ruta, unquote(ruta)):
        norm = _normalizar_ruta_zip(candidata)
        if norm in nombres:
            return nombres[norm]
        if norm.lower() in minusculas:
            return minusculas[norm.lower()]
    return None


def _decodificar_html(datos: bytes) -> str:
    return decodificar_bytes(datos)


def _es_item_html(item: ET.Element) -> bool:
    tipo = (item.get("media-type") or "").lower()
    if "html" in tipo:
        return True
    if not tipo:
        href = (item.get("href") or "").split("#", 1)[0].lower()
        return href.endswith((".xhtml", ".html", ".htm"))
    return False


def _leer_epub(datos: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zz:
            z = ZipConTope(zz, "EPUB")
            nombres = {_normalizar_ruta_zip(n): n for n in zz.namelist()}
            minusculas = {k.lower(): v for k, v in nombres.items()}
            cont_nombre = _buscar_en_zip(nombres, minusculas, "META-INF/container.xml")
            ruta_opf_raw: str | None = None
            if cont_nombre is not None:
                contenedor = ET.fromstring(z.read(cont_nombre))
                ruta_opf_raw = next(
                    (e.get("full-path") for e in contenedor.iter() if _etiqueta(e) == "rootfile" and e.get("full-path")),
                    None,
                )
            opf_nombre = _buscar_en_zip(nombres, minusculas, ruta_opf_raw) if ruta_opf_raw else None
            if opf_nombre is None:
                opf_nombre = next((n for n in zz.namelist() if n.lower().endswith(".opf")), None)
            if opf_nombre is None:
                raise KeyError("OPF no encontrado")

            opf = ET.fromstring(z.read(opf_nombre))
            carpeta = posixpath.dirname(_normalizar_ruta_zip(opf_nombre))
            items_manifiesto = [e for e in opf.iter() if _etiqueta(e) == "item"]
            manifiesto = {e.get("id"): e for e in items_manifiesto if e.get("id")}
            itemrefs = [e for e in opf.iter() if _etiqueta(e) == "itemref"]
            secuencia = [manifiesto.get(ref.get("idref")) for ref in itemrefs] if itemrefs else items_manifiesto

            parrafos: list[str] = []
            leidos = 0
            faltantes = 0
            for item in secuencia:
                if item is None or "nav" in (item.get("properties") or "").split():
                    continue
                if not _es_item_html(item):
                    continue
                href = (item.get("href") or "").split("#", 1)[0].strip()
                if not href:
                    continue
                objetivo = posixpath.join(carpeta, href.replace("\\", "/"))
                entrada = _buscar_en_zip(nombres, minusculas, objetivo)
                if entrada is None:
                    faltantes += 1
                    continue
                extractor = _ExtractorXhtml()
                extractor.feed(_decodificar_html(z.read(entrada)))
                extractor.close()
                extractor._cerrar()
                parrafos.extend(extractor.parrafos)
                leidos += 1
            if leidos == 0 and faltantes > 0:
                raise KeyError("Ningún capítulo legible")
    except ArchivoDemasiadoGrande:
        raise
    except (zipfile.BadZipFile, KeyError, StopIteration, ET.ParseError, ValueError, OSError, EOFError) as error:
        raise ValueError("No he podido leer el EPUB: el archivo está dañado o no es un EPUB válido.") from error
    return "\n\n".join(parrafos)


_FIN_DE_FRASE = (".", "?", "!", "…", ":", "»", '"', "”", ")")
_RAYAS = ("—", "–")


def _leer_pdf(datos: bytes) -> str:
    from pypdf import PdfReader

    paginas = []
    for pagina in PdfReader(io.BytesIO(datos)).pages:
        lineas = [l.strip() for l in (pagina.extract_text() or "").splitlines()]
        paginas.append([l for l in lineas if l and not re.fullmatch(r"\d+", l)])

    repetidas = _lineas_repetidas(paginas)
    lineas = [
        linea
        for pagina in paginas
        for linea in pagina
        if _normalizar(linea) not in repetidas
    ]
    return _reconstruir_parrafos(lineas)


def _normalizar(linea: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d+", "", linea)).strip().lower()


def _lineas_repetidas(paginas: list[list[str]]) -> set[str]:
    """Cabeceras y pies: primera y última línea de página presentes en >30 % de las páginas (y en 2 al menos)."""
    if len(paginas) < 2:
        return set()
    cuenta: Counter[str] = Counter()
    for pagina in paginas:
        bordes = {_normalizar(l) for l in pagina[:1] + pagina[-1:]}
        cuenta.update(b for b in bordes if b)
    return {linea for linea, veces in cuenta.items() if veces >= 2 and veces / len(paginas) > 0.3}


def _reconstruir_parrafos(lineas: list[str]) -> str:
    if not lineas:
        return ""
    # Un renglón de final de párrafo es claramente más corto que el ancho de caja.
    ancho = statistics.quantiles([len(l) for l in lineas], n=10)[-1] if len(lineas) > 1 else len(lineas[0])
    parrafos: list[str] = []
    actual = lineas[0]
    for anterior, linea in zip(lineas, lineas[1:]):
        termina = anterior.endswith(_FIN_DE_FRASE)
        if termina and (len(anterior) < 0.85 * ancho or linea.startswith(_RAYAS)):
            parrafos.append(actual)
            actual = linea
        elif re.search(r"[^\W\d_]-$", anterior) and linea[:1].islower():
            actual = actual[:-1] + linea  # palabra partida a final de renglón
        else:
            actual += " " + linea
    parrafos.append(actual)
    return "\n\n".join(parrafos)


# --- División en párrafos y frases ----------------------------------------

def _recortar(texto: str, inicio: int, fin: int, desplazamiento: int = 0) -> Tramo | None:
    trozo = texto[inicio:fin]
    limpio = trozo.strip()
    if not limpio:
        return None
    ini = inicio + (len(trozo) - len(trozo.lstrip()))
    return Tramo(ini + desplazamiento, ini + len(limpio) + desplazamiento, limpio)


def dividir_en_parrafos(texto: str) -> list[Tramo]:
    tramos, inicio = [], 0
    for corte in re.finditer(r"\n[ \t\r]*\n\s*", texto):
        tramo = _recortar(texto, inicio, corte.start())
        if tramo:
            tramos.append(tramo)
        inicio = corte.end()
    tramo = _recortar(texto, inicio, len(texto))
    if tramo:
        tramos.append(tramo)
    return tramos


_LIMITE_FRASE = re.compile(r"([.?!…]+)([»\"”’)\]]*)(\s+)(?=[A-ZÁÉÍÓÚÑÜ—–¿¡«\"“(\[])")


def _es_limite_real(parrafo: str, m: re.Match) -> bool:
    terminador, cierre = m.group(1), m.group(2)
    siguiente = parrafo[m.end():m.end() + 2]
    # Inciso del narrador: «—¿Y ahora qué? —dijo.» sigue en la misma frase.
    if terminador[-1] in "?!" and siguiente[:1] in _RAYAS and siguiente[1:].islower():
        return False
    if terminador == "." and not cierre:
        palabra = re.search(r"([^\W\d_]+)$", parrafo[:m.start()])
        if palabra and (palabra.group(1).lower() in ABREVIATURAS or (len(palabra.group(1)) == 1 and palabra.group(1).isupper())):
            return False
    return True


def dividir_en_frases(texto: str) -> list[Tramo]:
    frases = []
    for parrafo in dividir_en_parrafos(texto):
        inicio = 0
        for m in _LIMITE_FRASE.finditer(parrafo.texto):
            if _es_limite_real(parrafo.texto, m):
                frases.append(_recortar(parrafo.texto, inicio, m.end(2), parrafo.inicio))
                inicio = m.end()
        frases.append(_recortar(parrafo.texto, inicio, len(parrafo.texto), parrafo.inicio))
    return [f for f in frases if f]


# --- Bloques ---------------------------------------------------------------

def _agrupar(texto: str, unidades: list[Tramo], max_palabras: int) -> list[Tramo]:
    """Agrupa unidades consecutivas en tramos contiguos del original sin pasar de `max_palabras`."""
    bloques: list[Tramo] = []
    primera = ultima = None
    palabras = 0
    for u in unidades:
        n = contar_palabras(u.texto)
        if primera is not None and palabras + n > max_palabras:
            bloques.append(Tramo(primera.inicio, ultima.fin, texto[primera.inicio:ultima.fin]))
            primera, palabras = None, 0
        if primera is None:
            primera = u
        ultima = u
        palabras += n
    if primera is not None:
        bloques.append(Tramo(primera.inicio, ultima.fin, texto[primera.inicio:ultima.fin]))
    return bloques


def trocear(texto: str, max_palabras: int) -> list[Tramo]:
    """Bloques de párrafos enteros; un párrafo largo se parte por frases y una frase larga queda sola."""
    unidades: list[Tramo] = []
    for parrafo in dividir_en_parrafos(texto):
        if contar_palabras(parrafo.texto) <= max_palabras:
            unidades.append(parrafo)
            continue
        unidades.extend(_trocear_parrafo(texto, parrafo, max_palabras))
    return _agrupar(texto, unidades, max_palabras)


def _trocear_parrafo(texto: str, parrafo: Tramo, max_palabras: int) -> list[Tramo]:
    frases = [Tramo(f.inicio + parrafo.inicio, f.fin + parrafo.inicio, f.texto)
              for f in dividir_en_frases(parrafo.texto)]
    return _agrupar(texto, frases, max_palabras)


# --- Capítulos -------------------------------------------------------------

_ROMANO = r"(?=[IVXLCDM])M{0,4}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
_ROMANO_HASTA_L = r"(?=[IVXL])(?:L|XL|X{0,3}(?:IX|IV|V?I{0,3}))"
_CAPITULO = re.compile(rf"(?:Capítulo|CAPÍTULO)\s+(?:\d{{1,4}}|{_ROMANO})\b(?:[.:—–-]?\s*\S.{{0,80}})?\.?")
_ROMANO_SOLO = re.compile(rf"{_ROMANO_HASTA_L}\.?")
_NUMERO_SOLO = re.compile(r"(\d{1,3})\.")
_MAX_NUMERO_CAPITULO = 200
_MAX_TITULO_MAYUSCULAS = 60
_MAX_PALABRAS_TITULO = 8
_NO_ABRE_TITULO = ("—", "–", "-", "¡", "¿", "«", '"', "“")
_NO_CIERRA_TITULO = (".", ",", ";", "!", "?", "»", '"', "”")


def _titulo_en_mayusculas(linea: str) -> bool:
    """Línea corta en mayúsculas que no sea un grito ni una réplica de diálogo."""
    letras = [c for c in linea if c.isalpha()]
    return (
        len(letras) >= 3
        and len(linea) <= _MAX_TITULO_MAYUSCULAS
        and contar_palabras(linea) <= _MAX_PALABRAS_TITULO
        and all(c.isupper() for c in letras)
        and not linea.startswith(_NO_ABRE_TITULO)
        and not linea.endswith(_NO_CIERRA_TITULO)
    )


def _encabezado_fuerte(linea: str) -> bool:
    if _CAPITULO.fullmatch(linea) or _ROMANO_SOLO.fullmatch(linea):
        return True
    numero = _NUMERO_SOLO.fullmatch(linea)
    return bool(numero) and 0 < int(numero.group(1)) <= _MAX_NUMERO_CAPITULO


def encontrar_encabezados(texto: str) -> list[Tramo]:
    """Líneas sueltas que abren capítulo: «Capítulo 3»/«CAPÍTULO III» (con o sin título detrás),
    un número romano solo (hasta L), un número con punto solo (hasta 200), o una línea corta en mayúsculas entre líneas en blanco."""
    encabezados = []
    for parrafo in dividir_en_parrafos(texto):
        primera = parrafo.texto.split("\n", 1)[0].strip()
        solo = "\n" not in parrafo.texto
        if _encabezado_fuerte(primera) or (solo and _titulo_en_mayusculas(primera)):
            encabezados.append(Tramo(parrafo.inicio, parrafo.inicio + len(primera), primera))
    return encabezados


def detectar_capitulos(texto: str) -> list[Tramo]:
    """Tramos contiguos que cubren el texto, cada uno desde su encabezado hasta el siguiente.
    El texto anterior al primer encabezado es un tramo aparte; sin encabezados, un único tramo."""
    inicios = [e.inicio for e in encontrar_encabezados(texto)]
    if not inicios or inicios[0] > 0 and texto[:inicios[0]].strip():
        inicios.insert(0, 0)
    cortes = inicios + [len(texto)]
    return [t for a, b in zip(cortes, cortes[1:]) if (t := _recortar(texto, a, b))]
