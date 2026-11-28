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
