import io

import pytest
from fpdf import FPDF

CABECERA = "NO QUIERO IR A TRABAJAR"

# Cada página: líneas de cuerpo tal como las compondría una imprenta
# (una línea por renglón; "" marca el final de un párrafo).
_PAGINAS = [
    [
        "Era una mañana tranquila y el pueblo entero dormía todavía cuando",
        "Marta salió de casa con la palabra justa para despedirse y una pala-",
        "bra más guardada en el bolsillo. Caminó despacio.",
        "",
        "«No quiero ir», dijo en voz baja.",
        "",
        "El autobús llegó con retraso y nadie le dio importancia a aquello",
        "porque en ese pueblo el tiempo corría de otra manera.",
    ],
    [
        "Al llegar a la oficina saludó a todos con la misma sonrisa gastada de",
        "siempre y se sentó frente a la pantalla sin ganas.",
        "",
        "La tarde se alargó hasta que alguien apagó las luces.",
    ],
    [
        "Volvió a casa por el mismo camino y pensó que mañana sería distinto",
        "aunque sabía de sobra que no lo sería en absoluto.",
    ],
]


@pytest.fixture
def pdf_maquetado() -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(False)
    for n, lineas in enumerate(_PAGINAS, start=1):
        pdf.add_page()
        pdf.set_font("Helvetica", size=9)
        pdf.set_xy(20, 12)
        pdf.cell(170, 6, CABECERA, align="C")
        pdf.set_font("Helvetica", size=11)
        y = 35
        for linea in lineas:
            if linea:
                pdf.set_xy(20, y)
                pdf.cell(170, 7, linea)
            y += 7
        pdf.set_font("Helvetica", size=10)
        pdf.set_xy(20, 275)
        pdf.cell(170, 6, str(n), align="C")
    return bytes(pdf.output())


@pytest.fixture
def docx_sencillo() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph("Primer párrafo del documento.")
    doc.add_paragraph("")
    doc.add_paragraph("Segundo párrafo, con otra frase.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture
def epub_minimo() -> bytes:
    import zipfile

    xhtml = '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>t</title><style>p{}</style></head><body>{}</body></html>'
    cap1 = xhtml.replace("{}", '<h1>Capítulo 1</h1><p>Primer capítulo, con   espacios\n  raros y &amp; entidades.</p><p>Otro párrafo del primero.</p><aside epub:type="footnote"><p>Nota del editor: ver edición.</p></aside>')
    cap2 = xhtml.replace("{}", "<div>Segundo capítulo empieza aquí.</div><p>Y sigue &laquo;así&raquo;.</p>")
    nav = xhtml.replace("{}", '<nav epub:type="toc"><h1>Índice</h1><ol><li>Capítulo 1</li></ol></nav>')
    container = '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
    opf = (
        '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest>'
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        '<item id="c1" href="cap1.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="c2" href="cap2.xhtml" media-type="application/xhtml+xml"/>'
        '</manifest><spine><itemref idref="nav"/><itemref idref="c2"/><itemref idref="c1"/></spine></package>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", container)
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/nav.xhtml", nav)
        z.writestr("OEBPS/cap1.xhtml", cap1)
        z.writestr("OEBPS/cap2.xhtml", cap2)
    return buf.getvalue()


# --- Base de referencia ------------------------------------------------------

FRASE_UNICA_DEL_LIBRO = "El zorrocloco violeta devoraba teoremas bajo la luna de Orbajosa"

_VOCABULARIO = (
    "casa pueblo camino sombra tarde mujer hombre silencio puerta ventana río monte "
    "viejo lento oscuro claro cansado largo triste alegre humo pan vino agua piedra "
    "calle plaza niño abuelo carta noche mañana viento campo fuego libro mesa risa"
).split()


def texto_de_prueba(semilla: int, parrafos: int = 12, frase_unica: bool = False) -> str:
    import random

    azar = random.Random(semilla)
    salida = []
    for p in range(parrafos):
        frases = []
        for _ in range(azar.randint(3, 6)):
            largo = azar.choice([3, 6, 11, 17, 25])
            frases.append(" ".join(azar.choices(_VOCABULARIO, k=largo)).capitalize() + ".")
        if frase_unica and p == 0:
            frases.append(FRASE_UNICA_DEL_LIBRO + ".")
        salida.append(" ".join(frases))
    return "\n\n".join(salida)


def epub_con_fecha(anio: int, autor: str = "Benito Pérez Galdós", titulo: str = "Miau") -> bytes:
    import zipfile

    container = '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
    opf = (
        '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:title>{titulo}</dc:title><dc:creator>{autor}</dc:creator>"
        f"<dc:date>{anio}-05-01T00:00:00Z</dc:date></metadata>"
        '<manifest><item id="c1" href="cap1.xhtml" media-type="application/xhtml+xml"/></manifest>'
        '<spine><itemref idref="c1"/></spine></package>'
    )
    cap = '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><body><p>Hola.</p></body></html>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", container)
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/cap1.xhtml", cap)
    return buf.getvalue()


@pytest.fixture
def epub_con_fecha_2015() -> bytes:
    return epub_con_fecha(2015)


@pytest.fixture
def base(tmp_path):
    from detectame.referencia import BaseReferencia

    return BaseReferencia(tmp_path / "datos" / "base.sqlite")


@pytest.fixture
def libro_txt(tmp_path):
    ruta = tmp_path / "miau.txt"
    ruta.write_text(texto_de_prueba(1, frase_unica=True), encoding="utf-8")
    return ruta


@pytest.fixture
def base_con_dos_capas(base, tmp_path):
    for semilla, capa, anio in ((2, "clasicos", 1888), (3, "moderna", 2010)):
        ruta = tmp_path / f"libro{semilla}.txt"
        ruta.write_text(texto_de_prueba(semilla, parrafos=30), encoding="utf-8")
        base.alimentar(ruta, f"Autor{semilla}", f"Titulo{semilla}", anio, capa)
    return base


@pytest.fixture
def otro_txt(tmp_path):
    ruta = tmp_path / "otro.txt"
    ruta.write_text(texto_de_prueba(7, parrafos=15), encoding="utf-8")
    return ruta


@pytest.fixture
def libro_con_rasgos(tmp_path):
    ruta = tmp_path / "rasgos.txt"
    partes = []
    for i in range(6):
        extra = " No solo llovía, sino que además hacía frío." if i % 2 == 0 else ""
        partes.append(texto_de_prueba(20 + i, parrafos=2) + extra)
    ruta.write_text("\n\n".join(partes), encoding="utf-8")
    return ruta


@pytest.fixture
def base_formato_tarea7(tmp_path):
    """Base con el esquema de la Tarea 7 (sin la tabla parrafos_rasgos)."""
    import sqlite3

    from detectame.metricas import METRICAS

    ruta = tmp_path / "antigua" / "base.sqlite"
    ruta.parent.mkdir()
    columnas = ", ".join(f"{m} REAL NOT NULL" for m in METRICAS)
    con = sqlite3.connect(ruta)
    con.executescript(
        f"""
        CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
        CREATE TABLE libros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            autor TEXT NOT NULL, titulo TEXT NOT NULL, anio INTEGER NOT NULL,
            capa TEXT NOT NULL, ruta TEXT NOT NULL, palabras INTEGER NOT NULL,
            huella TEXT NOT NULL UNIQUE
        );
        CREATE TABLE parrafos (
            libro_id INTEGER NOT NULL REFERENCES libros(id) ON DELETE CASCADE,
            palabras INTEGER NOT NULL, {columnas}
        );
        CREATE TABLE rasgos (
            libro_id INTEGER NOT NULL REFERENCES libros(id) ON DELETE CASCADE,
            rasgo_id TEXT NOT NULL, apariciones INTEGER NOT NULL,
            PRIMARY KEY (libro_id, rasgo_id)
        );
        INSERT INTO meta VALUES ('min_palabras', '40');
        """
    )
    con.commit()
    con.close()
    return ruta
