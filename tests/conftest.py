import io
from pathlib import Path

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
        "—No quiero ir —dijo en voz baja.",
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


_FUENTES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def _fuente_unicode() -> str:
    # Las fuentes núcleo de PDF no tienen la raya (—); hace falta una TTF.
    for ruta in _FUENTES:
        if Path(ruta).exists():
            return ruta
    pytest.skip("No hay una fuente TTF con Unicode para generar el PDF de prueba")


@pytest.fixture
def pdf_maquetado() -> bytes:
    pdf = FPDF()
    pdf.add_font("Prueba", fname=_fuente_unicode())
    pdf.set_auto_page_break(False)
    for n, lineas in enumerate(_PAGINAS, start=1):
        pdf.add_page()
        pdf.set_font("Prueba", size=9)
        pdf.set_xy(20, 12)
        pdf.cell(170, 6, CABECERA, align="C")
        pdf.set_font("Prueba", size=11)
        y = 35
        for linea in lineas:
            if linea:
                pdf.set_xy(20, y)
                pdf.cell(170, 7, linea)
            y += 7
        pdf.set_font("Prueba", size=10)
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
