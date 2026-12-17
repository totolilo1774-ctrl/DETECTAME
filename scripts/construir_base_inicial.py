"""Construye la base de referencia inicial («clásicos» de dominio público) que trae Detectame.

Pasos, todos reproducibles:

1. Descarga (con caché) el texto plano UTF-8 de cada obra de ``SELECCION`` desde Project
   Gutenberg: primero la dirección oficial ``www.gutenberg.org/cache/epub/<id>/pg<id>.txt`` y, si
   no responde, el espejo oficial de la PGLAF. Unos segundos entre peticiones, un User-Agent
   genérico y sin datos personales. Lo descargado se trata como datos: nunca se ejecuta.
2. Limpia cada texto: quita la cabecera y el pie de Gutenberg (licencia incluida), las notas del
   transcriptor, los marcadores de ilustración y de cursiva, lo que el catálogo marca como ajeno a
   la obra (prólogos de editores, índices, vocabularios en inglés) y los párrafos en otro idioma.
   Si una obra entera no está en español, se descarta.
3. Mide cada texto con ``BaseReferencia.alimentar`` de Detectame, capa «clasicos», con su año real,
   en una base SQLite nueva: ``detectame/datos/base_inicial/base_inicial.sqlite``. La base guarda
   solo cifras (métricas por grupo de párrafos y recuentos de rasgos), no el texto.
4. Escribe ``detectame/datos/base_inicial/catalogo.json`` con la procedencia de cada obra.

Uso (desde la raíz del repositorio; ``-I`` para que ningún archivo descargado pueda colarse como
módulo de Python):

    .venv/Scripts/python.exe -I scripts/construir_base_inicial.py --cache <carpeta de descargas>

``--cache`` es una carpeta propia y vacía la primera vez; los textos limpios se dejan en
``<cache>/limpios`` y no se suben al repositorio.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:  # con -I no está el directorio actual en sys.path
    sys.path.insert(0, str(RAIZ))

from detectame.referencia import (  # noqa: E402
    MIN_PALABRAS_PARRAFO,
    VERSION_MEDIDA,
    VERSION_METRICAS,
    BaseReferencia,
)
from detectame.textos import contar_palabras  # noqa: E402

DESTINO = RAIZ / "detectame" / "datos" / "base_inicial"
RUTA_BASE = DESTINO / "base_inicial.sqlite"
RUTA_CATALOGO = DESTINO / "catalogo.json"
CAPA = "clasicos"
VERSION_BASE_INICIAL = "1"

USER_AGENT = "detectame-base-inicial/1.0 (public-domain reference corpus builder; python-urllib)"
PAUSA_SEGUNDOS = 4.0
URL_OFICIAL = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt"
URL_ESPEJO = "https://gutenberg.pglaf.org/cache/epub/{id}/pg{id}.txt"  # espejo oficial de la PGLAF
URL_FICHA = "https://www.gutenberg.org/ebooks/{id}"

# Regla de dominio público que se aplica (no es asesoramiento jurídico; ver docs/base_inicial.md).
# España: autores fallecidos antes del 7-12-1987 → 80 años desde el 1 de enero siguiente a la
# muerte (LPI, disposición transitoria 4.ª, que mantiene la Ley de 1879). Hoy (2026) eso abarca a
# quien murió en 1945 o antes. La UE (Directiva 2006/116/CE) da 70 años y respeta el plazo español,
# más largo. Para autores de fuera de la UE, la UE no da más plazo que el del país de origen ni que
# el propio (comparación de plazos), así que basta con el límite español.
ULTIMO_ANIO_MUERTE_DP = 1945
REGLA_ES = "España: 80 años post mortem (LPI, DT 4.ª; autor fallecido antes de 1987)"
REGLA_UE = "UE: 70 años post mortem (Directiva 2006/116/CE)"


@dataclass
class Obra:
    gutenberg: int
    autor: str
    titulo: str
    anio: int  # primera edición en libro (ver nota_anio)
    muerte: int  # año de muerte del autor
    pais: str
    genero: str  # novela | cuentos | tradiciones
    nota_anio: str = ""
    # Recortes propios de esta edición, como expresiones regulares (re.M) sobre el texto ya sin la
    # cabecera de Gutenberg: la obra empieza en la primera coincidencia de `desde` (portadas, notas
    # del transcriptor, índices iniciales y prólogos ajenos quedan fuera) y termina justo antes de la
    # última coincidencia de `hasta` (índices finales, glosarios, catálogos del editor).
    desde: str | None = None
    hasta: str | None = None


SELECCION: list[Obra] = [
    # --- España -----------------------------------------------------------------
    Obra(17013, "Benito Pérez Galdós", "Fortunata y Jacinta", 1887, 1920, "España", "novela",
         desde=r"^Parte primera\n"),
    Obra(21831, "Benito Pérez Galdós", "Misericordia", 1897, 1920, "España", "novela",
         desde=r"^I\n\s*\nDos caras, como", hasta=r"^FIN DE LA NOVELA"),
    Obra(16961, "Benito Pérez Galdós", "Trafalgar", 1873, 1920, "España", "novela",
         desde=r"^-I-\n", hasta=r"^FIN DE TRAFALGAR"),
    Obra(17073, "Leopoldo Alas «Clarín»", "La Regenta", 1885, 1901, "España", "novela",
         nota_anio="dos tomos, 1884 y 1885",
         desde=r"^--I--\n", hasta=r"^FIN DE LA NOVELA"),
    Obra(17341, "Leopoldo Alas «Clarín»", "Su único hijo", 1891, 1901, "España", "novela",
         nota_anio="la portada dice 1890; salió a la venta en 1891",
         desde=r"^-I-\n", hasta=r"^FIN$"),
    Obra(18005, "Emilia Pardo Bazán", "Los pazos de Ulloa", 1886, 1921, "España", "novela",
         desde=r"^Tomo I\n"),
    Obra(55514, "Emilia Pardo Bazán", "Cuentos de amor", 1898, 1921, "España", "cuentos",
         desde=r"^El amor asesinado\n", hasta=r"^INDICE"),
    Obra(17223, "Juan Valera", "Pepita Jiménez", 1874, 1905, "España", "novela",
         desde=r"^El señor deán de la catedral"),
    Obra(14944, "Vicente Blasco Ibáñez", "La barraca", 1898, 1928, "España", "novela",
         desde=r"^I\n\s*\nDesperezóse", hasta=r"^FIN$"),
    Obra(57781, "Vicente Blasco Ibáñez", "Cañas y barro", 1902, 1928, "España", "novela",
         desde=r"^I\n\s*\nComo todas las tardes", hasta=r"^FIN$"),
    Obra(66514, "Vicente Blasco Ibáñez", "Cuentos valencianos", 1896, 1928, "España", "cuentos",
         desde=r"^_?Dimòni_?[ \t]*\n", hasta=r"^ÍNDICE"),
    Obra(59154, "Pedro Antonio de Alarcón", "El Niño de la Bola", 1880, 1891, "España", "novela",
         desde=r"^LIBRO PRIMERO\.\n", hasta=r"^FIN\.$"),
    Obra(49388, "José María de Pereda", "Sotileza", 1885, 1906, "España", "novela",
         desde=r"^I\n", hasta=r"^\s*SIGNIFICACIÓN"),
    Obra(31013, "Armando Palacio Valdés", "La hermana San Sulpicio", 1889, 1938, "España", "novela",
         desde=r"^I\n\s*\nA las aguas de Marmolejo"),
    Obra(49836, "Miguel de Unamuno", "Niebla", 1914, 1936, "España", "novela",
         desde=r"^PRÓLOGO\n\s*\nSe empeña don Miguel", hasta=r"^ÍNDICE"),
    Obra(44512, "Miguel de Unamuno", "Abel Sánchez", 1917, 1936, "España", "novela",
         desde=r"^Al morir Joaquín Monegro", hasta=r"^OBRAS DEL MISMO AUTOR"),
    Obra(68154, "Ramón del Valle-Inclán", "Tirano Banderas", 1926, 1936, "España", "novela",
         desde=r"^PRÓLOGO\n\s*\nI\n", hasta=r"^ÍNDICE"),
    Obra(23600, "Fernán Caballero", "La gaviota", 1849, 1877, "España", "novela",
         desde=r"^Capítulo I\n", hasta=r"^FIN$"),
    Obra(20011, "Luis Coloma", "Pequeñeces", 1891, 1915, "España", "novela",
         nota_anio="por entregas en 1890-1891",
         desde=r"^Libro Primero\n", hasta=r"^Fin$"),
    Obra(27064, "Jacinto Octavio Picón", "Dulce y sabrosa", 1891, 1923, "España", "novela",
         desde=r"^Capítulo I\n"),
    # --- América y Filipinas -------------------------------------------------------
    Obra(13507, "Horacio Quiroga", "Cuentos de amor de locura y de muerte", 1917, 1937, "Uruguay", "cuentos",
         desde=r"^#UNA ESTACION DE AMOR#", hasta=r"^FIN$"),
    Obra(62785, "Roberto J. Payró", "Pago Chico", 1908, 1928, "Argentina", "cuentos",
         desde=r"^\s*LA ESCENA Y LOS ACTORES[ \t]*\n"),
    Obra(28281, "Cirilo Villaverde", "Cecilia Valdés o la Loma del Ángel", 1882, 1894, "Cuba", "novela",
         desde=r"^PRIMERA PARTE\n\s*\nCAPÍTULO I\n", hasta=r"^FIN$"),
    Obra(16082, "Rafael Delgado", "Angelina", 1895, 1914, "México", "novela",
         nota_anio="por entregas en 1893",
         desde=r"^I\n\s*\nLa diligencia iba que volaba", hasta=r"^FIN$"),
    Obra(75126, "Gertrudis Gómez de Avellaneda", "Sab", 1841, 1873, "Cuba", "novela",
         desde=r"^PRIMERA PARTE\n\s*\nCAPITULO I\n"),
    Obra(65689, "Leopoldo Lugones", "Las fuerzas extrañas", 1906, 1938, "Argentina", "cuentos",
         desde=r"^\s*LA FUERZA OMEGA\n"),
    Obra(21282, "Ricardo Palma", "Tradiciones peruanas (selección)", 1872, 1919, "Perú", "tradiciones",
         nota_anio="selección; la primera serie es de 1872 y las últimas de 1910",
         desde=r"^LOS DUENDES DEL CUZCO\n", hasta=r"^FIN$"),
    Obra(30903, "José Rizal", "El filibusterismo", 1891, 1896, "Filipinas", "novela",
         desde=r"^I\n\s*\nSOBRE-CUBIERTA"),
]


# --- descarga ------------------------------------------------------------------

def _pedir(url: str) -> bytes:
    peticion = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(peticion, timeout=120) as r:
        if r.status != 200:
            raise urllib.error.HTTPError(url, r.status, "estado inesperado", r.headers, None)
        tipo = r.headers.get("Content-Type", "")
        datos = r.read()
    if "text/plain" not in tipo:  # p. ej. la página de «en mantenimiento»
        raise ValueError(f"{url} no devolvió texto plano ({tipo or 'sin tipo'}).")
    return datos


def descargar(obra: Obra, cache: Path) -> tuple[Path, dict]:
    """Devuelve (archivo en bruto, ficha de la descarga). Si ya está en la caché, no pide nada."""
    carpeta = cache / "brutos"
    carpeta.mkdir(parents=True, exist_ok=True)
    bruto = carpeta / f"pg{obra.gutenberg}.txt"
    ficha_ruta = carpeta / f"pg{obra.gutenberg}.json"
    if bruto.is_file() and ficha_ruta.is_file():
        return bruto, json.loads(ficha_ruta.read_text(encoding="utf-8"))
    ultimo_error: Exception | None = None
    for plantilla in (URL_OFICIAL, URL_ESPEJO):
        url = plantilla.format(id=obra.gutenberg)
        try:
            datos = _pedir(url)
        except (urllib.error.URLError, ValueError, TimeoutError, OSError) as e:
            ultimo_error = e
            time.sleep(PAUSA_SEGUNDOS)
            continue
        bruto.write_bytes(datos)
        ficha = {
            "url_descarga": url,
            "fecha_descarga": date.today().isoformat(),
            "sha256_bruto": hashlib.sha256(datos).hexdigest(),
            "bytes_bruto": len(datos),
        }
        ficha_ruta.write_text(json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8")
        time.sleep(PAUSA_SEGUNDOS)
        return bruto, ficha
    raise RuntimeError(f"No he podido descargar Gutenberg #{obra.gutenberg}: {ultimo_error}")


# --- limpieza ------------------------------------------------------------------

_INICIO_PG = re.compile(r"^\*{3}\s*START OF (THE|THIS) PROJECT GUTENBERG E-?BOOK.*$", re.M | re.I)
_FIN_PG = re.compile(r"^\*{3}\s*END OF (THE|THIS) PROJECT GUTENBERG E-?BOOK.*$", re.M | re.I)
_ILUSTRACION = re.compile(r"\[(Ilustraci[oó]n|Illustration|Imagen|Grabado)[^\]]*\]", re.I)
_CURSIVA = re.compile(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])", re.S)
_NEGRITA = re.compile(r"(?<![\w=])=(?=\S)([^=\n]+?)(?<=\S)=(?![\w=])")
_ALMOHADILLAS = re.compile(r"(?<![\w#])#(?=\S)([^#\n]+?)(?<=\S)#(?![\w#])")  # otra marca de negrita
_PAGINA = re.compile(r"\{\s*\d+\s*\}|\[\s*(?:p[aá]g\.?|page)\s*\d+\s*\]", re.I)
_NOTA_TRANSCRIPTOR = re.compile(
    r"^\s*\[?\s*(nota del transcriptor|notas del transcriptor|nota de transcripci[oó]n|transcriber'?s? notes?|"
    r"nota del editor digital)\b", re.I,
)
_PRODUCIDO = re.compile(r"^\s*(produced by|e-?text prepared by|this e-?book was produced|digitized by|"
                        r"updated editions will replace|end of (the )?project gutenberg)\b", re.I)

_PALABRA = re.compile(r"[a-záéíóúüñàèìòùçâêîôûäëïö']+", re.I)
_VACIAS = {
    "es": set("el la los las de del que y en un una por con para se no su al lo como más pero sus le ya "
              "o fue era muy sin sobre también me hasta hay donde quien desde nos ni porque esta este "
              "está entre cuando mi todo él ella yo había".split()),
    "en": set("the of and to in is that it was for with as his he on be at by i had not are but from or "
              "have an they which you were her she this all their there would been one we has who".split()),
    "fr": set("le les des et est une dans qui pas pour sur au avec il elle ce sont mais nous vous ou "
              "aux du cette être".split()),
    "it": set("il gli della che di non per una sono nel alla anche come più ma questo essere degli".split()),
    "ca": set("els les amb és per una dels als això però també perquè seu seva molt aquí".split()),
}


def idioma(texto: str) -> tuple[str, float]:
    """Idioma con más palabras vacías (es, en, fr, it, ca) y la fracción que se lleva el español."""
    cuentas = {k: 0 for k in _VACIAS}
    for p in _PALABRA.findall(texto.lower()):
        for k, vacias in _VACIAS.items():
            if p in vacias:
                cuentas[k] += 1
    total = sum(cuentas.values())
    if total == 0:
        return "?", 0.0
    gana = max(cuentas, key=cuentas.get)
    return gana, cuentas["es"] / total


class ObraDescartada(ValueError):
    pass


def limpiar(bruto: str, obra: Obra) -> tuple[str, dict]:
    """Texto de la obra sola y un informe de lo quitado."""
    texto = bruto.removeprefix(chr(0xFEFF)).replace("\r\n", "\n").replace("\r", "\n")
    m_ini, m_fin = _INICIO_PG.search(texto), _FIN_PG.search(texto)
    if not m_ini or not m_fin or m_fin.start() <= m_ini.end():
        raise ObraDescartada("No encuentro las marcas de inicio y fin de Gutenberg.")
    texto = texto[m_ini.end():m_fin.start()]
    if obra.desde is not None:
        m = re.search(obra.desde, texto, re.M)
        if m is None:
            raise ObraDescartada(f"No encuentro el inicio de la obra: {obra.desde!r}.")
        texto = texto[m.start():]
    if obra.hasta is not None:
        finales = list(re.finditer(obra.hasta, texto, re.M))
        if not finales:
            raise ObraDescartada(f"No encuentro el final de la obra: {obra.hasta!r}.")
        texto = texto[:finales[-1].start()]
    texto = unicodedata.normalize("NFC", texto)
    texto = _ILUSTRACION.sub("", texto)
    texto = _PAGINA.sub("", texto)
    texto = _CURSIVA.sub(r"\1", texto)
    texto = _NEGRITA.sub(r"\1", texto)

    parrafos = re.split(r"\n[ \t]*\n", texto)
    guardados, quitados_idioma, quitados_pg = [], 0, 0
    saltar_nota = False
    for p in parrafos:
        limpio = p.strip("\n")
        if not limpio.strip():
            continue
        if _NOTA_TRANSCRIPTOR.match(limpio) or (saltar_nota and limpio.lstrip().startswith(("-", "*", "·"))):
            saltar_nota = True
            quitados_pg += 1
            continue
        saltar_nota = False
        if _PRODUCIDO.match(limpio):
            quitados_pg += 1
            continue
        if contar_palabras(limpio) >= 12:
            lengua, _ = idioma(limpio)
            if lengua not in ("es", "?"):
                quitados_idioma += 1
                continue
        guardados.append(limpio)
    texto = "\n\n".join(guardados).strip() + "\n"
    lengua, fraccion = idioma(texto)
    if lengua != "es" or fraccion < 0.85:
        raise ObraDescartada(f"No parece español (idioma {lengua}, {fraccion:.0%} de palabras vacías en español).")
    return texto, {
        "parrafos_quitados_otro_idioma": quitados_idioma,
        "parrafos_quitados_gutenberg": quitados_pg,
        "fraccion_espanol": round(fraccion, 4),
    }


# --- construcción ----------------------------------------------------------------

def construir(cache: Path, solo_limpiar: bool = False) -> dict:
    cache = cache.resolve()
    if RAIZ in cache.parents or cache == RAIZ:
        raise SystemExit("La caché de descargas tiene que estar fuera del repositorio.")
    limpios = cache / "limpios"
    limpios.mkdir(parents=True, exist_ok=True)
    for obra in SELECCION:
        if obra.muerte > ULTIMO_ANIO_MUERTE_DP:
            raise SystemExit(f"{obra.autor} murió en {obra.muerte}: no es de dominio público en España.")

    entradas, descartadas = [], []
    for obra in SELECCION:
        bruto, ficha = descargar(obra, cache)
        try:
            texto, informe = limpiar(bruto.read_bytes().decode("utf-8"), obra)
        except (ObraDescartada, UnicodeDecodeError) as e:
            descartadas.append({"gutenberg": obra.gutenberg, "titulo": obra.titulo, "motivo": str(e)})
            print(f"  descartada #{obra.gutenberg} {obra.titulo}: {e}")
            continue
        destino = limpios / f"pg{obra.gutenberg}.txt"
        destino.write_text(texto, encoding="utf-8")
        entradas.append((obra, ficha, informe, destino))
        print(f"  limpia #{obra.gutenberg} {obra.titulo}: {contar_palabras(texto):,} palabras")
    if solo_limpiar:
        return {"obras": len(entradas), "descartadas": descartadas}

    DESTINO.mkdir(parents=True, exist_ok=True)
    temporal = cache / "base_inicial.sqlite"
    for sufijo in ("", "-wal", "-shm", "-journal"):
        Path(str(temporal) + sufijo).unlink(missing_ok=True)
    base = BaseReferencia(temporal)
    catalogo_obras = []
    try:
        for obra, ficha, informe, archivo in entradas:
            libro = base.alimentar(archivo, obra.autor, obra.titulo, obra.anio, CAPA)
            grupos = base._con.execute("SELECT COUNT(*) FROM parrafos WHERE libro_id = ?", (libro.id,)).fetchone()[0]
            catalogo_obras.append({
                "id_base": libro.id,
                "autor": obra.autor,
                "titulo": obra.titulo,
                "anio": obra.anio,
                "nota_anio": obra.nota_anio,
                "muerte_autor": obra.muerte,
                "pais": obra.pais,
                "genero": obra.genero,
                "capa": CAPA,
                "fuente": "Project Gutenberg",
                "edicion": f"Project Gutenberg EBook #{obra.gutenberg}",
                "gutenberg": obra.gutenberg,
                "url_ficha": URL_FICHA.format(id=obra.gutenberg),
                "url_descarga": ficha["url_descarga"],
                "fecha_descarga": ficha["fecha_descarga"],
                "sha256_bruto": ficha["sha256_bruto"],
                "huella_texto": libro.huella,
                "palabras": libro.palabras,
                "grupos_parrafos": grupos,
                "limpieza": informe,
                "licencia": (
                    f"Dominio público. Autor fallecido en {obra.muerte}: {REGLA_ES}; {REGLA_UE}. "
                    "En EE. UU., publicada antes de 1931. Se distribuyen solo medidas, no el texto, "
                    "y sin la marca Project Gutenberg."
                ),
            })
            print(f"  medida #{obra.gutenberg} {obra.titulo}: {libro.palabras:,} palabras, {grupos} grupos")
    finally:
        base.cerrar()

    con = sqlite3.connect(temporal)
    with con:
        # La ruta local de la caché no dice nada útil y podría delatar la carpeta de quien la construye.
        for entrada in catalogo_obras:
            con.execute("UPDATE libros SET ruta = ? WHERE id = ?", (f"gutenberg:{entrada['gutenberg']}", entrada["id_base"]))
        con.executemany(
            "INSERT OR REPLACE INTO meta (clave, valor) VALUES (?, ?)",
            [("version_metricas", VERSION_METRICAS), ("origen", "base_inicial"),
             ("version_base_inicial", VERSION_BASE_INICIAL)],
        )
    con.execute("VACUUM")
    con.close()
    RUTA_BASE.unlink(missing_ok=True)
    shutil.move(str(temporal), RUTA_BASE)

    total = sum(e["palabras"] for e in catalogo_obras)
    catalogo = {
        "descripcion": "Base de referencia inicial de Detectame: medidas de obras en español de dominio público.",
        "version_base_inicial": VERSION_BASE_INICIAL,
        "version_metricas": VERSION_METRICAS,
        "version_medida": VERSION_MEDIDA,
        "min_palabras_parrafo": MIN_PALABRAS_PARRAFO,
        "capa": CAPA,
        "regla_dominio_publico": {
            "ultimo_anio_muerte": ULTIMO_ANIO_MUERTE_DP, "espana": REGLA_ES, "ue": REGLA_UE,
        },
        "construida": date.today().isoformat(),
        "palabras_totales": total,
        "obras": catalogo_obras,
        "descartadas": descartadas,
    }
    RUTA_CATALOGO.write_text(json.dumps(catalogo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(catalogo_obras)} obras, {total:,} palabras, base de {RUTA_BASE.stat().st_size / 1e6:.1f} MB")
    return catalogo


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cache", type=Path, required=True, help="carpeta propia para las descargas (fuera del repositorio)")
    p.add_argument("--solo-limpiar", action="store_true", help="descarga y limpia, sin construir la base")
    args = p.parse_args(argv)
    construir(args.cache, args.solo_limpiar)


if __name__ == "__main__":
    main()
